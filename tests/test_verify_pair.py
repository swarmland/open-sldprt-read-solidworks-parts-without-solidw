import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
BORE = FIXTURES / "sw2022-through-hole/model.SLDPRT"


def verify(native, reference, *options):
    run = subprocess.run([sys.executable, ROOT / "scripts/verify_pair.py", *options, native, reference],
                         capture_output=True, text=True)
    return run.returncode, json.loads(run.stdout)


class PairVerificationTest(unittest.TestCase):
    def test_all_pairs(self):
        for folder in sorted(FIXTURES.iterdir()):
            with self.subTest(fixture=folder.name):
                code, report = verify(folder / "model.SLDPRT", folder / "model.step")
                self.assertEqual(code, 0, report)
                self.assertTrue(report["passed"])
                for side in ("export", "reference"):
                    self.assertNotIn("face_types", report[side])

    def test_moved_bore(self):
        code, report = verify(BORE, ROOT / "tests/controls/moved-hole.step")
        self.assertEqual(code, 1, report)
        self.assertFalse(report["passed"])
        self.assertEqual(report["bounds_delta_mm"], [0] * 6)
        self.assertAlmostEqual(report["volume_delta_mm3"], 0, delta=1e-6)
        self.assertEqual(report["export"]["counts"], report["reference"]["counts"])
        for direction in ("extra_mm3", "missing_mm3"):
            self.assertAlmostEqual(report[direction], 97.265362708, delta=1e-6)

    def test_failed_direction_preserves_measurements(self):
        from unittest.mock import patch
        from scripts.verify_pair import compare

        for failed, good in (("extra_mm3", "missing_mm3"), ("missing_mm3", "extra_mm3")):
            with self.subTest(failed=failed):
                error = ValueError("invalid cut")
                outcomes = [error, 1.25] if failed == "extra_mm3" else [1.25, error]
                with patch("scripts.verify_pair.difference_volume", side_effect=outcomes):
                    report = compare(BORE, BORE.with_suffix(".step"))
                self.assertFalse(report["passed"])
                self.assertIn(failed, report["error"])
                self.assertIsNone(report[failed])
                self.assertEqual(report[good], 1.25)
                self.assertEqual(report["export"]["counts"], report["reference"]["counts"])
                self.assertAlmostEqual(report["volume_delta_mm3"], 0, delta=1e-6)
                self.assertEqual(len(report["bounds_delta_mm"]), 6)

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

    def test_edge_counts_explain_topology_mismatch(self):
        code, report = verify(BORE, FIXTURES / "sw2022-cube/model.step")
        self.assertEqual(code, 1, report)
        self.assertEqual(report["reference"]["edge_types"], {"Line": 12})
        self.assertIn("Circle", report["export"]["edge_types"])
        for side in ("export", "reference"):
            self.assertEqual(sum(report[side]["edge_types"].values()), report[side]["counts"]["edges"])

    def test_spherical_pole_edges(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
        from scripts.verify_pair import edge_types

        sphere = BRepPrimAPI_MakeSphere(5).Shape()
        self.assertEqual(edge_types(sphere), {"degenerate": 2, "Circle": 1})

    def test_legacy_part_matches_modern_bore_reference(self):
        code, report = verify(FIXTURES / "sw2011-through-hole/model.SLDPRT",
                              FIXTURES / "sw2022-through-hole/model.step")
        self.assertEqual(code, 0, report)
        self.assertTrue(report["passed"])

    def test_unsplit_reference_fails_only_topology(self):
        code, report = verify(FIXTURES / "sw2022-split-face/model.SLDPRT",
                              ROOT / "tests/controls/unsplit-cube.step")
        self.assertEqual(code, 1, report)
        self.assertFalse(report["passed"])
        for key in ("extra_mm3", "missing_mm3", "volume_delta_mm3"):
            self.assertAlmostEqual(report[key], 0, delta=1e-6)
        for delta in report["bounds_delta_mm"]:
            self.assertAlmostEqual(delta, 0, delta=1e-6)
        self.assertEqual(report["export"]["counts"], {"solids": 1, "faces": 7, "edges": 15})
        self.assertEqual(report["reference"]["counts"], {"solids": 1, "faces": 6, "edges": 12})

        self.assertEqual(report["export"]["face_types"], {"Plane": 7})
        self.assertEqual(report["reference"]["face_types"], {"Plane": 6})

    def test_ring_surface_counts(self):
        fixture = ROOT / "tests/native-fixtures/nist-sw2018-ftc11"
        # Deliberately different solids keep this a mismatch as the exporter improves.
        code, report = verify(FIXTURES / "sw2022-cone/model.SLDPRT", fixture / "nominal.step")
        self.assertEqual(code, 1, report)
        self.assertEqual(report["export"]["face_types"], {"Cone": 2, "Plane": 1})
        self.assertEqual(report["reference"]["face_types"], {"Torus": 2, "Cylinder": 2, "Plane": 2})
        for side in ("export", "reference"):
            self.assertEqual(sum(report[side]["face_types"].values()), report[side]["counts"]["faces"])
