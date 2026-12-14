"""Synthetic regression tests; no official biological case or prepared answer."""
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_pathway
import validate_pathway


def fixture():
    evidence = ["S1:fig1A"]
    nodes = []
    for index, label in enumerate(("A", "B", "C")):
        nodes.append({"id": label.lower(), "label": label, "entity_type": "protein", "compartment": "cyto",
                      "x": 50 + index * 220, "y": 100, "width": 120, "height": 60, "evidence": evidence})
    return {
        "width": 800, "height": 420, "title": "Synthetic pathway",
        "compartments": [{"id": "cyto", "label": "Cytoplasm", "kind": "cytoplasm", "x": 20, "y": 50,
                          "width": 740, "height": 240, "evidence": evidence}],
        "nodes": nodes,
        "edges": [
            {"id": "activate", "source": "a", "target": "b", "relation": "activation", "evidence": evidence},
            {"id": "inhibit", "source": "b", "target": "c", "relation": "inhibition", "evidence": evidence},
        ],
    }


@contextmanager
def temporary_json_and_svg(spec, svg):
    paths = []
    try:
        for suffix, text in ((".json", json.dumps(spec)), (".svg", svg)):
            descriptor, raw_path = tempfile.mkstemp(prefix=".pathway-test-", suffix=suffix, dir=Path.cwd())
            os.close(descriptor)
            path = Path(raw_path)
            path.write_text(text, encoding="utf-8")
            paths.append(path)
        yield paths
    finally:
        for path in paths:
            path.unlink(missing_ok=True)


class PathwayTests(unittest.TestCase):
    def test_build_and_validate_arrow_and_inhibition_bar(self):
        spec = build_pathway.parse(fixture())
        svg, warnings = build_pathway.build(spec)
        root = ET.fromstring(svg)
        endpoints = [element.get("data-endpoint") for element in root.iter() if element.get("data-endpoint")]
        self.assertEqual(endpoints.count("arrow"), 2)  # edge and legend
        self.assertEqual(endpoints.count("bar"), 2)
        self.assertEqual(warnings, [])
        report = validate_pathway.Report()
        with temporary_json_and_svg(fixture(), svg) as (spec_path, svg_path):
            validate_pathway.check_pathway(spec_path, svg_path, report)
        self.assertTrue(report.ok, report.checks)

    def test_directed_relation_cannot_be_undirected(self):
        raw = fixture()
        raw["edges"][0]["direction"] = "undirected"
        with self.assertRaisesRegex(build_pathway.PathwayError, "source_to_target"):
            build_pathway.parse(raw)

    def test_binding_is_not_directed(self):
        raw = fixture()
        raw["edges"][0].update({"relation": "binding", "direction": "undirected"})
        spec = build_pathway.parse(raw)
        svg, _ = build_pathway.build(spec)
        root = ET.fromstring(svg)
        edge = next(element for element in root.iter() if element.get("id") == "edge-activate")
        self.assertFalse(any(child.get("data-endpoint") for child in edge))


if __name__ == "__main__":
    unittest.main()
