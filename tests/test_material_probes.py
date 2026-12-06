import unittest

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt
from OCP.TopoDS import TopoDS
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID

from scripts.verify_pair import material_probes
from test_verify_pair import BORE, FIXTURES, verify


class MaterialProbeTest(unittest.TestCase):
    def test_repeated_cli_probes_on_a_cube(self):
        cube = FIXTURES / "sw2022-cube"
        code, report = verify(cube / "model.SLDPRT", cube / "model.step",
                              "--probe-mm", "10", "10", "10", "--probe-mm", "0", "10", "10",
                              "--probe-mm", "-1", "10", "10")
        self.assertEqual(code, 0, report)
        rows = report["material_probes"]
        self.assertEqual([row["point_mm"][0] for row in rows], [10, 0, -1])
        self.assertEqual([(row["export"], row["reference"]) for row in rows],
                         [("in", "in"), ("on", "on"), ("out", "out")])
        for distance in rows[0]["shell_clearance_mm"].values():
            self.assertAlmostEqual(distance, 10, delta=1e-6)
        self.assertNotIn("shell_clearance_mm", rows[1])

    def test_bore_void_and_solid_cube_disagree(self):
        code, report = verify(BORE, FIXTURES / "sw2022-cube/model.step", "--probe-mm", "5", "5", "5")
        self.assertEqual(code, 1, report)
        self.assertEqual(report["material_probes"], [{"point_mm": [5, 5, 5], "export": "out", "reference": "in"}])

    def test_inner_shell_controls_clearance(self):
        box = BRepPrimAPI_MakeBox(20, 20, 20).Shape()
        cavity = BRepPrimAPI_MakeBox(gp_Pnt(8, 8, 8), 4, 4, 4).Shape()
        result = BRepAlgoAPI_Cut(box, cavity).Shape()
        solid = TopoDS.Solid_s(TopExp_Explorer(result, TopAbs_SOLID).Current())
        row, = material_probes((solid, solid), [(7, 10, 10)])
        for distance in row["shell_clearance_mm"].values():
            self.assertAlmostEqual(distance, 1, delta=1e-6)

    def test_nonfinite_coordinate_is_an_input_error(self):
        code, report = verify(BORE, BORE.with_suffix(".step"), "--probe-mm", "0", "nan", "0")
        self.assertEqual(code, 2, report)
        self.assertIn("finite", report["error"])
