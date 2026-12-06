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

from scripts.verify_pair import load_step, properties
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
