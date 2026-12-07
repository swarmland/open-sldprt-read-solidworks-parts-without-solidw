import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

from scripts.verify_pair import load_step
from test_verify_pair import FIXTURES, verify


class StepUnitsTest(unittest.TestCase):
    def write_inches(self, shape, path):
        writer = STEPControl_Writer()
        setting = "write.step.unit"
        original = Interface_Static.CVal_s(setting)
        self.assertTrue(Interface_Static.SetCVal_s(setting, "INCH"))
        try:
            self.assertEqual(writer.Transfer(shape, STEPControl_AsIs), IFSelect_RetDone)
            self.assertEqual(writer.Write(str(path)), IFSelect_RetDone)
        finally:
            Interface_Static.SetCVal_s(setting, original)
        content = path.read_text()
        self.assertIn("CONVERSION_BASED_UNIT('INCH'", content)
        self.assertIn("LENGTH_MEASURE_WITH_UNIT(25.4,", content)

    def test_canonical_units_are_opt_in(self):
        native = FIXTURES / "sw2022-cube/model.SLDPRT"
        code, default = verify(native, native.with_suffix(".step"))
        self.assertEqual(code, 0, default)
        code, result = verify(native, native.with_suffix(".step"), "--check-units")
        self.assertEqual(code, 0, result)
        units = result.pop("unit_comparison")
        self.assertTrue(units["passed"])
        self.assertEqual(units["export"], units["reference"])
        self.assertEqual(units["export"]["effective_factors"], [
            {"length": 1.0, "plane_angle": 1.0, "solid_angle": 1.0},
        ])
        self.assertEqual(result, default)

    def test_missing_plane_angle_unit_is_a_processing_error(self):
        native = FIXTURES / "sw2022-cube/model.SLDPRT"
        text = native.with_suffix(".step").read_text()
        self.assertIn("GLOBAL_UNIT_ASSIGNED_CONTEXT ( ( #11, #197, #96 ) )", text)
        text = text.replace("GLOBAL_UNIT_ASSIGNED_CONTEXT ( ( #11, #197, #96 ) )",
                            "GLOBAL_UNIT_ASSIGNED_CONTEXT ( ( #11, #96 ) )")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "missing-angle.step"
            path.write_text(text)
            code, result = verify(native, path, "--check-units")
        self.assertEqual(code, 2, result)
        self.assertIn("Incomplete or incompatible STEP shape units", result["error"])

    def test_source_units_and_physical_scale(self):
        native = FIXTURES / "sw2022-cube/model.SLDPRT"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cube.step"
            self.write_inches(load_step(native.with_suffix(".step")), path)
            code, result = verify(native, path)
            self.assertEqual(code, 0, result)
            self.assertAlmostEqual(result["reference"]["volume_mm3"], 8000, delta=1e-6)

            for name in ("INCH", "millimetre"):
                with self.subTest(declared=name):
                    path.write_text(path.read_text().replace("CONVERSION_BASED_UNIT('INCH'", f"CONVERSION_BASED_UNIT('{name}'"))
                    code, default = verify(native, path)
                    self.assertEqual(code, 0, default)
                    code, result = verify(native, path, "--check-units")
                    self.assertEqual(code, 1, result)
                    units = result.pop("unit_comparison")
                    self.assertFalse(units["passed"])
                    self.assertEqual(units["reference"]["declared"]["length"], [name])
                    self.assertEqual(units["reference"]["effective_factors"][0]["length"], 25.4)
                    self.assertAlmostEqual(result["reference"]["volume_mm3"], 8000, delta=1e-6)
                    self.assertEqual(result["bounds_delta_mm"], default["bounds_delta_mm"])

            # A one-inch cube is 25.4 mm on each side, larger than the 20 mm part.
            self.write_inches(BRepPrimAPI_MakeBox(25.4, 25.4, 25.4).Solid(), path)
            code, result = verify(native, path)
            self.assertEqual(code, 1, result)
            self.assertEqual(result["export"]["counts"], result["reference"]["counts"])
            for delta in result["bounds_delta_mm"][3:]:
                self.assertAlmostEqual(delta, -5.4, delta=1e-6)
            self.assertAlmostEqual(result["volume_delta_mm3"], 8000 - 25.4**3, delta=1e-6)
