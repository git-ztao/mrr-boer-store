#!/usr/bin/env python3
"""Measure real command steps and optionally compare matched synthetic/native runs.

The wrapper records wall time, exit status, observed requests supplied by the caller,
and artifact hashes. It never estimates an official score or invents a baseline.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


class ObservationError(ValueError):
    pass


def utcnow():
    return datetime.now(timezone.utc)


def write_json(path, value):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, destination)


def load_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ObservationError(f"duplicate JSON key {key!r}")
            result[key] = value
        return result

    def finite(value):
        raise ObservationError(f"non-finite JSON number {value}")

    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=unique, parse_constant=finite)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ObservationError(f"cannot read JSON {path}: {exc}") from exc


def file_hash(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def context_fingerprint(path):
    if not path:
        return None
    data = load_json(path)
    if not isinstance(data, dict) or not data:
        raise ObservationError("comparison context must be a nonempty JSON object")
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                           allow_nan=False).encode("utf-8")
    return {"path": str(path), "sha256": hashlib.sha256(canonical).hexdigest(),
            "content_sha256": file_hash(path)}


def parse_time(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone is required")
        return parsed
    except (ValueError, AttributeError) as exc:
        raise ObservationError(f"invalid observed timestamp: {value!r}") from exc


def artifact(path):
    target = Path(path)
    if not target.is_file():
        return {"path": str(target), "exists": False}
    return {"path": str(target), "exists": True, "bytes": target.stat().st_size,
            "sha256": file_hash(target)}


def run_step(args):
    log_path = Path(args.log)
    if log_path.exists():
        log = load_json(log_path)
        if not isinstance(log, dict) or not isinstance(log.get("events"), list):
            raise ObservationError("run log must contain an events array")
    else:
        log = {"schema_version": "1.0", "started_at": utcnow().isoformat(), "events": [],
               "context": context_fingerprint(args.context)}
    prior = summary_values(log)  # Reject malformed existing observations before appending.
    if prior["observed_request_total"] + args.request_count > 64:
        raise ObservationError("caller-observed request budget of 64 would be exceeded; no command started")
    if args.context:
        observed = context_fingerprint(args.context)
        if log.get("context") and log["context"]["sha256"] != observed["sha256"]:
            raise ObservationError("context changed within one run log; start a new log")
        log["context"] = observed
    started_wall = utcnow()
    elapsed_before = (started_wall - parse_time(log["started_at"])).total_seconds()
    remaining = args.budget_seconds - max(0.0, elapsed_before)
    if remaining <= 0:
        raise ObservationError("wall-clock budget is already exhausted; no command started")
    timeout = min(args.timeout, remaining) if args.timeout else remaining
    event = {"stage": args.stage, "command": args.command, "started_at": started_wall.isoformat(),
             "budget_seconds": args.budget_seconds, "timeout_seconds": timeout,
             "request_count_observed": args.request_count}
    started = time.perf_counter()
    try:
        completed = subprocess.run(args.command, timeout=timeout, check=False)
        event["returncode"] = completed.returncode
    except subprocess.TimeoutExpired:
        event.update({"returncode": 124, "error": "command exceeded observed wall-clock timeout"})
    except OSError as exc:
        event.update({"returncode": 127, "error": str(exc)})
    event["elapsed_seconds"] = round(time.perf_counter() - started, 6)
    event["finished_at"] = utcnow().isoformat()
    event["artifacts"] = [artifact(path) for path in args.artifact]
    event["ok"] = event["returncode"] == 0
    log["events"].append(event)
    log["finished_at"] = event["finished_at"]
    log["observed_request_total"] = sum(item.get("request_count_observed") or 0 for item in log["events"])
    write_json(log_path, log)
    print(json.dumps({"ok": event["ok"], "returncode": event["returncode"],
                      "elapsed_seconds": event["elapsed_seconds"], "log": str(log_path)},
                     ensure_ascii=False))
    return event["returncode"]


def numeric_metrics(path):
    if not path:
        return None
    data = load_json(path)
    values = data.get("metrics") if isinstance(data, dict) else None
    if not isinstance(values, dict) or not values:
        raise ObservationError("quality record must contain a nonempty metrics object")
    result = {}
    for key, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ObservationError(f"metric {key!r} must be a finite number")
        result[str(key)] = value
    return {"path": str(path), "sha256": file_hash(path), "values": result}


def summary_values(log):
    events = log["events"]
    durations = []
    requests = 0
    successful = 0
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("ok"), bool):
            raise ObservationError("each run event must be an object with boolean ok")
        elapsed = event.get("elapsed_seconds")
        if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed) or elapsed < 0:
            raise ObservationError("each run event needs finite nonnegative elapsed_seconds")
        count = event.get("request_count_observed", 0)
        if count is None:
            count = 0
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ObservationError("request_count_observed must be a nonnegative integer")
        durations.append(float(elapsed))
        requests += count
        successful += int(event["ok"])
    wall = 0.0
    if log.get("started_at") and log.get("finished_at"):
        wall = max(0.0, (parse_time(log["finished_at"]) - parse_time(log["started_at"])).total_seconds())
    return {"event_count": len(events),
            "successful_events": successful,
            "failed_events": len(events) - successful,
            "command_seconds_sum": round(sum(durations), 6),
            "observed_wall_seconds": round(wall, 6),
            "observed_request_total": requests}


def summarize(args):
    log = load_json(args.log)
    if not isinstance(log, dict) or not isinstance(log.get("events"), list):
        raise ObservationError("run log must contain an events array")
    result = {"schema_version": "1.0", "generated_at": utcnow().isoformat(),
              "current": summary_values(log), "context": log.get("context"),
              "quality": numeric_metrics(args.quality),
              "official_score": "not_observed_or_estimated"}
    if args.baseline_log:
        baseline = load_json(args.baseline_log)
        if not isinstance(baseline, dict) or not isinstance(baseline.get("events"), list):
            raise ObservationError("baseline run log must contain an events array")
        current_context = (log.get("context") or {}).get("sha256")
        baseline_context = (baseline.get("context") or {}).get("sha256")
        if not current_context or current_context != baseline_context:
            raise ObservationError("comparison refused: current/baseline context fingerprints differ or are absent")
        before, after = summary_values(baseline), summary_values(log)
        result["baseline"] = before
        result["efficiency_delta_current_minus_baseline"] = {
            key: round(after[key] - before[key], 6) if isinstance(after[key], float) else after[key] - before[key]
            for key in after}
        result["comparison_scope"] = "same supplied context fingerprint; no causal or official-score inference"
    if args.baseline_quality:
        if not args.baseline_log:
            raise ObservationError("quality comparison also requires --baseline-log with a matched context")
        current = numeric_metrics(args.quality)
        baseline = numeric_metrics(args.baseline_quality)
        if current is None or set(current["values"]) != set(baseline["values"]):
            raise ObservationError("quality comparison requires identical metric keys in current and baseline")
        result["quality_baseline"] = baseline
        result["quality_delta_current_minus_baseline"] = {
            key: current["values"][key] - baseline["values"][key] for key in current["values"]}
        result["quality_gain_interpretation"] = "direction is metric-specific; deltas are observations, not an official gain score"
    else:
        result["gain_claim"] = "none_without_matched_observed_baseline"
    write_json(args.output, result)
    print(json.dumps({"ok": True, "output": args.output}, ensure_ascii=False))
    return 0


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest="command_name", required=True)
    run = sub.add_parser("run", help="Run and measure one real command without capturing its console output.")
    run.add_argument("--log", required=True)
    run.add_argument("--stage", required=True)
    run.add_argument("--context")
    run.add_argument("--request-count", type=int, default=0)
    run.add_argument("--artifact", action="append", default=[])
    run.add_argument("--budget-seconds", type=float, default=900)
    run.add_argument("--timeout", type=float)
    run.add_argument("command", nargs=argparse.REMAINDER)
    summary = sub.add_parser("summarize", help="Summarize observed efficiency and matched quality deltas.")
    summary.add_argument("--log", required=True)
    summary.add_argument("--output", required=True)
    summary.add_argument("--baseline-log")
    summary.add_argument("--quality")
    summary.add_argument("--baseline-quality")
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command_name == "run":
            if args.command and args.command[0] == "--":
                args.command = args.command[1:]
            if not args.command:
                raise ObservationError("supply a command after --")
            if not args.stage.strip() or args.request_count < 0:
                raise ObservationError("stage must be nonempty and observed request count nonnegative")
            if not math.isfinite(args.budget_seconds) or args.budget_seconds <= 0 or (
                    args.timeout is not None and (not math.isfinite(args.timeout) or args.timeout <= 0)):
                raise ObservationError("budget and timeout must be finite and positive")
            return run_step(args)
        return summarize(args)
    except (ObservationError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
