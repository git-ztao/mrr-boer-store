"""Synthetic interface tests for check_result.py; no official cases or answers."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_result  # noqa: E402


def png_bytes(width=2, height=2):
    """Build a small, valid RGBA PNG entirely in memory."""
    def chunk(kind, data):
        checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    row = b"\x00" + (b"\xff\xff\xff\xff" * width)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


class CheckResultTests(unittest.TestCase):
    def setUp(self):
        workdir = os.environ.get("PAPER_PPT_TEST_WORKDIR")
        if workdir:
            self.temporary = None
            self.root = Path(workdir)
            self.root.mkdir(parents=True, exist_ok=True)
            self.clean_workdir()
            self.addCleanup(self.clean_workdir)
        else:
            self.temporary = tempfile.TemporaryDirectory()
            self.addCleanup(self.temporary.cleanup)
            self.root = Path(self.temporary.name)
        self.output = self.root
        self.case = {
            "case_id": "synthetic-deck-001",
            "output_contract": {
                "properties": {
                    "presentation": {"type": "string"},
                    "evidence": {"type": "array"},
                }
            },
        }
        self.result = {
            "case_id": "synthetic-deck-001",
            "presentation": "academic_presentation.pptx",
            "evidence": [{"slide": 1, "source": "synthetic-source"}],
            "status": "complete",
            "sources": [{"id": "S1", "path": "synthetic-paper.pdf"}],
            "uncertainties": [],
            "changes": [],
        }

    def clean_workdir(self):
        for path in self.root.iterdir():
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()

    def write_result(self, result=None):
        value = self.result if result is None else result
        (self.output / "result.json").write_text(
            json.dumps(value, ensure_ascii=False), encoding="utf-8"
        )

    def write_case(self, case=None):
        value = self.case if case is None else case
        path = self.root / "case.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def write_valid_artifacts(self):
        with zipfile.ZipFile(self.output / "academic_presentation.pptx", "w") as archive:
            archive.writestr(
                "[Content_Types].xml",
                '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
            )
            archive.writestr(
                "ppt/presentation.xml",
                '<?xml version="1.0"?><p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>',
            )
        (self.output / "academic_presentation.pdf").write_bytes(
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
            b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
        )
        (self.output / "slide-01.png").write_bytes(png_bytes())

    def check(self, case=None):
        return check_result.check(self.case if case is None else case, self.output, "deck")

    def test_complete_deck_success(self):
        self.write_result()
        self.write_valid_artifacts()
        errors, warnings = self.check()
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_complete_deck_accepts_nested_provenance(self):
        for key in ("sources", "uncertainties", "changes"):
            self.result.pop(key)
        self.result["provenance"] = {
            "sources": [{"id": "S1"}], "uncertainties": [], "changes": []
        }
        self.write_result()
        self.write_valid_artifacts()
        errors, warnings = self.check()
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_partial_with_explanation_does_not_require_binaries(self):
        self.result["status"] = "partial"
        self.result["uncertainties"] = [
            {"kind": "missing_dependency", "description": "synthetic export unavailable"}
        ]
        self.write_result()
        errors, warnings = self.check()
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_partial_without_explanation_fails(self):
        self.result["status"] = "partial"
        self.write_result()
        errors, _ = self.check()
        self.assertIn("partial result: explain limits in uncertainties", errors)

    def test_identity_contract_and_required_record_failures(self):
        self.result["case_id"] = "different-synthetic-case"
        self.result.pop("evidence")
        self.result.pop("sources")
        self.result.pop("uncertainties")
        self.result.pop("changes")
        self.write_result()
        errors, _ = self.check()
        self.assertIn("result.json: case_id does not exactly match case.json", errors)
        self.assertIn("result.json: missing original output_contract field 'evidence'", errors)
        self.assertIn("result.json: sources record required", errors)
        self.assertIn("result.json: uncertainties record required", errors)
        self.assertIn("result.json: changes record required", errors)

    def test_declared_contract_type_is_checked(self):
        self.result["presentation"] = 42
        self.write_result()
        self.write_valid_artifacts()
        errors, _ = self.check()
        self.assertIn(
            "result.json: field 'presentation' does not match declared type string", errors
        )

    def test_complete_requires_pptx_pdf_and_png(self):
        self.write_result()
        errors, _ = self.check()
        for extension in (".pptx", ".pdf", ".png"):
            self.assertIn(f"complete result: at least one {extension} artifact required", errors)

    def test_invalid_artifact_signatures_and_empty_file_fail(self):
        self.result["status"] = "partial"
        self.result["uncertainties"] = ["synthetic invalid-artifact fixture"]
        self.write_result()
        (self.output / "bad.pptx").write_bytes(b"not a zip package")
        (self.output / "bad.pdf").write_bytes(b"not a pdf")
        (self.output / "bad.png").write_bytes(b"not a png")
        (self.output / "empty.txt").write_bytes(b"")
        errors, _ = self.check()
        self.assertTrue(any("invalid PPTX bad.pptx" in error for error in errors))
        self.assertIn("artifact: invalid PDF signature: bad.pdf", errors)
        self.assertIn("artifact: invalid PNG signature: bad.png", errors)
        self.assertIn("artifact: empty file: empty.txt", errors)

    def test_incomplete_pptx_and_zero_png_dimensions_fail(self):
        self.result["status"] = "partial"
        self.result["uncertainties"] = ["synthetic invalid-container fixture"]
        self.write_result()
        with zipfile.ZipFile(self.output / "incomplete.pptx", "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
        (self.output / "zero.png").write_bytes(png_bytes(width=0, height=2))
        errors, _ = self.check()
        self.assertIn("artifact: incomplete PPTX package: incomplete.pptx", errors)
        self.assertIn("artifact: zero PNG dimension: zero.png", errors)

    def test_nonfinite_and_duplicate_json_are_rejected(self):
        (self.output / "result.json").write_text(
            '{"case_id": NaN, "case_id": "duplicate"}', encoding="utf-8"
        )
        errors, _ = self.check()
        self.assertTrue(any("NaN" in error for error in errors))
        (self.output / "result.json").write_text(
            '{"case_id": "first", "case_id": "second"}', encoding="utf-8"
        )
        errors, _ = self.check()
        self.assertTrue(any("duplicate JSON key" in error for error in errors))

    def test_cli_exit_codes_and_report(self):
        case_path = self.write_case()
        self.write_result()
        self.write_valid_artifacts()
        report_path = self.root / "check.json"
        arguments = [
            "--case", str(case_path), "--output-dir", str(self.output),
            "--kind", "deck", "--report", str(report_path),
        ]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, check_result.main(arguments))
        self.assertTrue(json.loads(report_path.read_text(encoding="utf-8"))["valid"])
        self.result["case_id"] = "cli-synthetic-mismatch"
        self.write_result()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(1, check_result.main(arguments))
        case_path.write_text("{", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(2, check_result.main(arguments))


    def test_partial_scaffold_with_null_contract_fields_does_not_raise_type_errors(self):
        self.result["status"] = "partial"
        self.result["presentation"] = None
        self.result["evidence"] = None
        self.result["uncertainties"] = ["synthetic unfinished extraction"]
        self.write_result()
        errors, _ = self.check()
        self.assertEqual([], errors)

    def test_embedded_json_string_and_list_valued_contracts(self):
        embedded = {"case_id": "embedded", "output_contract": json.dumps(
            {"properties": {"deck": {"type": "string"}, "preview": {"type": "array"}}})}
        self.assertEqual((["deck", "preview"], []),
                         check_result.expected_fields(embedded["output_contract"]))
        self.case["output_contract"] = {"deck": ["pptx"], "status": "string", "required": ["deck", "status"]}
        self.result = {
            "case_id": "synthetic-deck-001", "deck": "academic_presentation.pptx",
            "status": "complete", "sources": [{"id": "S1"}], "uncertainties": [], "changes": [],
        }
        self.write_result()
        self.write_valid_artifacts()
        errors, _ = self.check()
        self.assertEqual([], errors)
        fields, errors = check_result.expected_fields(embedded["output_contract"])
        self.assertEqual([], errors)
        self.assertEqual(["deck", "preview"], fields)


class ContractShapeTests(unittest.TestCase):
    def test_common_contract_shapes(self):
        self.assertEqual(
            (["deck", "evidence"], []),
            check_result.expected_fields(["deck", {"name": "evidence", "type": "array"}]),
        )
        self.assertEqual(
            (["deck", "notes"], []),
            check_result.expected_fields({"required": ["deck", "notes"], "type": "object"}),
        )
        self.assertEqual(
            (["deck", "pdf"], []),
            check_result.expected_fields({"deck": "string", "pdf": {"type": "string"}}),
        )
        self.assertEqual(
            (["deck"], []),
            check_result.expected_fields({"fields": [{"key": "deck"}]}),
        )

    def test_unsupported_contract_shape_is_explicit(self):
        fields, errors = check_result.expected_fields(42)
        self.assertEqual([], fields)
        self.assertEqual(
            ["output_contract: unsupported non-object shape; manual field check required"],
            errors,
        )


if __name__ == "__main__":
    unittest.main()
