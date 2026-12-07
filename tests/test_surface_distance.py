import math
import unittest
from unittest.mock import patch

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeSphere
from OCP.gp import gp_Pnt

from scripts.surface_distance import compare_boundaries
from scripts.verify_pair import compare, properties
from test_verify_pair import FIXTURES, verify


class SurfaceDistanceTest(unittest.TestCase):
    def assert_distances(self, exported, reference, expected_out, expected_back):
        bounds = properties(reference)["bounds_mm"]
        report = compare_boundaries(exported, reference, bounds)
        self.assertEqual(report["method"], "sampled_symmetric_hausdorff")
        self.assertAlmostEqual(report["export_to_reference_mm"], expected_out, delta=1e-7)
        self.assertAlmostEqual(report["reference_to_export_mm"], expected_back, delta=1e-7)
        self.assertAlmostEqual(report["max_mm"], max(expected_out, expected_back), delta=1e-7)
        self.assertAlmostEqual(report["max_percent_of_reference_diagonal"],
                               100 * max(expected_out, expected_back) / math.dist(bounds[:3], bounds[3:]),
                               delta=1e-7)
        self.assertGreater(report["export_samples"], 0)
        self.assertGreater(report["reference_samples"], 0)

    def test_translated_prisms_and_spheres(self):
        self.assert_distances(BRepPrimAPI_MakeBox(10, 10, 10).Shape(),
                              BRepPrimAPI_MakeBox(gp_Pnt(2, 0, 0), 10, 10, 10).Shape(), 2, 2)
        self.assert_distances(BRepPrimAPI_MakeSphere(10).Shape(),
                              BRepPrimAPI_MakeSphere(gp_Pnt(2, 0, 0), 10).Shape(), 2, 2)

    def test_resized_prism_has_different_directional_maxima(self):
        self.assert_distances(BRepPrimAPI_MakeBox(10, 10, 10).Shape(),
                              BRepPrimAPI_MakeBox(11, 11, 11).Shape(), 1, math.sqrt(3))

    def test_interior_shell_contributes_to_the_distance(self):
        full = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
        insert = BRepPrimAPI_MakeBox(gp_Pnt(3, 3, 3), 4, 4, 4).Shape()
        hollow = BRepAlgoAPI_Cut(full, insert).Shape()
        self.assert_distances(full, hollow, 0, 3)

    def test_optional_cli_report(self):
        cube = FIXTURES / "sw2022-cube/model.SLDPRT"
        status, default = verify(cube, cube.with_suffix(".step"))
        self.assertEqual(status, 0, default)
        status, measured = verify(cube, cube.with_suffix(".step"), "--check-surface-distance")
        self.assertEqual(status, 0, measured)
        report = measured.pop("surface_distance")
        self.assertLess(report["max_mm"], 1e-9)
        self.assertEqual(report["limit_percent_of_reference_diagonal"], 0.1)
        self.assertEqual(measured, default)

    def test_surface_distance_alone_enforces_the_inclusive_limit(self):
        cube = FIXTURES / "sw2022-cube/model.SLDPRT"
        limit = math.sqrt(3) * 20 * 0.001
        for result, expected in ((limit, True), (math.nextafter(limit, math.inf), False)):
            with self.subTest(result=result):
                with patch("scripts.verify_pair.compare_boundaries",
                           return_value={"max_mm": result, "limit_mm": limit}):
                    report = compare(cube, cube.with_suffix(".step"), check_surface_distance=True)
                self.assertEqual(report["passed"], expected)
                self.assertEqual(report["export"]["counts"], report["reference"]["counts"])
