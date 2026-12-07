import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
BORE = FIXTURES / "sw2022-through-hole/model.SLDPRT"


def verify(native, reference):
    run = subprocess.run([sys.executable, ROOT / "scripts/verify_pair.py", native, reference],
                         capture_output=True, text=True)
    return run.returncode, json.loads(run.stdout)


class PairVerificationTest(unittest.TestCase):
    def test_all_pairs(self):
        for folder in sorted(FIXTURES.iterdir()):
            with self.subTest(fixture=folder.name):
                code, report = verify(folder / "model.SLDPRT", folder / "model.step")
                self.assertEqual(code, 0, report)
                self.assertTrue(report["passed"])

    def test_moved_bore(self):
        code, report = verify(BORE, ROOT / "tests/controls/moved-hole.step")
        self.assertEqual(code, 1, report)
        self.assertFalse(report["passed"])
        self.assertEqual(report["bounds_delta_mm"], [0] * 6)
        self.assertAlmostEqual(report["volume_delta_mm3"], 0, delta=1e-6)
        self.assertEqual(report["export"]["counts"], report["reference"]["counts"])
        for direction in ("extra_mm3", "missing_mm3"):
            self.assertAlmostEqual(report[direction], 97.265362708, delta=1e-6)

    def test_truncated_native(self):
        with tempfile.TemporaryDirectory() as directory:
            part = Path(directory) / "truncated.SLDPRT"
            part.write_bytes(BORE.read_bytes()[:32])
            code, report = verify(part, BORE.with_suffix(".step"))
            self.assertEqual(code, 2, report)
            self.assertFalse(report["passed"])

    def test_malformed_reference(self):
        code, report = verify(BORE, ROOT / "README.md")
        self.assertEqual(code, 2, report)
        self.assertFalse(report["passed"])

    def test_failed_boolean_is_rejected(self):
        from unittest.mock import patch

        from scripts.verify_pair import difference_volume, load_step

        solid = load_step(BORE.with_suffix(".step"))
        with patch("scripts.verify_pair.BRepAlgoAPI_Cut") as cut:
            cut.return_value.IsDone.return_value = False
            with self.assertRaisesRegex(ValueError, "Boolean difference failed"):
                difference_volume(solid, solid)
            cut.return_value.Shape.assert_not_called()
