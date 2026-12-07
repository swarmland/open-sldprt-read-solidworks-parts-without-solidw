import hashlib
import unittest

from scripts.verify_pair import ROOT, LENGTH_TOL_MM, VOLUME_TOL_MM3
from test_verify_pair import verify


class PlateTest(unittest.TestCase):
    fixture = ROOT / "tests/native-fixtures/nist-sw2018-ftc09"

    def test_published_inputs(self):
        for name, checksum in (
            ("model.SLDPRT", "17a4ad8ba0a4ac5955b2b5b8e19e90f89be2547680af738de12821ebe1e21f7a"),
            ("nominal.step", "e29c09bd2d454601ff1a0d77c4c4ffaf2ed78eee71031ce49f7b7bb5a6d1d4e8"),
        ):
            self.assertEqual(hashlib.sha256((self.fixture / name).read_bytes()).hexdigest(), checksum)

    def test_material_and_position_against_nominal_solid(self):
        code, report = verify(self.fixture / "model.SLDPRT", self.fixture / "nominal.step",
                              "--allow-reference-wireframe")
        self.assertIn(code, (0, 1), report)
        self.assertEqual(report["omitted_reference_components"], {"wire": 3})
        bounds = (-95.25, 0, -139.7, 95.25, 3.03784, 139.7)
        for coordinate, expected in zip(report["reference"]["bounds_mm"], bounds, strict=True):
            self.assertAlmostEqual(coordinate, expected, delta=LENGTH_TOL_MM)
        for delta in report["bounds_delta_mm"]:
            self.assertAlmostEqual(delta, 0, delta=LENGTH_TOL_MM)
        for field in ("volume_delta_mm3", "extra_mm3", "missing_mm3"):
            self.assertAlmostEqual(report[field], 0, delta=VOLUME_TOL_MM3)
        counts_match = report["export"]["counts"] == report["reference"]["counts"]
        self.assertEqual(report["passed"], counts_match)
        self.assertEqual(code, 0 if counts_match else 1)

    def test_preserved_cylindrical_patches_match_nominal_solid(self):
        code, report = verify(self.fixture / "model.SLDPRT", self.fixture / "nominal.step",
                              "--allow-reference-wireframe", "--preserve-trimmed-cylinders")
        self.assertEqual(code, 0, report)
        self.assertTrue(report["passed"])
        self.assertEqual(report["export_options"], {"preserve_trimmed_cylinders": True})
        self.assertEqual(report["omitted_reference_components"], {"wire": 3})
        self.assertEqual(report["export"]["counts"], {"solids": 1, "faces": 158, "edges": 454})

    def test_full_bore_still_matches_with_alternate_seams(self):
        fixture = ROOT / "tests/fixtures/sw2022-through-hole"
        code, report = verify(fixture / "model.SLDPRT", fixture / "model.step",
                              "--preserve-trimmed-cylinders")
        self.assertEqual(code, 0, report)
