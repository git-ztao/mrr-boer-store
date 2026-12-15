#!/usr/bin/env python3
"""Render current chart SVG to real PDF/PNG and atomically record observed hashes.

Auto renderer order: PyMuPDF, CairoSVG, Inkscape. An explicit custom no-shell
command remains available. No scientific content or data mapping is modified.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from validate_common import check_pdf, check_png


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def run(command, timeout):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def _configuration_for(name, args):
    if name == "pymupdf":
        if importlib.util.find_spec("pymupdf") is None:
            raise ValueError("PyMuPDF is not importable in this Python runtime")
        import pymupdf
        return {"name": "pymupdf", "version": getattr(pymupdf, "__version__", "observed"), "executable": None}
    if name == "cairosvg":
        if importlib.util.find_spec("cairosvg") is None:
            raise ValueError("CairoSVG is not importable in this Python runtime")
        completed = run([sys.executable, "-c", "import cairosvg; print(cairosvg.__version__)"], args.timeout)
        if completed.returncode != 0:
            raise ValueError("could not observe CairoSVG version: " + completed.stderr.strip())
        return {"name": "cairosvg", "version": completed.stdout.strip(), "executable": None}
    if name == "inkscape":
        executable = shutil.which("inkscape")
        if not executable:
            raise ValueError("Inkscape executable was not found")
        completed = run([executable, "--version"], args.timeout)
        if completed.returncode != 0:
            raise ValueError("could not observe Inkscape version: " + completed.stderr.strip())
        return {"name": "inkscape", "version": completed.stdout.strip(), "executable": executable}
    raise ValueError("unknown renderer: " + name)


def renderer_configuration(args):
    selected = args.renderer
    if selected == "command":
        if not args.command or not args.renderer_version:
            raise ValueError("--renderer command requires --command and an actually observed --renderer-version")
        return {"name": "custom-command", "version": args.renderer_version, "executable": None}
    candidates = ["pymupdf", "cairosvg", "inkscape"] if selected == "auto" else [selected]
    errors = []
    for candidate in candidates:
        try:
            return _configuration_for(candidate, args)
        except Exception as exc:
            errors.append(f"{candidate}: {exc}")
    if selected == "auto":
        raise ValueError("no supported renderer found in auto mode (" + " | ".join(errors)
                         + "); provide PyMuPDF/CairoSVG/Inkscape, use render_svg.py auto, or use --renderer command")
    raise ValueError(errors[0] if errors else "renderer unavailable")


def render_pymupdf(source, output, output_format, dpi, png_width=None, png_height=None):
    import pymupdf
    document = pymupdf.open(str(source))
    try:
        if document.page_count < 1:
            raise ValueError("SVG produced no page")
        pdf_bytes = document.convert_to_pdf()
    finally:
        document.close()
    if not pdf_bytes:
        raise ValueError("PyMuPDF returned empty PDF data")
    if output_format == "pdf":
        output.write_bytes(pdf_bytes)
        return
    rendered = pymupdf.open("pdf", pdf_bytes)
    try:
        page = rendered[0]
        zoom_x = dpi / 72.0
        zoom_y = dpi / 72.0
        if png_width:
            zoom_x = png_width / page.rect.width
            zoom_y = zoom_x if not png_height else png_height / page.rect.height
        elif png_height:
            zoom_y = png_height / page.rect.height
            zoom_x = zoom_y
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom_x, zoom_y), alpha=False)
        pixmap.save(str(output))
    finally:
        rendered.close()


def render_command(args, configuration, output_format, source, output):
    values = {"input": str(source), "output": str(output), "format": output_format,
              "dpi": args.dpi, "width": args.png_width or "", "height": args.png_height or ""}
    if configuration["name"] == "cairosvg":
        command = [sys.executable, "-m", "cairosvg", str(source), "-o", str(output), "--dpi", str(args.dpi)]
        if output_format == "png":
            if args.png_width:
                command += ["--output-width", str(args.png_width)]
            if args.png_height:
                command += ["--output-height", str(args.png_height)]
        return command
    if configuration["name"] == "inkscape":
        command = [configuration["executable"], str(source), "--export-type=" + output_format,
                   "--export-filename=" + str(output)]
        if output_format == "png":
            command += ["--export-dpi=" + str(args.dpi)]
            if args.png_width:
                command += ["--export-width=" + str(args.png_width)]
            if args.png_height:
                command += ["--export-height=" + str(args.png_height)]
        return command
    tokens = shlex.split(args.command, posix=(os.name != "nt"))
    if not tokens:
        raise ValueError("custom renderer command is empty")
    try:
        return [token.format_map(values) for token in tokens]
    except KeyError as exc:
        raise ValueError(f"unknown custom renderer placeholder: {exc}") from None

def valid_export(path, output_format):
    checks = []
    callback = lambda name, ok, detail: checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})
    if output_format == "png":
        check_png(path, callback)
    else:
        check_pdf(path, callback)
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--svg", required=True, type=Path)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--png", required=True, type=Path)
    parser.add_argument("--provenance", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--renderer", choices=["auto", "pymupdf", "cairosvg", "inkscape", "command"], default="auto")
    parser.add_argument("--command", help="custom no-shell command; placeholders: {input} {output} {format} {dpi} {width} {height}")
    parser.add_argument("--renderer-version", help="observed custom renderer version; required with --renderer command")
    parser.add_argument("--dpi", type=float, default=300.0)
    parser.add_argument("--png-width", type=int)
    parser.add_argument("--png-height", type=int)
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()
    attempts = []
    provenance = None
    renderer_name = args.renderer
    try:
        if not math.isfinite(args.dpi) or args.dpi <= 0 or args.timeout <= 0:
            raise ValueError("dpi and timeout must be finite and positive")
        if args.png_width is not None and args.png_width <= 0 or args.png_height is not None and args.png_height <= 0:
            raise ValueError("PNG dimensions must be positive")
        source_hash = sha256(args.svg)
        provenance = json.loads(args.provenance.read_text(encoding="utf-8-sig"))
        if not isinstance(provenance, dict) or not isinstance(provenance.get("exports"), list):
            raise ValueError("provenance must be an object with an exports array; build with --mapping first")
        targets = {args.pdf.name, args.png.name}
        provenance["exports"] = [record for record in provenance["exports"]
                                 if not isinstance(record, dict) or Path(str(record.get("path", ""))).name not in targets]
        atomic_json(args.provenance, provenance)  # stale success records are removed before attempting exports
        configuration = renderer_configuration(args)
        renderer_name = configuration["name"]
        for output_format, output in (("pdf", args.pdf), ("png", args.png)):
            output.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary = tempfile.mkstemp(prefix=output.name + ".", suffix="." + output_format, dir=output.parent)
            os.close(descriptor)
            os.unlink(temporary)
            temporary = Path(temporary)
            attempt = {"format": output_format, "path": str(output), "status": "failed"}
            try:
                if configuration["name"] == "pymupdf":
                    command = [sys.executable, str(Path(__file__).resolve()), "--svg", str(args.svg),
                               "--pdf", str(args.pdf), "--png", str(args.png), "--renderer", "pymupdf",
                               "--dpi", str(args.dpi)]
                    attempt["command"] = shlex.join(command)
                    attempt["returncode"] = 0
                    render_pymupdf(args.svg, temporary, output_format, args.dpi, args.png_width, args.png_height)
                else:
                    command = render_command(args, configuration, output_format, args.svg, temporary)
                    completed = run(command, args.timeout)
                    attempt["command"] = shlex.join(command)
                    attempt["returncode"] = completed.returncode
                    if completed.returncode != 0:
                        raise ValueError("renderer exited %s: %s" % (completed.returncode, (completed.stderr or completed.stdout).strip()[-1200:]))
                checks = valid_export(temporary, output_format)
                attempt["checks"] = checks
                if any(check["status"] != "pass" for check in checks):
                    raise ValueError("rendered file failed structural validation")
                if sha256(args.svg) != source_hash:
                    raise ValueError("SVG changed during rendering; exports were not accepted")
                os.replace(str(temporary), str(output))
                record = {"path": str(output), "renderer": configuration["name"],
                          "version": configuration["version"], "command": attempt["command"],
                          "source_sha256": source_hash, "sha256": sha256(output),
                          "format": output_format, "requested_dpi": args.dpi,
                          "status": "rendered and structurally checked"}
                if output_format == "png":
                    data = output.read_bytes()
                    record["pixel_dimensions"] = list(struct.unpack(">II", data[16:24]))
                provenance["exports"] = [item for item in provenance["exports"]
                                         if not isinstance(item, dict) or Path(str(item.get("path", ""))).name != output.name]
                provenance["exports"].append(record)
                atomic_json(args.provenance, provenance)
                attempt["status"] = "pass"
                attempt["sha256"] = record["sha256"]
            except Exception as exc:
                attempt["error"] = str(exc)
                try:
                    temporary.unlink()
                except OSError:
                    pass
            attempts.append(attempt)
    except Exception as exc:
        attempts.append({"format": "setup", "status": "failed", "error": str(exc)})
    succeeded = sum(attempt["status"] == "pass" for attempt in attempts)
    failed = len(attempts) - succeeded
    payload = {"status": "pass" if succeeded == 2 and failed == 0 else "fail",
               "renderer": renderer_name,
               "counters": {"exports_succeeded": succeeded, "exports_failed": failed}, "attempts": attempts,
               "scope": "real renderer execution, current-source/output hashes, PNG/PDF structure; no font, color, DPI-metadata or visual-compliance claim"}
    try:
        atomic_json(args.report, payload)
    except OSError as exc:
        print("ERROR: could not write export report: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "pass" else 2


if __name__ == "__main__":
    sys.exit(main())
