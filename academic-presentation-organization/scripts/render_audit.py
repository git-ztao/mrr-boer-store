#!/usr/bin/env python3
"""Render PPTX with real local tools and audit current PDF/PNG plus inspection.

Rendering and machine checks never mark visual review complete. After inspecting
all PNGs, supply the actual inspection JSON to the check command.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pptx_audit import audit_pptx


class RenderError(ValueError):
    pass


def sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path: str | Path, value: Any) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, destination)


def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def run(command: list[str], timeout: int = 240) -> dict[str, Any]:
    completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    record = {"command": command, "returncode": completed.returncode,
              "stdout": completed.stdout[-4000:], "stderr": completed.stderr[-4000:]}
    if completed.returncode:
        raise RenderError("Command failed: " + json.dumps(record, ensure_ascii=False))
    return record


def version(executable: str) -> str:
    try:
        result = run([executable, "--version"], 20)
        return (result["stdout"] or result["stderr"]).strip().splitlines()[0]
    except (RenderError, OSError, subprocess.TimeoutExpired) as exc:
        return f"version_unavailable: {exc}"


def png_size(path: Path) -> list[int]:
    data = path.read_bytes()[:24]
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise RenderError(f"Invalid PNG: {path}")
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    if width <= 0 or height <= 0:
        raise RenderError(f"Empty PNG dimensions: {path}")
    return [width, height]


def artifact(root: Path, path: Path, kind: str) -> dict[str, Any]:
    return {"path": str(path.relative_to(root)), "kind": kind,
            "sha256": sha256(path), "bytes": path.stat().st_size}


def render_deck(args: argparse.Namespace) -> dict[str, Any]:
    pptx = Path(args.pptx).resolve()
    output = Path(args.output_dir).resolve()
    work = Path(args.work_dir).resolve()
    log_path = Path(args.log).resolve()
    output.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    soffice = args.soffice or os.environ.get("SOFFICE") or shutil.which("soffice") or shutil.which("libreoffice")
    pdftoppm = args.pdftoppm or shutil.which("pdftoppm")
    commands: list[dict[str, Any]] = []
    base = {"schema_version": "1.0", "status": "failed", "source": {"path": str(pptx)},
            "visual_inspection": {"status": "not_reviewed"}, "commands": commands}
    try:
        if not pptx.is_file():
            raise RenderError(f"PPTX does not exist: {pptx}")
        base["source"]["sha256"] = sha256(pptx)
        static = audit_pptx(pptx)
        if not static["ok"]:
            raise RenderError("PPTX package audit failed: " + "; ".join(static["errors"]))
        if not soffice or not Path(soffice).is_file():
            raise RenderError("No local LibreOffice/soffice executable; PDF/PNG rendering is unavailable.")
        if not pdftoppm or not Path(pdftoppm).is_file():
            raise RenderError("No local pdftoppm executable; slide PNG rendering is unavailable.")
        base["tools"] = {"soffice": {"path": soffice, "version": version(soffice)},
                         "pdftoppm": {"path": pdftoppm, "version": version(pdftoppm)}}
        pdf_work = work / "pdf"
        png_work = work / "png"
        profile = work / "libreoffice-profile"
        pdf_work.mkdir(exist_ok=True)
        png_work.mkdir(exist_ok=True)
        profile.mkdir(exist_ok=True)
        commands.append(run([soffice, "--headless", f"-env:UserInstallation={profile.as_uri()}",
                             "--convert-to", "pdf", "--outdir", str(pdf_work), str(pptx)], args.timeout))
        generated_pdf = pdf_work / (pptx.stem + ".pdf")
        if not generated_pdf.is_file() or generated_pdf.read_bytes()[:5] != b"%PDF-":
            raise RenderError(f"LibreOffice did not produce a valid PDF: {generated_pdf}")
        final_pdf = output / (pptx.stem + ".pdf")
        shutil.copyfile(generated_pdf, final_pdf)
        commands.append(run([pdftoppm, "-png", "-r", str(args.dpi), str(final_pdf), str(png_work / "slide")], args.timeout))
        generated = sorted(png_work.glob("slide-*.png"), key=lambda p: int(re.search(r"(\d+)$", p.stem).group(1)))
        if len(generated) != static["slide_count"]:
            raise RenderError(f"Rendered {len(generated)} PNGs for {static['slide_count']} PPTX slides.")
        previews = output / "previews"
        previews.mkdir(exist_ok=True)
        for old in previews.glob("slide-*.png"):
            old.unlink()
        artifacts = [artifact(output, final_pdf, "pdf")]
        inspection_pages = []
        for number, source in enumerate(generated, 1):
            destination = previews / f"slide-{number:03d}.png"
            shutil.copyfile(source, destination)
            record = artifact(output, destination, "png")
            record["pixel_dimensions"] = png_size(destination)
            artifacts.append(record)
            inspection_pages.append({"slide_number": number, "status": "not_reviewed", "reviewer": "",
                                     "source_png_sha256": record["sha256"], "defects": [], "notes": ""})
        base.update({"status": "rendered_machine_checked", "slide_count": static["slide_count"],
                     "artifacts": artifacts, "visual_inspection": {"status": "not_reviewed"},
                     "limitations": ["Machine-render success does not certify visual quality, font fidelity, narrative quality, or science."]})
        write_json(args.inspection_template, {"schema_version": "1.0", "slides": inspection_pages})
        return base
    except (OSError, RenderError, subprocess.TimeoutExpired) as exc:
        base["error"] = str(exc)
        base["limitations"] = ["Rendering or machine audit did not complete; retain the editable PPTX and report partial."]
        raise RenderError(str(exc)) from exc
    finally:
        base["observed_at"] = datetime.now(timezone.utc).isoformat()
        write_json(log_path, base)


def inside(root: Path, raw: str) -> Path:
    path = Path(raw)
    path = path if path.is_absolute() else root / path
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise RenderError(f"Artifact path escapes render-log root: {raw}") from exc
    return resolved


def check_current(log_path: str | Path, inspection_path: str | Path | None) -> dict[str, Any]:
    log_path = Path(log_path).resolve()
    root = log_path.parent
    errors: list[str] = []
    try:
        log = load_json(log_path)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "errors": [f"Cannot read render log: {exc}"]}
    if log.get("status") != "rendered_machine_checked":
        errors.append(f"Render log status is {log.get('status')!r}, not rendered_machine_checked.")
    try:
        source = log["source"]
        source_path = Path(source["path"])
        if not source_path.is_file() or sha256(source_path) != source.get("sha256"):
            errors.append("PPTX changed after rendering or is missing; rerender.")
        artifacts = log.get("artifacts", [])
        hashes = {}
        pngs = []
        for record in artifacts:
            path = inside(root, record["path"])
            if not path.is_file() or sha256(path) != record.get("sha256"):
                errors.append(f"Stale or missing rendered artifact: {record.get('path')}")
            hashes[str(path.resolve())] = record.get("sha256")
            if record.get("kind") == "png":
                pngs.append(record)
        if len(pngs) != log.get("slide_count") or not any(x.get("kind") == "pdf" for x in artifacts):
            errors.append("PDF/PNG count does not match the logged slide count.")
    except (KeyError, TypeError, OSError, RenderError) as exc:
        errors.append(str(exc))
        pngs = []
    if not inspection_path:
        errors.append("Visual inspection JSON was not supplied; no reviewed status is inferred.")
    else:
        try:
            inspection = load_json(inspection_path)
            pages = inspection.get("slides", [])
            if len(pages) != len(pngs):
                errors.append("Inspection slide count differs from rendered PNG count.")
            by_number = {p.get("slide_number"): p for p in pages if isinstance(p, dict)}
            for record in pngs:
                number = int(re.search(r"(\d+)", Path(record["path"]).stem).group(1))
                page = by_number.get(number)
                if not page or page.get("status") != "reviewed" or not str(page.get("reviewer", "")).strip():
                    errors.append(f"Slide {number} lacks attributed reviewed inspection.")
                elif page.get("defects"):
                    errors.append(f"Slide {number} has unresolved recorded defects.")
                expected = hashes.get(str(inside(root, record["path"])))
                if page and page.get("source_png_sha256") != expected:
                    errors.append(f"Slide {number} inspection does not match current PNG hash.")
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, RenderError) as exc:
            errors.append(f"Invalid inspection: {exc}")
    return {"ok": not errors, "errors": errors,
            "scope": "Current-file and recorded-inspection audit only; science and rhetorical quality are not certified."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    render = sub.add_parser("render")
    render.add_argument("pptx")
    render.add_argument("--output-dir", required=True)
    render.add_argument("--work-dir", required=True)
    render.add_argument("--log", required=True)
    render.add_argument("--inspection-template", required=True)
    render.add_argument("--soffice")
    render.add_argument("--pdftoppm")
    render.add_argument("--dpi", type=int, default=144)
    render.add_argument("--timeout", type=int, default=240)
    check = sub.add_parser("check")
    check.add_argument("--log", required=True)
    check.add_argument("--inspection")
    args = parser.parse_args(argv)
    try:
        if args.command == "render":
            if args.dpi <= 0 or args.timeout <= 0:
                raise RenderError("dpi and timeout must be positive.")
            record = render_deck(args)
            print(json.dumps({"ok": True, "status": record["status"], "log": args.log}, ensure_ascii=False))
            return 0
        report = check_current(args.log, args.inspection)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1
    except (RenderError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
