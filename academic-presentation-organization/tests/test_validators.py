#!/usr/bin/env python3
"""Synthetic success/failure tests; these are not formal cases or answers."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from contextlib import contextmanager
from types import SimpleNamespace
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))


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
deck_engine = load_module("deck_engine", ROOT / "scripts" / "deck_engine.py")
render_audit = load_module("render_audit", ROOT / "scripts" / "render_audit.py")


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


def make_deck_plan(directory: Path) -> Path:
    from pptx import Presentation
    template = directory / "template.pptx"
    Presentation().save(template)
    image = directory / "synthetic-image.png"
    encoded = (ROOT / "examples" / "synthetic-image.png.b64").read_text(encoding="utf-8")
    image.write_bytes(base64.b64decode(encoded))
    plan = fixture_json("specialized.success.json")
    plan.update({"template": str(template), "default_layout": "Two Content", "min_font_pt": 14,
                 "on_overflow": "fail"})
    for page in plan["pages"]:
        page["body_placeholder"] = "body:1"
        page["visible_support"] = ["Synthetic visible support"]
        page["title_fit"] = {"max_pt": 28, "min_pt": 18, "on_overflow": "fail"}
        page["body_fit"] = {"max_pt": 20, "min_pt": 14, "on_overflow": "fail"}
    plan["pages"][0]["images"] = [{"path": str(image), "box_inches": [5.3, 1.7, 4.2, 4.4],
                                    "name": "Synthetic source image", "fit": "contain"}]
    path = directory / "narrative.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def build_deck(plan: Path, output: Path, stem: str = "deck") -> int:
    return deck_engine.main(["build", "--plan", str(plan), "--output", str(output),
                             "--change-log", str(output.parent / f"{stem}-changes.json"),
                             "--audit", str(output.parent / f"{stem}-audit.json"), "--require-notes"])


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

    def test_declared_type_and_strict_json_are_enforced(self) -> None:
        case = fixture_json("case.json")
        result = fixture_json("result.success.json")
        result["evidence"] = "not-an-array"
        with temporary_file(".txt") as artifact:
            root = artifact.parent
            artifact.write_text("synthetic", encoding="utf-8")
            report = contract_guard.validate_result(case, result, root)
        self.assertFalse(report["ok"])
        self.assertTrue(any("does not match declared type" in error for error in report["errors"]))
        aliased = dict(fixture_json("result.success.json"))
        aliased["uncertainties"] = aliased.pop("uncertainty")
        aliased["changes"] = aliased.pop("change_records")
        with temporary_file(".txt") as artifact:
            root = artifact.parent
            artifact.write_text("synthetic", encoding="utf-8")
            aliased["artifacts"] = [{"path": artifact.name,
                                     "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}]
            self.assertTrue(contract_guard.validate_result(case, aliased, root)["ok"])
        with temporary_file(".json") as bad_json:
            bad_json.write_text('{"case_id": NaN, "case_id": "duplicate"}', encoding="utf-8")
            with self.assertRaises(contract_guard.InputError):
                contract_guard.load_json(bad_json)

    def test_scaffold_fill_and_validate_with_current_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            case_path = root / "case.json"
            case_path.write_text(json.dumps(fixture_json("case.json")), encoding="utf-8")
            result_path = root / "result.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["scaffold", "--case", str(case_path), "--result", str(result_path)]), 0)
                self.assertEqual(contract_guard.main(["scaffold", "--case", str(case_path), "--result", str(result_path)]), 2)
            result = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "partial")
            artifact = root / "artifact.txt"
            artifact.write_text("synthetic artifact", encoding="utf-8")
            result.update({"status": "complete", "main_result": {"summary": "synthetic"},
                           "evidence": [], "sources": [{"source_id": "S1", "path": "synthetic.txt"}],
                           "artifacts": [{"path": artifact.name, "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}]})
            result_path.write_text(json.dumps(result), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["validate", "--case", str(case_path), "--result", str(result_path),
                                                      "--output-root", str(root)]), 0)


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


class DeckEngineTests(unittest.TestCase):
    def make_plan(self, directory: Path) -> Path:
        return make_deck_plan(directory)

    def build(self, plan: Path, output: Path, stem="deck"):
        return build_deck(plan, output, stem)

    def test_narrative_to_editable_pPTX_is_deterministic(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            plan = self.make_plan(root)
            first, second = root / "first.pptx", root / "second.pptx"
            self.assertEqual(self.build(plan, first, "first"), 0)
            self.assertEqual(self.build(plan, second, "second"), 0)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            report = pptx_audit.audit_pptx(first, require_notes=True, strict_geometry=True)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["slide_count"], 2)
            self.assertEqual(report["parts"]["media"], ["ppt/media/image1.png"])
            from pptx import Presentation
            prs = Presentation(first)
            self.assertEqual(prs.slides[0].slide_layout.name, "Two Content")
            self.assertIn("Evidence:", prs.slides[0].notes_slide.notes_text_frame.text)
            self.assertEqual(sum(1 for shape in prs.slides[0].shapes if shape.shape_type == 13), 1)

    def test_build_overflow_and_missing_image_fail_without_output(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            plan_path = self.make_plan(root)
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            plan["pages"][0]["primary_claim"] = "X" * 800
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            output = root / "overflow.pptx"
            self.assertEqual(self.build(plan_path, output, "overflow"), 2)
            self.assertFalse(output.exists())
            plan = fixture_json("specialized.success.json")
            plan["default_layout"] = 1
            plan["pages"][0]["images"] = [{"path": str(root / "absent.png"), "box_inches": [1, 1, 2, 2]}]
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            output = root / "missing.pptx"
            self.assertEqual(self.build(plan_path, output, "missing"), 2)
            self.assertFalse(output.exists())

    def test_targeted_ooxml_edit_preserves_package_parts(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            plan = self.make_plan(root)
            source = root / "source.pptx"
            self.assertEqual(self.build(plan, source, "source"), 0)
            from pptx import Presentation
            title = Presentation(source).slides[0].shapes.title.name
            operations = root / "operations.json"
            operations.write_text(json.dumps({"operations": [
                {"op": "replace_text", "slide": 1, "shape": title, "text": "Synthetic edited claim", "reason": "synthetic edit"},
                {"op": "set_notes", "slide": 2, "text": "Synthetic revised notes", "reason": "synthetic edit"}
            ]}), encoding="utf-8")
            output = root / "edited.pptx"
            code = deck_engine.main(["edit", "--source", str(source), "--operations", str(operations),
                                     "--output", str(output), "--change-log", str(root / "edit.json"),
                                     "--audit", str(root / "edit-audit.json"), "--require-notes"])
            self.assertEqual(code, 0)
            record = json.loads((root / "edit.json").read_text(encoding="utf-8"))
            self.assertGreater(record["preservation"]["unchanged_common_part_count"], 0)
            self.assertEqual(Presentation(output).slides[0].shapes.title.text, "Synthetic edited claim")

    def test_adapt_to_actual_template_preserves_notes_and_media_and_changes_layout(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            plan = self.make_plan(root)
            source = root / "source.pptx"
            self.assertEqual(self.build(plan, source, "source"), 0)
            from pptx import Presentation
            from pptx.util import Inches
            target = root / "target-template.pptx"
            template = Presentation()
            template.slide_width = Inches(10)
            template.slide_height = Inches(7.5)
            template.save(target)
            adapt_plan = root / "adapt-plan.json"
            adapt_plan.write_text(json.dumps({
                "default_layout": "Title and Content",
                "resize_geometry": True,
                "slides": [{"slide": 1, "reason": "synthetic template adaptation"}, {"slide": 2}]
            }), encoding="utf-8")
            output = root / "adapted.pptx"
            code = deck_engine.main([
                "adapt", "--source", str(source), "--template", str(target), "--plan", str(adapt_plan),
                "--output", str(output), "--change-log", str(root / "adapt.json"),
                "--audit", str(root / "adapt-audit.json"), "--template-map", str(root / "template-map.json"),
                "--deviations", str(root / "deviations.json"), "--require-notes"
            ])
            self.assertEqual(code, 0)
            report = pptx_audit.audit_pptx(output, require_notes=True)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["slide_count"], 2)
            self.assertEqual(report["parts"]["media"], ["ppt/media/image1.png"])
            adapted = Presentation(output)
            self.assertEqual(adapted.slides[0].slide_layout.name, "Title and Content")
            self.assertIn("Evidence:", adapted.slides[0].notes_slide.notes_text_frame.text)
            record = json.loads((root / "adapt.json").read_text(encoding="utf-8"))
            self.assertEqual(record["operation"], "adapt")
            self.assertGreater(record["preservation"]["unchanged_common_part_count"], 0)
            template_map = json.loads((root / "template-map.json").read_text(encoding="utf-8"))
            self.assertEqual(len(template_map["slides"]), 2)

    def test_build_scaffold_contract_and_final_validate_end_to_end(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            output_dir = root / "output"
            output_dir.mkdir()
            case = {"case_id": "synthetic-e2e-presentation",
                    "output_contract": {"fields": {
                        "main_result": {"type": "object"},
                        "presentation": {"type": "string"},
                        "evidence": {"type": "array"}
                    }}}
            case_path = root / "case.json"
            case_path.write_text(json.dumps(case), encoding="utf-8")
            result_path = output_dir / "result.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["scaffold", "--case", str(case_path), "--result", str(result_path)]), 0)
            scaffold = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertEqual(scaffold["status"], "partial")
            self.assertTrue({"case_id", "main_result", "presentation", "evidence"} <= set(scaffold))
            plan = make_deck_plan(root)
            deck = output_dir / "presentation.pptx"
            self.assertEqual(build_deck(plan, deck), 0)
            report = pptx_audit.audit_pptx(deck, require_notes=True, strict_geometry=True)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["slide_count"], 2)
            proof = output_dir / "deck-audit.json"
            self.assertTrue(proof.is_file())
            result = scaffold
            result.update({
                "status": "complete",
                "main_result": {"deck": "presentation.pptx", "slide_count": 2},
                "presentation": "presentation.pptx",
                "evidence": [{"source_id": "S1", "locator": "synthetic fixture"}],
                "sources": [{"source_id": "S1", "path": "synthetic-input"}],
                "artifacts": [{"path": "presentation.pptx", "sha256": hashlib.sha256(deck.read_bytes()).hexdigest()},
                              {"path": "deck-audit.json", "sha256": hashlib.sha256(proof.read_bytes()).hexdigest()}],
                "uncertainty": [],
                "limitations": ["Synthetic end-to-end test only; no real renderer was available."],
                "change_records": [{"change": "synthetic build"}],
            })
            result_path.write_text(json.dumps(result), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["validate", "--case", str(case_path), "--result", str(result_path),
                                                      "--output-root", str(output_dir)]), 0)
            result["artifacts"][0]["sha256"] = "0" * 64
            result_path.write_text(json.dumps(result), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["validate", "--case", str(case_path), "--result", str(result_path),
                                                      "--output-root", str(output_dir)]), 1)


class RenderAuditTests(unittest.TestCase):
    def test_current_render_and_inspection_success_then_stale_failure(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "presentation.pptx"
            source.write_bytes(b"synthetic source")
            pdf = root / "presentation.pdf"
            pdf.write_bytes(b"%PDF-synthetic")
            previews = root / "previews"
            previews.mkdir()
            png = previews / "slide-001.png"
            png.write_bytes(b"synthetic png")
            records = [{"path": pdf.name, "kind": "pdf", "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest()},
                       {"path": "previews/slide-001.png", "kind": "png", "sha256": hashlib.sha256(png.read_bytes()).hexdigest()}]
            log = {"status": "rendered_machine_checked", "source": {"path": str(source), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
                   "slide_count": 1, "artifacts": records}
            log_path = root / "render-log.json"
            log_path.write_text(json.dumps(log), encoding="utf-8")
            inspection = root / "inspection.json"
            inspection.write_text(json.dumps({"slides": [{"slide_number": 1, "status": "reviewed", "reviewer": "synthetic-test",
                                                           "source_png_sha256": records[1]["sha256"], "defects": []}]}), encoding="utf-8")
            self.assertTrue(render_audit.check_current(log_path, inspection)["ok"])
            inspection.write_text(json.dumps({"slides": [{"slide_number": 1, "status": "not_reviewed", "reviewer": "",
                                                           "source_png_sha256": records[1]["sha256"], "defects": []}]}), encoding="utf-8")
            unreviewed = render_audit.check_current(log_path, inspection)
            self.assertFalse(unreviewed["ok"])
            self.assertTrue(any("lacks attributed reviewed inspection" in error for error in unreviewed["errors"]))
            source.write_bytes(b"changed")
            self.assertFalse(render_audit.check_current(log_path, inspection)["ok"])

    def test_unavailable_renderer_writes_honest_failure_log(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "source.pptx"
            from pptx import Presentation
            prs = Presentation()
            prs.slides.add_slide(prs.slide_layouts[1])
            prs.save(source)
            args = SimpleNamespace(pptx=str(source), output_dir=str(root), work_dir=str(root / "work"),
                                   log=str(root / "render-log.json"), inspection_template=str(root / "inspection.json"),
                                   soffice=str(root / "no-soffice"), pdftoppm=str(root / "no-pdftoppm"), timeout=1, dpi=72)
            with self.assertRaises(render_audit.RenderError):
                render_audit.render_deck(args)
            log = json.loads((root / "render-log.json").read_text(encoding="utf-8"))
            self.assertEqual(log["status"], "failed")
            self.assertIn("No local LibreOffice", log["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
