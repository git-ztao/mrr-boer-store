"""Synthetic interface tests only; no official case content or prepared answers."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_schematic


def fixture():
    return {
        "width": 640,
        "height": 360,
        "title": "Synthetic schematic",
        "metadata": {"synthetic": True},
        "nodes": [
            {"id": "a", "label": "A", "x": 60, "y": 80, "width": 140, "height": 70, "evidence": ["S1:p1"]},
            {"id": "b", "label": "B", "x": 390, "y": 80, "width": 140, "height": 70, "evidence": ["S1:p1"]},
        ],
        "edges": [{"id": "ab", "source": "a", "target": "b", "kind": "directed", "evidence": ["S1:p1"]}],
    }


class SchematicTests(unittest.TestCase):
    def test_editable_svg_and_explicit_arrow(self):
        spec = build_schematic.parse_spec(fixture())
        warnings = []
        svg = build_schematic.build(spec, warnings)
        root = ET.fromstring(svg)
        self.assertEqual(warnings, [])
        self.assertTrue(any(element.get("data-endpoint") == "arrow" for element in root.iter()))
        self.assertIn('id="node-a"', svg)
        self.assertIn("data-evidence", svg)

    def test_missing_evidence_is_rejected(self):
        raw = fixture()
        raw["edges"][0]["evidence"] = []
        with self.assertRaisesRegex(build_schematic.SpecError, "evidence"):
            build_schematic.parse_spec(raw)

    def test_missing_node_is_rejected(self):
        raw = fixture()
        raw["edges"][0]["target"] = "absent"
        with self.assertRaisesRegex(build_schematic.SpecError, "missing source/target"):
            build_schematic.parse_spec(raw)


if __name__ == "__main__":
    unittest.main()
