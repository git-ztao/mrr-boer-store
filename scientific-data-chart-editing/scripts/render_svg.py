#!/usr/bin/env python3
"""Render the current editable SVG to real PDF and PNG with observed metadata.

Auto-detect order: PyMuPDF, CairoSVG, Inkscape, rsvg-convert, Playwright.
Writes no scientific content. Fails nonzero when no real export is produced.
"""
from __future__ import annotations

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


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def check_pdf(path: Path) -> None:
    data = path.read_bytes()
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise ValueError("output is not a structurally recognizable PDF")
    if b"startxref" not in data[-32768:]:
        raise ValueError("output PDF lacks a final startxref marker")


def check_png(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        raise ValueError("output is not a PNG")
    if data[12:16] != b"IHDR":
        raise ValueError("PNG does not start with IHDR")
    width, height = struct.unpack(">II", data[16:24])
    if width <= 0 or height <= 0:
        raise ValueError("PNG dimensions are not positive")
    if b"IEND" not in data[-64:]:
        raise ValueError("PNG lacks IEND")
    return width, height


def run(command: list[str], timeout: float):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def detect_renderer(selected: str, timeout: float):
    order = [selected] if selected != "auto" else ["pymupdf", "cairosvg", "inkscape", "rsvg", "playwright"]
    errors = []
    for name in order:
        try:
            if name == "pymupdf":
                if importlib.util.find_spec("pymupdf") is None:
                    raise RuntimeError("PyMuPDF not importable")
                import pymupdf
                return {"name": "pymupdf", "version": getattr(pymupdf, "__version__", "observed"), "executable": None}
            if name == "cairosvg":
                if importlib.util.find_spec("cairosvg") is None:
                    raise RuntimeError("CairoSVG not importable")
                import cairosvg
                return {"name": "cairosvg", "version": getattr(cairosvg, "__version__", "observed"), "executable": None}
            if name == "inkscape":
                executable = shutil.which("inkscape")
                if not executable:
                    raise RuntimeError("Inkscape executable not found")
                result = run([executable, "--version"], timeout)
                if result.returncode != 0:
                    raise RuntimeError(result.stderr.strip() or "could not observe Inkscape version")
                return {"name": "inkscape", "version": result.stdout.strip(), "executable": executable}
            if name == "rsvg":
                executable = shutil.which("rsvg-convert") or shutil.which("rsvg-convert.exe")
                if not executable:
                    raise RuntimeError("rsvg-convert executable not found")
                result = run([executable, "--version"], timeout)
                if result.returncode != 0:
                    raise RuntimeError(result.stderr.strip() or "could not observe rsvg-convert version")
                return {"name": "rsvg-convert", "version": result.stdout.strip(), "executable": executable}
            if name == "playwright":
                if importlib.util.find_spec("playwright") is None:
                    raise RuntimeError("Playwright Python package not importable")
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    version = browser.version
                    browser.close()
                return {"name": "playwright-chromium", "version": version, "executable": None}
            raise RuntimeError(f"unknown renderer: {name}")
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    raise RuntimeError("no usable SVG renderer; attempted " + " | ".join(errors))


def render_pymupdf(svg: Path, pdf: Path, png: Path, dpi: float):
    import pymupdf
    document = pymupdf.open(str(svg))
    if document.page_count < 1:
        raise ValueError("SVG produced no page")
    pdf_bytes = document.convert_to_pdf()
    if not pdf_bytes:
        raise ValueError("PyMuPDF returned empty PDF data")
    pdf.write_bytes(pdf_bytes)
    rendered = pymupdf.open("pdf", pdf_bytes)
    pixmap = rendered[0].get_pixmap(matrix=pymupdf.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
    pixmap.save(str(png))
    rendered.close()
    document.close()


def render_cairosvg(svg: Path, pdf: Path, png: Path, dpi: float):
    import cairosvg
    cairosvg.svg2pdf(url=str(svg), write_to=str(pdf), dpi=dpi)
    cairosvg.svg2png(url=str(svg), write_to=str(png), dpi=dpi)


def render_cli(configuration, svg: Path, pdf: Path, png: Path, dpi: float, timeout: float):
    exe = configuration["executable"]
    if configuration["name"] == "inkscape":
        results = []
        for target in (pdf, png):
            command = [exe, str(svg), "--export-type=" + target.suffix[1:], "--export-filename=" + str(target)]
            if target == png:
                command.append("--export-dpi=" + str(dpi))
            results.append(run(command, timeout))
    else:
        results = []
        command = [exe, "--format=pdf", "--output=" + str(pdf), str(svg)]
        results.append(run(command, timeout))
        command = [exe, "--format=png", "--dpi=" + str(dpi), "--output=" + str(png), str(svg)]
        results.append(run(command, timeout))
    for result in results:
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout).strip()[-1200:] or "renderer command failed")


def render_playwright(svg: Path, pdf: Path, png: Path, dpi: float, timeout: float):
    from playwright.sync_api import sync_playwright
    svg_text = svg.read_text(encoding="utf-8")
    html = "<!doctype html><html><head><meta charset='utf-8'><style>html,body{margin:0;padding:0;background:white}svg{display:block}</style></head><body>" + svg_text + "</body></html>"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(device_scale_factor=max(1.0, dpi / 96.0))
        page.set_content(html, wait_until="load")
        page.pdf(path=str(pdf), print_background=True, margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, prefer_css_page_size=True)
        page.locator("svg").first.screenshot(path=str(png), timeout=int(timeout * 1000))
        browser.close()


