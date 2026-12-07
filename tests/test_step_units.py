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

    def test_source_units_and_physical_scale(self):
        native = FIXTURES / "sw2022-cube/model.SLDPRT"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cube.step"
            self.write_inches(load_step(native.with_suffix(".step")), path)
            code, result = verify(native, path)
            self.assertEqual(code, 0, result)
            self.assertAlmostEqual(result["reference"]["volume_mm3"], 8000, delta=1e-6)

            # A one-inch cube is 25.4 mm on each side, larger than the 20 mm part.
            self.write_inches(BRepPrimAPI_MakeBox(25.4, 25.4, 25.4).Solid(), path)
            code, result = verify(native, path)
            self.assertEqual(code, 1, result)
            self.assertEqual(result["export"]["counts"], result["reference"]["counts"])
            for delta in result["bounds_delta_mm"][3:]:
                self.assertAlmostEqual(delta, -5.4, delta=1e-6)
            self.assertAlmostEqual(result["volume_delta_mm3"], 8000 - 25.4**3, delta=1e-6)
