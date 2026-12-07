from unittest import TestCase
from unittest.mock import Mock, patch

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt

from scripts.verify_pair import difference_volume


class CutInteriorTest(TestCase):
    def test_partial_overlap(self):
        source = BRepPrimAPI_MakeBox(10, 10, 10).Solid()
        other = BRepPrimAPI_MakeBox(gp_Pnt(5, 0, 0), 10, 10, 10).Solid()
        self.assertAlmostEqual(difference_volume(source, other), 500, delta=1e-6)

    def test_centroid_in_removed_cavity(self):
        source = BRepPrimAPI_MakeBox(10, 10, 10).Solid()
        cavity = BRepPrimAPI_MakeBox(gp_Pnt(3, 3, 3), 4, 4, 4).Solid()
        self.assertAlmostEqual(difference_volume(source, cavity), 936, delta=1e-6)

    def test_invalid_cut_returning_whole_source(self):
        source = BRepPrimAPI_MakeBox(10, 10, 10).Solid()
        other = BRepPrimAPI_MakeBox(gp_Pnt(2, 2, 2), 6, 6, 6).Solid()
        operation = Mock()
        operation.IsDone.return_value = True
        operation.Shape.return_value = source
        with patch("scripts.verify_pair.BRepAlgoAPI_Cut", return_value=operation):
            with self.assertRaisesRegex(ValueError, r"retained subtracted material.*clearances 5 and 3 mm.*1000 mm3"):
                difference_volume(source, other)

    def test_centroid_on_tool_boundary_is_inconclusive(self):
        source = BRepPrimAPI_MakeBox(10, 10, 10).Solid()
        tool = BRepPrimAPI_MakeBox(gp_Pnt(5, 0, 0), 5, 10, 10).Solid()
        operation = Mock()
        operation.IsDone.return_value = True
        operation.Shape.return_value = source
        with patch("scripts.verify_pair.BRepAlgoAPI_Cut", return_value=operation):
            self.assertAlmostEqual(difference_volume(source, tool), 1000, delta=1e-6)
