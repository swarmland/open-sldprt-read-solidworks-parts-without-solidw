import unittest
from unittest.mock import patch

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt

from scripts.verify_multiple_solids import compare_multiple_steps


class MultipleSolidsTest(unittest.TestCase):
    def setUp(self):
        self.left = BRepPrimAPI_MakeBox(2, 3, 4).Shape()
        self.right = BRepPrimAPI_MakeBox(gp_Pnt(6, 0, 0), 2, 3, 4).Shape()
        self.reference = [self.left, self.right]

    def compare(self, exported):
        with patch("scripts.verify_multiple_solids.read_solids", side_effect=[exported, self.reference]):
            return compare_multiple_steps("export", "reference")

    def test_reverse_order_matches_in_model_coordinates(self):
        report = self.compare(self.reference[::-1])
        self.assertTrue(report["passed"])
        self.assertEqual(report["matched"], [{"export": 2, "reference": 1}, {"export": 1, "reference": 2}])
        self.assertEqual(len(report["comparisons"]), 2)
        for row in report["comparisons"]:
            difference = row["comparison"]
            self.assertEqual(difference["extra_mm3"], 0)
            self.assertEqual(difference["missing_mm3"], 0)

    def test_missing_solid_cannot_match(self):
        report = self.compare([self.left])
        self.assertFalse(report["passed"])
        self.assertEqual(report["unmatched_reference"], [2])

    def test_shifted_or_duplicated_solid_cannot_match(self):
        shifted = BRepPrimAPI_MakeBox(gp_Pnt(7, 0, 0), 2, 3, 4).Shape()
        for wrong in (shifted, self.left):
            with self.subTest(wrong=wrong):
                report = self.compare([self.left, wrong])
                self.assertFalse(report["passed"])
                self.assertEqual(len(report["unmatched_export"]), 1)
                self.assertEqual(report["unmatched_reference"], [2])