def relative_to_output(path: Path, log_path: Path) -> str:
    try:
        return path.resolve().relative_to(log_path.parent.resolve()).as_posix()
    except ValueError:
        return str(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--svg", required=True, type=Path)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--png", required=True, type=Path)
    parser.add_argument("--renderer", choices=["auto", "pymupdf", "cairosvg", "inkscape", "rsvg", "playwright"], default="auto")
    parser.add_argument("--dpi", type=float, default=300.0)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--provenance", type=Path, help="optional JSON object with an exports array to update")
    parser.add_argument("--render-log", type=Path, help="optional render-log.json for diagram skills")
    parser.add_argument("--report", type=Path, help="optional JSON render report")
    args = parser.parse_args()

    report = {"status": "failed", "attempts": [], "exports": []}
    try:
        if not args.svg.is_file():
            raise ValueError(f"SVG not found: {args.svg}")
        if not math.isfinite(args.dpi) or args.dpi <= 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError("dpi and timeout must be finite and positive")
        for target in (args.pdf, args.png):
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.resolve() == args.svg.resolve():
                raise ValueError("output path must not overwrite the editable SVG")
        source_hash = sha256(args.svg)
        configuration = detect_renderer(args.renderer, args.timeout)
        svg_before = args.svg.stat().st_mtime_ns
        temporary_pdf = args.pdf.with_name(args.pdf.name + ".tmp.pdf")
        temporary_png = args.png.with_name(args.png.name + ".tmp.png")
        for temporary in (temporary_pdf, temporary_png):
            if temporary.exists():
                temporary.unlink()
        try:
            if configuration["name"] == "pymupdf":
                render_pymupdf(args.svg, temporary_pdf, temporary_png, args.dpi)
            elif configuration["name"] == "cairosvg":
                render_cairosvg(args.svg, temporary_pdf, temporary_png, args.dpi)
            elif configuration["name"] == "playwright-chromium":
                render_playwright(args.svg, temporary_pdf, temporary_png, args.dpi, args.timeout)
            else:
                render_cli(configuration, args.svg, temporary_pdf, temporary_png, args.dpi, args.timeout)
            check_pdf(temporary_pdf)
            width, height = check_png(temporary_png)
            if sha256(args.svg) != source_hash or args.svg.stat().st_mtime_ns != svg_before:
                raise ValueError("editable SVG changed during rendering; outputs rejected")
            os.replace(temporary_pdf, args.pdf)
            os.replace(temporary_png, args.png)
        finally:
            for temporary in (temporary_pdf, temporary_png):
                try:
                    if temporary.exists():
                        temporary.unlink()
                except OSError:
                    pass

        command = f"render_svg.py --svg {args.svg} --pdf {args.pdf} --png {args.png} --renderer {configuration['name']} --dpi {args.dpi}"
        records = []
        for output, fmt in ((args.pdf, "pdf"), (args.png, "png")):
            record = {
                "path": str(output), "format": fmt, "renderer": configuration["name"],
                "version": configuration["version"], "command": command,
                "source_sha256": source_hash, "sha256": sha256(output),
                "requested_dpi": args.dpi, "status": "rendered and structurally checked",
            }
            if fmt == "png":
                record["pixel_dimensions"] = [width, height]
            records.append(record)
        report.update({"status": "pass", "renderer": configuration["name"],
                       "version": configuration["version"], "source_sha256": source_hash,
                       "exports": records, "counters": {"exports_succeeded": 2, "exports_failed": 0}})

        if args.provenance:
            if not args.provenance.is_file():
                raise ValueError(f"provenance file not found: {args.provenance} (create it with an exports array first)")
            payload = json.loads(args.provenance.read_text(encoding="utf-8-sig"))
            if not isinstance(payload, dict):
                raise ValueError("provenance root must be an object")
            existing = payload.get("exports", [])
            if not isinstance(existing, list):
                raise ValueError("provenance exports must be an array")
            names = {args.pdf.name, args.png.name}
            payload["exports"] = [item for item in existing if not isinstance(item, dict) or Path(str(item.get("path", ""))).name not in names]
            payload["exports"].extend(records)
            atomic_json(args.provenance, payload)
        if args.render_log:
            artifacts = [
                {"path": relative_to_output(args.pdf, args.render_log), "kind": "pdf", "sha256": sha256(args.pdf)},
                {"path": relative_to_output(args.png, args.render_log), "kind": "png", "sha256": sha256(args.png)},
            ]
            log = {
                "source": {"path": relative_to_output(args.svg, args.render_log), "sha256": source_hash},
                "renderer": configuration["name"], "version": configuration["version"], "command": command,
                "artifacts": artifacts,
                "visual_inspection": {"status": "unreviewed", "reviewer": "", "defects": [],
                                      "note": "Renderer completed; the acting agent must inspect the actual preview and replace this entry with attributed observations."},
            }
            atomic_json(args.render_log, log)
        if args.report:
            atomic_json(args.report, report)
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = f"{type(exc).__name__}: {exc}"
        if args.report:
            try:
                atomic_json(args.report, report)
            except OSError:
                pass
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
