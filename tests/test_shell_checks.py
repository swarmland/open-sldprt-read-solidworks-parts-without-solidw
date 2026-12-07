import unittest
from pathlib import Path

from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.BRepTools import BRepTools_ReShape
from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_VERTEX
from OCP.TopoDS import TopoDS, TopoDS_Shell, TopoDS_Solid
from OCP.gp import gp_Pnt

from scripts.shell_checks import compare_shells, inspect_shell, occurrences
from scripts.verify_pair import load_step


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class ShellChecksTest(unittest.TestCase):
    def test_imported_sphere_counts_seams_and_poles_separately(self):
        sphere = load_step(FIXTURES / "sw2022-sphere/model.step")
        report = compare_shells(sphere, sphere)
        self.assertTrue(report["passed"])
        shell, = report["export"]["shells"]
        self.assertTrue(shell["closed"])
        self.assertTrue(shell["oriented"])
        self.assertTrue(shell["connected"])
        self.assertEqual(shell["invalid_ordinary_edges"], 0)
        self.assertEqual(shell["invalid_vertex_links"], 0)
        self.assertEqual(shell["ordinary_edges"], 5)
        self.assertEqual(shell["degenerate_edges"], 2)
        self.assertEqual(shell["seam_edges"], 2)

    def test_two_closed_shells_and_one_closed_shell_are_distinct(self):
        box = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
        cavity = BRepPrimAPI_MakeBox(gp_Pnt(3, 3, 3), 4, 4, 4).Shape()
        hollow = BRepAlgoAPI_Cut(box, cavity).Shape()
        report = compare_shells(hollow, hollow)
        self.assertTrue(report["passed"])
        self.assertEqual(len(report["export"]["shells"]), 2)
        self.assertFalse(compare_shells(hollow, box)["passed"])

    def test_pinched_vertex_and_shared_shell_vertex_fail(self):
        lower = BRepPrimAPI_MakeBox(1, 1, 1).Shape()
        upper = BRepPrimAPI_MakeBox(gp_Pnt(1, 1, 1), 1, 1, 1).Shape()

        def corner(shape):
            return next(vertex for vertex in occurrences(shape, TopAbs_VERTEX)
                        if BRep_Tool.Pnt_s(TopoDS.Vertex_s(vertex)).Coord() == (1, 1, 1))

        reshape = BRepTools_ReShape()
        reshape.Replace(corner(upper), corner(lower))
        upper = reshape.Apply(upper)
        builder = BRep_Builder()
        combined_shell = TopoDS_Shell()
        builder.MakeShell(combined_shell)
        combined_solid = TopoDS_Solid()
        builder.MakeSolid(combined_solid)
        for box in (lower, upper):
            shell, = occurrences(box, TopAbs_SHELL)
            builder.Add(combined_solid, shell)
            for face in occurrences(shell, TopAbs_FACE):
                builder.Add(combined_shell, face)

        shell_report = inspect_shell(combined_shell)
        self.assertEqual(shell_report["invalid_ordinary_edges"], 0)
        self.assertEqual(shell_report["invalid_vertex_links"], 1)
        solid_report = compare_shells(combined_solid, combined_solid)
        self.assertFalse(solid_report["passed"])
        self.assertEqual(solid_report["export"]["vertices_shared_between_shells"], 1)

    def test_open_and_misoriented_shells_fail(self):
        box = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
        original, = occurrences(box, TopAbs_SHELL)
        faces = list(occurrences(original, TopAbs_FACE))
        builder = BRep_Builder()
        for name, face_uses in (("open", faces[1:]), ("misoriented", [faces[0].Reversed(), *faces[1:]])):
            with self.subTest(name=name):
                shell = TopoDS_Shell()
                builder.MakeShell(shell)
                for face in face_uses:
                    builder.Add(shell, TopoDS.Face_s(face))
                report = inspect_shell(shell)
                self.assertGreater(report["invalid_ordinary_edges"], 0)
                self.assertFalse(report["closed"] and report["oriented"])
