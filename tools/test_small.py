"""Check the controller Home against the packaged concert grand schema."""
import json
from pathlib import Path
import unittest


METADATA = Path(__file__).resolve().parents[1] / "plugin" / "package" / "metadata"


class ConcertGrandHomeTests(unittest.TestCase):
    def setUp(self):
        self.ui = json.loads((METADATA / "small.json").read_text(encoding="utf-8"))
        self.sections = self.ui["home"]["sections"]

    def test_every_curated_control_has_one_writable_home_binding(self):
        schema = json.loads((METADATA / "parameters.json").read_text(encoding="utf-8"))
        writable = {p["id"] for p in schema["parameters"] if not p.get("flags", {}).get("read_only", False)}
        curated = {c["parameter"] for page in self.ui["pages"] for c in page["controls"]}
        bindings = [c["parameter"] for panel in self.sections for c in panel["controls"]]
        self.assertCountEqual(bindings, curated)
        self.assertFalse(curated - writable)

    def test_only_reference_pitch_needs_a_newer_engine(self):
        optional = [(s["diagram"], c["parameter"]) for s in self.sections
                    for c in s["controls"] if c.get("optional")]
        self.assertEqual(optional, [("piano_strings", "reference_pitch")])

    def test_lid_actions_target_the_opening_illustration(self):
        first = self.sections[0]
        self.assertEqual(first["diagram"], "grand_piano")
        lid = first["controls"][0]["parameter"]
        angles = {a["value"] for a in self.ui["actions"] if a["parameter"] == lid}
        self.assertEqual(len(angles), 4)
