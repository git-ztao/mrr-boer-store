#!/usr/bin/env python3
"""Export a real PPTX and verify matching PDF/PNG artifacts and inspections.

Uses the Python standard library for package/image checks. Export discovery
prefers an actually installed LibreOffice/soffice plus pdftoppm, with a PyMuPDF
rasterization fallback when pdftoppm is absent. Externally rendered PDF/PNG
files (for example from a harness office-renderer or pdf-render-tool) can be
verified with `verify`. Page counting tries pdfinfo, pypdf, then PyMuPDF.
No command success is treated as visual approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

P = "http://schemas.openxmlformats.org/presentationml/2006/main"


class RenderError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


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
                raise RenderError(f"duplicate JSON key {key!r}")
            result[key] = value
        return result

    def finite(value):
        raise RenderError(f"non-finite JSON number {value}")

    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=unique, parse_constant=finite)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RenderError(f"cannot read JSON {path}: {exc}") from exc


def executable(explicit, names):
    if explicit:
        found = shutil.which(str(explicit))
        if found:
            return found
        path = Path(explicit)
        if path.is_file():
            return str(path.resolve())
        raise RenderError(f"required executable not found: {explicit}")
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    raise RenderError(f"required executable not found; tried: {', '.join(names)}")


def discover_renderer(explicit=None):
    """Find LibreOffice on PATH or in common OS install locations."""
    if explicit:
        return executable(explicit, ())
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    candidates = []
    if os.name == "nt":
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(variable)
            if base:
                candidates.append(Path(base) / "LibreOffice" / "program" / "soffice.exe")
    elif sys.platform == "darwin":
        candidates.append(Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))
    else:
        candidates.extend([Path("/usr/bin/soffice"), Path("/usr/lib/libreoffice/program/soffice"),
                           Path("/opt/libreoffice/program/soffice")])
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise RenderError("required executable not found; tried: soffice, libreoffice and common install paths")


def resolve_rasterizer(explicit=None):
    if explicit:
        return executable(explicit, ())
    return shutil.which("pdftoppm")


def pymupdf_version(module):
    try:
        import importlib.metadata
        return importlib.metadata.version("pymupdf")
    except Exception:
        return str(getattr(module, "VersionBind", None) or getattr(module, "__version__", "unknown"))


def rasterize_with_pymupdf(pdf, previews, dpi=144):
    """Rasterize a real PDF to slide-NN.png with an installed PyMuPDF."""
    started = now()
    start = __import__("time").perf_counter()
    try:
        import fitz
    except ImportError as exc:
        raise RenderError("pdftoppm is unavailable and PyMuPDF is not installed") from exc
    previews = Path(previews)
    previews.mkdir(parents=True, exist_ok=True)
    try:
        with fitz.open(str(pdf)) as document:
            if getattr(document, "needs_pass", False):
                raise RenderError("encrypted PDF cannot be rasterized without authorization")
            count = int(document.page_count)
            for number, page in enumerate(document, 1):
                pixmap = page.get_pixmap(dpi=int(dpi))
                pixmap.save(str(previews / f"slide-{number:02d}.png"))
        return {"method": "pymupdf", "command": ["pymupdf", "rasterize", str(pdf), str(previews)],
                "version": pymupdf_version(fitz), "dpi": int(dpi), "png_count": count,
                "returncode": 0, "started_at": started, "finished_at": now(),
                "elapsed_seconds": round(__import__("time").perf_counter() - start, 6)}
    except RenderError:
        raise
    except Exception as exc:
        raise RenderError(f"PyMuPDF rasterization failed: {exc}") from exc


def run_logged(command, log_path, timeout):
    started = now()
    start = __import__("time").perf_counter()
    record = {"command": [str(x) for x in command], "started_at": started,
              "stdout_stderr_log": str(log_path), "timeout_seconds": timeout}
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    try:
        with Path(log_path).open("w", encoding="utf-8") as log:
            completed = subprocess.run([str(x) for x in command], stdout=log,
                                       stderr=subprocess.STDOUT, timeout=timeout, check=False)
        record["returncode"] = completed.returncode
    except subprocess.TimeoutExpired as exc:
        record.update({"returncode": None, "error": f"timeout: {exc}"})
    except OSError as exc:
        record.update({"returncode": None, "error": str(exc)})
    record["elapsed_seconds"] = round(__import__("time").perf_counter() - start, 6)
    record["finished_at"] = now()
    return record


def slide_count(pptx):
    try:
        with zipfile.ZipFile(pptx) as package:
            root = ET.fromstring(package.read("ppt/presentation.xml"))
            return len(root.findall(f".//{{{P}}}sldId"))
    except (OSError, zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        raise RenderError(f"cannot read PPTX slide count: {exc}") from exc


def pdf_page_count(pdf, pdfinfo, workdir):
    if pdfinfo:
        tool = shutil.which(str(pdfinfo))
        if not tool and Path(pdfinfo).is_file():
            tool = str(Path(pdfinfo).resolve())
        if not tool:
            raise RenderError(f"required executable not found: {pdfinfo}")
    else:
        tool = shutil.which("pdfinfo")
    if tool:
        log = Path(workdir) / "pdfinfo.txt"
        record = run_logged([tool, str(pdf)], log, 60)
        if record.get("returncode") != 0:
            raise RenderError(f"pdfinfo failed; see {log}")
        text = log.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"(?m)^Pages:\s+(\d+)\s*$", text)
        if not match:
            raise RenderError("pdfinfo output has no Pages field")
        return int(match.group(1)), record
    try:
        import importlib.metadata
        from pypdf import PdfReader
        reader = PdfReader(str(pdf), strict=True)
        if reader.is_encrypted:
            raise RenderError("encrypted PDF page count requires an available authorized pdfinfo workflow")
        return len(reader.pages), {"method": "pypdf", "version": importlib.metadata.version("pypdf"),
                                  "returncode": 0, "elapsed_seconds": None}
    except ImportError:
        pass
    except RenderError:
        raise
    except Exception as exc:
        raise RenderError(f"pypdf could not read actual PDF: {exc}") from exc
    try:
        import fitz
    except ImportError as exc:
        raise RenderError("PDF page count requires installed pdfinfo, pypdf, or PyMuPDF; none is available") from exc
    try:
        with fitz.open(str(pdf)) as document:
            if getattr(document, "needs_pass", False):
                raise RenderError("encrypted PDF page count requires authorization")
            return int(document.page_count), {"method": "pymupdf", "version": pymupdf_version(fitz),
                                              "returncode": 0, "elapsed_seconds": None}
    except RenderError:
        raise
    except Exception as exc:
        raise RenderError(f"PyMuPDF could not read actual PDF: {exc}") from exc


def png_record(path):
    data = Path(path).read_bytes()
    header = data[:24]
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise RenderError(f"invalid PNG: {path}")
    width, height = struct.unpack(">II", header[16:24])
    if width <= 0 or height <= 0:
        raise RenderError(f"zero-sized PNG: {path}")
    offset, has_image_data, has_end = 8, False, False
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        end = offset + 12 + length
        if end > len(data):
            raise RenderError(f"truncated PNG chunk in {path}")
        payload = data[offset + 8:offset + 8 + length]
        expected = struct.unpack(">I", data[offset + 8 + length:end])[0]
        if zlib.crc32(kind + payload) & 0xffffffff != expected:
            raise RenderError(f"PNG CRC mismatch in {path}")
        has_image_data = has_image_data or kind == b"IDAT"
        offset = end
        if kind == b"IEND":
            if length != 0 or offset != len(data):
                raise RenderError(f"invalid PNG IEND/trailing data in {path}")
            has_end = True
            break
    if not has_image_data or not has_end:
        raise RenderError(f"incomplete PNG: {path}")
    match = re.search(r"(\d+)$", Path(path).stem)
    if not match:
        raise RenderError(f"PNG filename must end in a slide number: {path.name}")
    return {"slide_number": int(match.group(1)), "path": str(path),
            "sha256": digest(path), "width": width, "height": height}


def artifact_record(path):
    path = Path(path)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest(path)}


def inspection_report(path, pptx_hash, pngs):
    errors = []
    data = load_json(path)
    records = data.get("slides") if isinstance(data, dict) else None
    if not isinstance(records, list):
        return ["inspection file must contain a slides array"], [], 0, 0
    by_number = {}
    invalid_numbers = set()
    for index, record in enumerate(records):
        prefix = f"inspection.slides[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{prefix} must be an object")
            continue
        before = len(errors)
        number = record.get("slide_number")
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            errors.append(f"{prefix}.slide_number must be a positive integer")
            continue
        if number in by_number:
            errors.append(f"duplicate inspection for slide {number}")
        by_number[number] = record
        for field in ("observer", "observation", "inspected_at"):
            if not isinstance(record.get(field), str) or not record[field].strip():
                errors.append(f"{prefix}.{field} must describe the actual observation")
        try:
            observed_at = datetime.fromisoformat(record["inspected_at"].replace("Z", "+00:00"))
            if observed_at.tzinfo is None or observed_at.utcoffset() is None:
                raise ValueError("timezone required")
        except (KeyError, ValueError, AttributeError):
            errors.append(f"{prefix}.inspected_at must be an ISO timestamp with timezone")
        findings = record.get("findings")
        if not isinstance(findings, list) or any(not isinstance(item, str) or not item.strip() for item in findings):
            errors.append(f"{prefix}.findings must be an array of nonempty strings")
        if record.get("pptx_sha256") != pptx_hash:
            errors.append(f"{prefix}.pptx_sha256 does not match the final PPTX")
        if record.get("status") not in {"pass", "repaired", "issues"}:
            errors.append(f"{prefix}.status must be pass, repaired, or issues")
        if record.get("status") == "issues" and not findings:
            errors.append(f"{prefix}.issues requires findings")
        if len(errors) > before:
            invalid_numbers.add(number)
    inspected = 0
    issue_pages = 0
    for png in pngs:
        number = png["slide_number"]
        record = by_number.get(number)
        if record is None:
            errors.append(f"missing inspection for slide {number}")
            continue
        if record.get("png_sha256") != png["sha256"]:
            errors.append(f"inspection slide {number} PNG hash does not match final preview")
        elif number not in invalid_numbers:
            inspected += 1
        if record.get("status") == "issues":
            issue_pages += 1
    for number in by_number.keys() - {item["slide_number"] for item in pngs}:
        errors.append(f"inspection references unavailable slide {number}")
    return errors, records, inspected, issue_pages


def verify(args):
    pptx, pdf, png_dir = Path(args.pptx), Path(args.pdf), Path(args.png_dir)
    errors, warnings, commands = [], [], []
    allow_missing_pdf = bool(getattr(args, "allow_missing_pdf", False))
    count = slide_count(pptx)
    pptx_hash = digest(pptx)
    pdf_status = "verified"
    if not pdf.is_file():
        if allow_missing_pdf:
            warnings.append("PDF is missing; PNG-only verification explicitly allowed by --allow-missing-pdf.")
            pdf_status = "missing_allowed"
            pages = 0
        else:
            errors.append("PDF is missing or has an invalid signature")
            pdf_status = "missing"
            pages = 0
    else:
        with pdf.open("rb") as handle:
            signature = handle.read(5)
        if signature != b"%PDF-":
            if allow_missing_pdf:
                warnings.append("PDF has an invalid signature; PNG-only verification explicitly allowed by --allow-missing-pdf.")
                pdf_status = "invalid_allowed"
                pages = 0
            else:
                errors.append("PDF is missing or has an invalid signature")
                pdf_status = "invalid"
                pages = 0
        else:
            pages, info = pdf_page_count(pdf, args.pdfinfo, Path(args.report).parent)
            commands.append(info)
            if pages != count:
                errors.append(f"PDF page count {pages} != PPTX slide count {count}")
    pngs = []
    if not png_dir.is_dir():
        errors.append(f"PNG directory does not exist: {png_dir}")
    else:
        for path in sorted(png_dir.glob("*.png")):
            try:
                pngs.append(png_record(path))
            except (OSError, RenderError) as exc:
                errors.append(str(exc))
        pngs.sort(key=lambda item: item["slide_number"])
        numbers = [item["slide_number"] for item in pngs]
        if numbers != list(range(1, len(pngs) + 1)):
            errors.append("PNG slide numbers must be unique and contiguous from 1")
        if len(pngs) != count:
            errors.append(f"PNG count {len(pngs)} != PPTX slide count {count}")
    inspection_errors, inspections, inspected, issue_pages = [], [], 0, 0
    if args.inspection:
        inspection_errors, inspections, inspected, issue_pages = inspection_report(
            args.inspection, pptx_hash, pngs)
        if args.require_inspection and issue_pages:
            inspection_errors.append(f"{issue_pages} slide(s) retain unresolved issue status")
        errors.extend(inspection_errors)
    elif args.require_inspection:
        message = "actual per-slide inspection record is required"
        errors.append(message)
        inspection_errors.append(message)
    technical_errors = len(errors) - len(inspection_errors)
    metrics = {"pptx_slides": count, "pdf_pages": pages, "png_pages": len(pngs),
               "inspected_pages": inspected, "visual_issue_pages": issue_pages,
               "technical_error_count": technical_errors,
               "inspection_error_count": len(inspection_errors)}
    return {"schema_version": "1.0", "observed_at": now(),
            "pptx": artifact_record(pptx), "pdf": artifact_record(pdf) if pdf.is_file() else None,
            "pdf_status": pdf_status,
            "pngs": pngs, "commands": commands, "warnings": warnings,
            "inspection_file": str(args.inspection) if args.inspection else None,
            "visual_inspection": "recorded" if inspections and not inspection_errors else "uninspected_or_invalid",
            "metrics": metrics, "errors": errors, "ok": not errors,
            "scientific_correctness": "not_certified", "visual_quality": "requires_review_of_recorded_observations"}


def export(args):
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    report_path = Path(args.report)
    report = {"schema_version": "1.0", "status": "running", "started_at": now(),
              "pptx": str(args.pptx), "commands": [], "ok": False}
    write_json(report_path, report)
    pdf = output / (Path(args.pptx).stem + ".pdf")
    previews = output / "previews"
    if pdf.exists() or (previews.exists() and any(previews.glob("*.png"))):
        raise RenderError("refusing to mix with stale PDF/PNG; use a new versioned output directory")
    renderer = discover_renderer(args.renderer)
    rasterizer = resolve_rasterizer(args.rasterizer)
    if not rasterizer:
        try:
            import fitz  # noqa: F401
        except ImportError as exc:
            raise RenderError("required executable not found; tried: pdftoppm; and PyMuPDF is not installed") from exc
    version_log = output / "renderer-version.txt"
    version = run_logged([renderer, "--version"], version_log, 30)
    report["commands"].append(version)
    report["renderer"] = {"executable": renderer, "version_log": str(version_log)}
    if rasterizer:
        rasterizer_version_log = output / "rasterizer-version.txt"
        rasterizer_version = run_logged([rasterizer, "-v"], rasterizer_version_log, 30)
        report["commands"].append(rasterizer_version)
        report["rasterizer"] = {"executable": rasterizer, "version_log": str(rasterizer_version_log)}
    convert = run_logged([renderer, "--headless", "--convert-to", "pdf", "--outdir",
                          str(output), str(Path(args.pptx).resolve())],
                         output / "renderer-export.txt", args.timeout)
    report["commands"].append(convert)
    write_json(report_path, report)
    if convert.get("returncode") != 0 or not pdf.is_file():
        raise RenderError(f"native PPTX export failed; see {output / 'renderer-export.txt'}")
    pages, info = pdf_page_count(pdf, args.pdfinfo, output)
    report["commands"].append(info)
    previews.mkdir(parents=True, exist_ok=True)
    if rasterizer:
        raster = run_logged([rasterizer, "-png", "-r", str(args.dpi), str(pdf),
                             str(previews / "slide")], output / "rasterizer.txt", args.timeout)
    else:
        try:
            raster = rasterize_with_pymupdf(pdf, previews, args.dpi)
            report["rasterizer"] = {"method": "pymupdf", "version": raster["version"]}
            (output / "rasterizer.txt").write_text(
                f"PyMuPDF {raster['version']} rasterized {raster['png_count']} pages at {args.dpi} dpi\n",
                encoding="utf-8")
        except RenderError as exc:
            raise RenderError(f"PDF rasterization failed: {exc}") from exc
    report["commands"].append(raster)
    write_json(report_path, report)
    if raster.get("returncode") != 0:
        raise RenderError(f"PDF rasterization failed; see {output / 'rasterizer.txt'}")
    verify_args = argparse.Namespace(pptx=args.pptx, pdf=pdf, png_dir=previews,
                                     report=report_path, pdfinfo=args.pdfinfo,
                                     inspection=None, require_inspection=False,
                                     allow_missing_pdf=False)
    checked = verify(verify_args)
    prior_commands = report["commands"]
    report.update(checked)
    report["status"] = "exported_pending_inspection" if checked["ok"] else "failed"
    report["commands"] = prior_commands + checked["commands"]
    report["ok"] = checked["ok"]
    write_json(report_path, report)
    if not checked["ok"]:
        raise RenderError("export verification failed: " + "; ".join(checked["errors"]))
    return report


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest="command", required=True)
    export_parser = sub.add_parser("export", help="Actually export PPTX to PDF and all-slide PNGs.")
    export_parser.add_argument("--pptx", required=True)
    export_parser.add_argument("--output-dir", required=True)
    export_parser.add_argument("--report", required=True)
    export_parser.add_argument("--renderer")
    export_parser.add_argument("--rasterizer")
    export_parser.add_argument("--pdfinfo")
    export_parser.add_argument("--dpi", type=int, default=144)
    export_parser.add_argument("--timeout", type=int, default=240)
    verify_parser = sub.add_parser("verify", help="Verify existing final PDF/PNGs and optional inspections.")
    for name in ("pptx", "pdf", "png-dir", "report"):
        verify_parser.add_argument("--" + name, required=True)
    verify_parser.add_argument("--pdfinfo")
    verify_parser.add_argument("--inspection")
    verify_parser.add_argument("--require-inspection", action="store_true")
    verify_parser.add_argument("--allow-missing-pdf", action="store_true",
                               help="Verify PPTX/PNG inspection even when no PDF could be produced; records a warning.")
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "export":
            if args.dpi < 72 or args.timeout <= 0:
                raise RenderError("dpi must be >=72 and timeout must be positive")
            report = export(args)
        else:
            report = verify(args)
            write_json(args.report, report)
        print(json.dumps({"ok": report["ok"], "report": str(args.report),
                          "metrics": report.get("metrics", {})}, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except (RenderError, OSError, ValueError, KeyError) as exc:
        failure = {"schema_version": "1.0", "status": "failed", "observed_at": now(),
                   "ok": False, "errors": [str(exc)],
                   "visual_inspection": "not_certified"}
        if getattr(args, "report", None):
            try:
                previous = load_json(args.report)
                if isinstance(previous, dict):
                    previous.update(failure)
                    previous["errors"] = list(previous.get("errors", [])) + [str(exc)]
                    failure = previous
            except RenderError:
                pass
            write_json(args.report, failure)
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
