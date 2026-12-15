#!/usr/bin/env python3
"""Synthetic success/failure tests; these are not formal cases or answers."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


contract_guard = load_module("contract_guard", ROOT / "scripts" / "contract_guard.py")
pptx_audit = load_module("pptx_audit", ROOT / "scripts" / "pptx_audit.py")
specialized_check = load_module("specialized_check", ROOT / "scripts" / "specialized_check.py")


def fixture_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def synthetic_parts() -> dict[str, str]:
    base_tree = (
        "<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id='1' name=''/><p:cNvGrpSpPr/>"
        "<p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>"
    )
    slide = (
        "<p:sld xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' "
        "xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id='1' name=''/><p:cNvGrpSpPr/>"
        "<p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>"
        "<p:sp><p:nvSpPr><p:cNvPr id='2' name='Synthetic text'/><p:cNvSpPr/>"
        "<p:nvPr><p:ph type='title'/></p:nvPr></p:nvSpPr>"
        "<p:spPr><a:xfrm><a:off x='100' y='100'/><a:ext cx='1000' cy='1000'/></a:xfrm>"
        "<a:prstGeom prst='rect'><a:avLst/></a:prstGeom></p:spPr>"
        "<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang='en-US' sz='2400'>"
        "<a:latin typeface='Synthetic Sans'/></a:rPr><a:t>Synthetic</a:t></a:r></a:p></p:txBody>"
        "</p:sp></p:spTree></p:cSld><p:clrMapOvr><a:override/></p:clrMapOvr></p:sld>"
    )
    presentation = (
        "<p:presentation xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<p:sldMasterIdLst><p:sldMasterId id='2147483648' r:id='rId1'/></p:sldMasterIdLst>"
        "<p:sldIdLst><p:sldId id='256' r:id='rId2'/></p:sldIdLst>"
        "<p:sldSz cx='12192000' cy='6858000'/></p:presentation>"
    )
    rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    office_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    return {
        "[Content_Types].xml": "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>",
        "_rels/.rels": f"<Relationships xmlns='{rel_ns}'><Relationship Id='rId1' Type='{office_rel}/officeDocument' Target='ppt/presentation.xml'/></Relationships>",
        "ppt/presentation.xml": presentation,
        "ppt/_rels/presentation.xml.rels": (
            f"<Relationships xmlns='{rel_ns}'>"
            f"<Relationship Id='rId1' Type='{office_rel}/slideMaster' Target='slideMasters/slideMaster1.xml'/>"
            f"<Relationship Id='rId2' Type='{office_rel}/slide' Target='slides/slide1.xml'/>"
            "</Relationships>"
        ),
        "ppt/slides/slide1.xml": slide,
        "ppt/slides/_rels/slide1.xml.rels": (
            f"<Relationships xmlns='{rel_ns}'>"
            f"<Relationship Id='rId1' Type='{office_rel}/slideLayout' Target='../slideLayouts/slideLayout1.xml'/>"
            f"<Relationship Id='rId2' Type='{office_rel}/notesSlide' Target='../notesSlides/notesSlide1.xml'/>"
            "</Relationships>"
        ),
        "ppt/slideLayouts/slideLayout1.xml": (
            "<p:sldLayout xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' "
            "xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'>"
            f"{base_tree}</p:sldLayout>"
        ),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": (
            f"<Relationships xmlns='{rel_ns}'><Relationship Id='rId1' Type='{office_rel}/slideMaster' Target='../slideMasters/slideMaster1.xml'/></Relationships>"
        ),
        "ppt/slideMasters/slideMaster1.xml": (
            "<p:sldMaster xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' "
            "xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'>"
            f"{base_tree}<p:clrMap bg1='lt1' tx1='dk1' bg2='lt2' tx2='dk2' accent1='accent1' "
            "accent2='accent2' accent3='accent3' accent4='accent4' accent5='accent5' accent6='accent6' "
            "hlink='hlink' folHlink='folHlink'/></p:sldMaster>"
        ),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": (
            f"<Relationships xmlns='{rel_ns}'>"
            f"<Relationship Id='rId1' Type='{office_rel}/slideLayout' Target='../slideLayouts/slideLayout1.xml'/>"
            f"<Relationship Id='rId2' Type='{office_rel}/theme' Target='../theme/theme1.xml'/>"
            "</Relationships>"
        ),
        "ppt/theme/theme1.xml": (
            "<a:theme xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' name='Synthetic'>"
            "<a:themeElements><a:clrScheme name='Synthetic'/><a:fontScheme name='Synthetic'/>"
            "<a:fmtScheme name='Synthetic'/></a:themeElements></a:theme>"
        ),
        "ppt/notesSlides/notesSlide1.xml": (
            "<p:notes xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' "
            "xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'>"
            "<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id='1' name=''/><p:cNvGrpSpPr/>"
            "<p:nvPr/></p:nvGrpSpPr><p:grpSpPr/><p:sp><p:nvSpPr><p:cNvPr id='2' name='Notes'/>"
            "<p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r>"
            "<a:t>Synthetic note</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:notes>"
        ),
        "ppt/notesSlides/_rels/notesSlide1.xml.rels": (
            f"<Relationships xmlns='{rel_ns}'><Relationship Id='rId1' Type='{office_rel}/slide' Target='../slides/slide1.xml'/></Relationships>"
        ),
    }


def write_package(path: Path, parts: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name, text in sorted(parts.items()):
            package.writestr(name, text.encode("utf-8"))


@contextmanager
def temporary_file(suffix: str):
    """Use a unique file in the caller's writable directory; avoid new temp dirs."""
    descriptor, raw_path = tempfile.mkstemp(prefix=".skill-test-", suffix=suffix, dir=Path.cwd())
    os.close(descriptor)
    path = Path(raw_path)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


