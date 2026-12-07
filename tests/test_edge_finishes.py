import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

import test_cube_reference as reference
from test_verify_pair import verify


def surfaces(shape):
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        yield BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
        faces.Next()


class FilletTest(reference.CubeReferenceTest):
    fixture = reference.FIXTURES / "sw2022-fillet"
    expected = ((0, 0, 0, 10, 10, 10), 1000 - 10 * (1 - math.pi / 4), [1, 7, 15])
    digests = {
        "model.SLDPRT": "66d392854ce50a7e0595376a5bdc1d9bc26fac88a8e53cfb6b94769f9752a792",
        "model.step": "8b2d2c1e4e88ee371ba9d776091a3eb44de090a493965793ad2b82015d4f069a",
    }

    def test_round_face(self):
        for shape in (self.read_solid(self.fixture / "model.step"), self.export_solid()):
            faces = list(surfaces(shape))
            self.assertCountEqual([face.GetType() for face in faces],
                                  [GeomAbs_Plane] * 6 + [GeomAbs_Cylinder])
            cylinder = next(face.Cylinder() for face in faces if face.GetType() == GeomAbs_Cylinder)
            self.assertAlmostEqual(cylinder.Radius(), 1, delta=1e-6)
            self.assertAlmostEqual(abs(cylinder.Axis().Direction().Z()), 1, delta=1e-9)

    def test_swapped_reference(self):
        code, report = verify(self.fixture / "model.SLDPRT", ChamferTest.fixture / "model.step")
        self.assertEqual(code, 1, report)
        self.assertEqual(report["export"]["counts"], report["reference"]["counts"])
        self.assertAlmostEqual(report["volume_delta_mm3"], self.expected[1] - 995, delta=1e-6)


class ChamferTest(reference.CubeReferenceTest):
    fixture = reference.FIXTURES / "sw2022-chamfer"
    expected = ((0, 0, 0, 10, 10, 10), 995, [1, 7, 15])
    digests = {
        "model.SLDPRT": "aa82e4cc7bfb4cd427dcfa8e581be19ae887eace99a19b4a37d34bbf8419b0d0",
        "model.step": "b5366190e413a0d2dfc7f6994757ca3da05f0644e3aa9c41792043b4958c442b",
    }

    def test_diagonal_plane(self):
        for shape in (self.read_solid(self.fixture / "model.step"), self.export_solid()):
            bevels = []
            for face in surfaces(shape):
                self.assertEqual(face.GetType(), GeomAbs_Plane)
                normal = face.Plane().Axis().Direction()
                if abs(normal.X()) > 1e-9 and abs(normal.Y()) > 1e-9:
                    bevels.append(normal)
            self.assertEqual(len(bevels), 1)
            self.assertAlmostEqual(abs(bevels[0].X()), math.sqrt(0.5), delta=1e-9)
            self.assertAlmostEqual(bevels[0].X(), bevels[0].Y(), delta=1e-9)
            self.assertAlmostEqual(bevels[0].Z(), 0, delta=1e-9)
