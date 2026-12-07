import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS_Compound

from scripts.verify_pair import ROOT, load_step, load_wireframe_reference, properties
from test_verify_pair import BORE, verify


def compound(*children):
    builder = BRep_Builder()
    shape = TopoDS_Compound()
    builder.MakeCompound(shape)
    for child in children:
        builder.Add(shape, child)
    return shape


class SingleSolidInputTest(unittest.TestCase):
    def write_step(self, shape, path):
        writer = STEPControl_Writer()
        self.assertEqual(writer.Transfer(shape, STEPControl_AsIs), IFSelect_RetDone)
        self.assertEqual(writer.Write(str(path)), IFSelect_RetDone)

    def test_placed_nested_wrappers(self):
        box = BRepPrimAPI_MakeBox(2, 3, 4).Solid()
        placement = gp_Trsf()
        placement.SetTranslation(gp_Vec(7, 8, 9))
        wrapped = compound(compound(box)).Moved(TopLoc_Location(placement))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "placed.step"
            self.write_step(wrapped, path)
            bounds = properties(load_step(path))["bounds_mm"]
        for actual, expected in zip(bounds, (7, 8, 9, 9, 11, 13), strict=True):
            self.assertAlmostEqual(actual, expected, delta=1e-6)

    def test_extra_geometry_is_an_input_error(self):
        box = BRepPrimAPI_MakeBox(10, 10, 10).Solid()
        edge = BRepBuilderAPI_MakeEdge(gp_Pnt(2, 2, 2), gp_Pnt(3, 3, 3)).Edge()
        second_box = BRepPrimAPI_MakeBox(gp_Pnt(20, 20, 20), 2, 3, 4).Solid()
        with TemporaryDirectory() as directory:
            for name, extra, inventory in (
                ("loose-edge", edge, "edge=1, solid=1"),
                ("two-solids", second_box, "solid=2"),
                ("nested", compound(second_box, edge), "edge=1, solid=2"),
            ):
                with self.subTest(name=name):
                    path = Path(directory) / (name + ".step")
                    self.write_step(compound(box, extra), path)
                    code, report = verify(BORE, path)
                    self.assertEqual(code, 2, report)
                    self.assertFalse(report["passed"])
                    self.assertTrue(report["error"].endswith(f"({inventory})"), report)

    def test_wireframe_mode_is_limited_to_the_reference(self):
        edge = BRepBuilderAPI_MakeEdge(gp_Pnt(1, 2, 3), gp_Pnt(2, 3, 4)).Edge()
        box = BRepPrimAPI_MakeBox(20, 20, 20).Solid()
        other = BRepPrimAPI_MakeBox(gp_Pnt(25, 0, 0), 2, 3, 4)
        cube = ROOT / "tests/fixtures/sw2022-cube/model.SLDPRT"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reference.step"
            self.write_step(compound(box, edge), path)
            self.assertEqual(verify(cube, path)[0], 2)
            code, report = verify(cube, path, "--allow-reference-wireframe")
            self.assertEqual(code, 0, report)
            self.assertEqual(report["comparison_scope"], "export against the sole reference solid")
            self.assertEqual(report["omitted_reference_components"], {"edge": 1})
            code, report = verify(BORE, path, "--allow-reference-wireframe")
            self.assertEqual(code, 1, report)
            for extra in (other.TopFace(), other.Shell(), BRepPrimAPI_MakeBox(1, 2, 3).Solid()):
                self.write_step(compound(box, extra), path)
                code, report = verify(cube, path, "--allow-reference-wireframe")
                self.assertEqual(code, 2, report)

    def test_wireframe_mode_preserves_placement(self):
        placement = gp_Trsf()
        placement.SetTranslation(gp_Vec(8, 7, 6))
        edge = BRepBuilderAPI_MakeEdge(gp_Pnt(0, 0, 0), gp_Pnt(1, 2, 3)).Edge()
        shape = compound(compound(BRepPrimAPI_MakeBox(3, 2, 1).Solid()), edge)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "placed.step"
            self.write_step(shape.Moved(TopLoc_Location(placement)), path)
            solid, omitted = load_wireframe_reference(path)
            self.assertEqual(omitted, {"edge": 1})
            for value, expected in zip(properties(solid)["bounds_mm"], (8, 7, 6, 11, 9, 7), strict=True):
                self.assertAlmostEqual(value, expected, delta=1e-6)

    def test_nist_reference_diagnostic(self):
        folder = ROOT / "tests/native-fixtures/nist-sw2018-ctc01"
        code, report = verify(folder / "model.SLDPRT", folder / "nominal.step", "--allow-reference-wireframe")
        if code == 2:
            # Some OCCT builds return almost the whole nominal solid for one cut.
            self.assertIn("Cut retained subtracted material at", report["error"])
            self.assertIn("shell clearances", report["error"])
            self.assertIn(None, (report["extra_mm3"], report["missing_mm3"]))
        else:
            self.assertIn(code, (0, 1), report)
        self.assertEqual(report["passed"], code == 0)
        self.assertEqual(report["omitted_reference_components"], {"edge": 78, "vertex": 22})
        self.assertEqual(report["reference"]["counts"]["faces"], 139)