class ContractTests(unittest.TestCase):
    def test_success_and_failure_fixtures(self) -> None:
        case = fixture_json("case.json")
        success = fixture_json("result.success.json")
        failure = fixture_json("result.failure.json")
        with temporary_file(".txt") as artifact:
            root = artifact.parent
            artifact.write_text("synthetic validator artifact\n", encoding="utf-8")
            success["artifacts"][0] = {"path": artifact.name}
            success["artifacts"][0]["sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
            good = contract_guard.validate_result(case, success, root)
            bad = contract_guard.validate_result(case, failure, root)
        self.assertTrue(good["ok"], good)
        self.assertFalse(bad["ok"])
        self.assertTrue(any("case_id mismatch" in error for error in bad["errors"]))
        self.assertTrue(any("output_contract field" in error for error in bad["errors"]))

    def test_scaffold_preserves_contract_and_partial_status(self) -> None:
        result = contract_guard.scaffold_result(fixture_json("case.json"))
        self.assertEqual(result["case_id"], "synthetic-validator-case")
        self.assertEqual(result["status"], "partial")
        self.assertIn("main_result", result)
        self.assertIn("evidence", result)

    def test_schema_required_metadata_is_not_mistaken_for_fields(self) -> None:
        case = {"case_id": "synthetic-schema", "output_contract": {
            "type": "object", "required": ["deck"], "additionalProperties": True}}
        result = contract_guard.scaffold_result(case)
        self.assertIn("deck", result)
        self.assertNotIn("type", result)
        self.assertNotIn("required", result)
        self.assertNotIn("additionalProperties", result)

    def test_duplicate_and_nonfinite_json_are_rejected(self) -> None:
        with temporary_file(".json") as path:
            path.write_text('{"case_id": "x", "case_id": "y"}', encoding="utf-8")
            with self.assertRaises(contract_guard.InputError):
                contract_guard.load_json(path)
            path.write_text('{"value": NaN}', encoding="utf-8")
            with self.assertRaises(contract_guard.InputError):
                contract_guard.load_json(path)

    def test_declared_types_and_null_partial_scaffold(self) -> None:
        case = fixture_json("case.json")
        scaffold = contract_guard.scaffold_result(case)
        with tempfile.TemporaryDirectory() as root:
            initialized = contract_guard.validate_result(case, scaffold, root)
            self.assertTrue(initialized["ok"], initialized)
            wrong = fixture_json("result.success.json")
            wrong["main_result"] = "not an object"
            wrong["artifacts"] = []
            report = contract_guard.validate_result(case, wrong, root)
        self.assertFalse(report["ok"])
        self.assertTrue(any("does not match declared type object" in error for error in report["errors"]))

    def test_scaffold_contract_declaring_standard_fields_is_valid_partial(self) -> None:
        case = {"case_id": "synthetic-standard-fields", "output_contract": {
            "status": {"type": "string"},
            "sources": {"type": "array"},
            "uncertainty": {"type": "array"},
            "change_records": {"type": "array"},
            "artifacts": {"type": "array"},
            "limitations": {"type": "array"},
        }}
        scaffold = contract_guard.scaffold_result(case)
        self.assertEqual(scaffold["status"], "partial")
        self.assertEqual(scaffold["sources"], [])
        self.assertEqual(scaffold["artifacts"], [])
        with tempfile.TemporaryDirectory() as root:
            report = contract_guard.validate_result(case, scaffold, root)
        self.assertTrue(report["ok"], report)

    def test_artifact_list_of_string_paths_is_validated(self) -> None:
        case = fixture_json("case.json")
        with temporary_file(".txt") as artifact:
            artifact.write_text("synthetic validator artifact\n", encoding="utf-8")
            result = fixture_json("result.success.json")
            result["artifacts"] = [artifact.name]
            report = contract_guard.validate_result(case, result, artifact.parent)
            self.assertTrue(report["ok"], report)
            result["artifacts"] = ["missing-synthetic-artifact.pptx"]
            missing = contract_guard.validate_result(case, result, artifact.parent)
            self.assertFalse(missing["ok"])
            self.assertTrue(any("does not exist" in error for error in missing["errors"]))


class SpecializedTests(unittest.TestCase):
    def arguments(self) -> dict:
        if ROOT.name == "academic-presentation-organization":
            return {"slide_count": 2, "seconds": 120}
        return {"slide_count": 1}

    def test_success_fixture(self) -> None:
        report = specialized_check.validate_specialized(
            FIXTURES / "specialized.success.json", **self.arguments()
        )
        self.assertTrue(report["ok"], report)

    def test_failure_fixture(self) -> None:
        report = specialized_check.validate_specialized(
            FIXTURES / "specialized.failure.json", **self.arguments()
        )
        self.assertFalse(report["ok"], report)
        self.assertTrue(report["errors"])


class PptxAuditTests(unittest.TestCase):
    def test_synthetic_package_success(self) -> None:
        with temporary_file(".pptx") as path:
            write_package(path, synthetic_parts())
            report = pptx_audit.audit_pptx(path, require_notes=True)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["slide_count"], 1)
        self.assertEqual(report["slides"][0]["editable_object_count"], 1)
        self.assertTrue(report["slides"][0]["layout"])
        self.assertTrue(report["slides"][0]["master"])
        self.assertTrue(report["slides"][0]["theme"])

    def test_broken_internal_relationship_failure(self) -> None:
        parts = synthetic_parts()
        del parts["ppt/slides/slide1.xml"]
        with temporary_file(".pptx") as path:
            write_package(path, parts)
            report = pptx_audit.audit_pptx(path)
        self.assertFalse(report["ok"])
        self.assertTrue(any("Broken internal relationship" in error for error in report["errors"]))

    def test_strict_geometry_failure(self) -> None:
        parts = synthetic_parts()
        parts["ppt/slides/slide1.xml"] = parts["ppt/slides/slide1.xml"].replace(
            "x='100' y='100'", "x='20000000' y='100'"
        )
        with temporary_file(".pptx") as path:
            write_package(path, parts)
            report = pptx_audit.audit_pptx(path, strict_geometry=True)
        self.assertFalse(report["ok"])
        self.assertTrue(any("out-of-bounds" in error for error in report["errors"]))
    def test_duplicate_numeric_shape_id_failure(self) -> None:
        parts = synthetic_parts()
        duplicate = ("<p:sp><p:nvSpPr><p:cNvPr id='2' name='Different name'/>"
                     "<p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/></p:sp>")
        parts["ppt/slides/slide1.xml"] = parts["ppt/slides/slide1.xml"].replace(
            "</p:spTree>", duplicate + "</p:spTree>")
        with temporary_file(".pptx") as path:
            write_package(path, parts)
            report = pptx_audit.audit_pptx(path)
        self.assertFalse(report["ok"])
        self.assertTrue(any("duplicate numeric shape ID" in error for error in report["errors"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
