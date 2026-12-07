import hashlib
import math
import subprocess
import tempfile
import unittest
from pathlib import Path

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_BSplineSurface, GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Torus
from OCP.TopoDS import TopoDS
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID, TopAbs_IN, TopAbs_OUT
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopTools import TopTools_IndexedMapOfShape

FIXTURES = Path(__file__).parent / "fixtures"


class CubeReferenceTest(unittest.TestCase):
    fixture = FIXTURES / "sw2022-cube"
    expected = ((0, 0, 0, 20, 20, 20), 8000, [1, 6, 12])
    digests = {
        "model.SLDPRT": "894f71955d59a990456467ec8abcaed5188025542e9660760b93f2236c0bae5e",
        "model.step": "711c2b8a1dfc547e09f9792562730d208e94d3f2f715daf06134e480464ee0d2",
    }

    def test_fixture_identity(self):
        for name, digest in self.digests.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((self.fixture / name).read_bytes()).hexdigest(), digest)

    def read_solid(self, path):
        reader = STEPControl_Reader()
        self.assertEqual(reader.ReadFile(str(path)), IFSelect_RetDone)
        reader.SetSystemLengthUnit(1.0)  # millimetres
        self.assertEqual(reader.TransferRoots(), 1)
        shape = reader.OneShape()
        self.assertTrue(BRepCheck_Analyzer(shape).IsValid())

        return shape

    def measure(self, shape):
        bounds = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape, bounds, False, False)
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, props)
        counts = []
        for kind in (TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE):
            entities = TopTools_IndexedMapOfShape()
            TopExp.MapShapes_s(shape, kind, entities)
            counts.append(entities.Extent())
        return bounds.Get(), props.Mass(), counts

    def assert_geometry(self, actual, expected):
        bounds, volume, counts = actual
        ref_bounds, ref_volume, ref_counts = expected
        for coordinate, reference in zip(bounds, ref_bounds, strict=True):
            self.assertAlmostEqual(coordinate, reference, delta=1e-6)
        self.assertAlmostEqual(volume, ref_volume, delta=1e-6)
        self.assertEqual(counts, ref_counts)

    def test_reference_geometry(self):
        reference = self.measure(self.read_solid(self.fixture / "model.step"))
        self.assert_geometry(reference, self.expected)

    def export_solid(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "converted.step"
            # Only native bytes travel into the converter process.
            result = subprocess.run(
                ["node", self.fixture.parents[2] / "bin/open-sldprt.js", "-"],
                input=(self.fixture / "model.SLDPRT").read_bytes(),
                cwd=directory, capture_output=True, check=True,
            )
            output.write_bytes(result.stdout)
            return self.read_solid(output)

    def test_native_export_matches_reference(self):
        self.assert_geometry(self.measure(self.export_solid()), self.measure(self.read_solid(self.fixture / "model.step")))


class TranslatedCubeTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-translated"
    expected = ((50, 50, 0, 60, 60, 10), 1000, [1, 6, 12])
    digests = {
        "model.SLDPRT": "ec86dbb80a83125d0b428bb739006c45a8e8537f32825d11e03037f3e403880e",
        "model.step": "b0d36055747ccc4bf4817969ade957d3b9fa32590b02621a2c4fa530541a7d5b",
    }

    def test_detects_recentered_geometry(self):
        source = self.read_solid(self.fixture / "model.step")
        translation = gp_Trsf()
        translation.SetTranslation(gp_Vec(-50, -50, 0))
        shifted = BRepBuilderAPI_Transform(source, translation, True).Shape()
        actual = self.measure(shifted)
        self.assert_geometry(actual, ((0, 0, 0, 10, 10, 10), 1000, [1, 6, 12]))
        with self.assertRaises(AssertionError):
            self.assert_geometry(actual, self.measure(source))


class ThroughHoleTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-through-hole"
    expected = ((0, 0, 0, 10, 10, 10), 1000 - math.pi * 2.5**2 * 10, [1, 8, 18])
    digests = {
        "model.SLDPRT": "992519fdcf8c213d04c6226d19fb20a1e3ed4db3f8a86f8043c2f268b4799066",
        "model.step": "aa6977184f18eca1dc8dcb9a7e14bb9d4fa430f8a506906bee1af2eb627ab628",
    }

    def test_cylindrical_bore(self):
        for name, solid in (("reference", self.read_solid(self.fixture / "model.step")),
                            ("export", self.export_solid())):
            with self.subTest(source=name):
                faces = TopExp_Explorer(solid, TopAbs_FACE)
                walls = 0
                while faces.More():
                    surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
                    faces.Next()
                    if surface.GetType() != GeomAbs_Cylinder:
                        continue
                    walls += 1
                    cylinder = surface.Cylinder()
                    axis = cylinder.Axis()
                    self.assertAlmostEqual(cylinder.Radius(), 2.5, delta=1e-6)
                    self.assertAlmostEqual(axis.Location().X(), 5, delta=1e-6)
                    self.assertAlmostEqual(axis.Location().Y(), 5, delta=1e-6)
                    self.assertAlmostEqual(axis.Direction().X(), 0, delta=1e-9)
                    self.assertAlmostEqual(axis.Direction().Y(), 0, delta=1e-9)
                self.assertEqual(walls, 2)


class OpenShellTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-open-shell"
    expected = ((0, 0, 0, 10, 10, 10), 1000 - 8 * 8 * 9, [1, 11, 24])
    digests = {
        "model.SLDPRT": "158442be99857410c04684a08597259bde962c4e91e545633ea6a9c3e5bdfbc8",
        "model.step": "cdcab091a51d460b6746fd3168f8bb294120a805fd672e1d5d2c9e16bee42d31",
    }

    def test_wall_positions_and_opening(self):
        for source, shape in (("reference", self.read_solid(self.fixture / "model.step")),
                              ("export", self.export_solid())):
            probes = [((5, 5, 9.99), TopAbs_OUT), ((5, 5, 5), TopAbs_OUT)]
            for axis, plane, inward in ((0, 1, 1), (0, 9, -1), (1, 1, 1),
                                        (1, 9, -1), (2, 1, 1)):
                # Straddle the analytic inner wall by 0.01 mm, clear of the surface.
                for offset, state in ((-0.01, TopAbs_IN), (0.01, TopAbs_OUT)):
                    point = [5, 5, 5]
                    point[axis] = plane + inward * offset
                    probes.append((tuple(point), state))
            for point, expected in probes:
                with self.subTest(source=source, point=point):
                    classifier = BRepClass3d_SolidClassifier(shape, gp_Pnt(*point), 1e-7)
                    self.assertEqual(classifier.State(), expected)


class ConeTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-cone"
    expected = ((-5, 0, -5, 5, 10, 5), math.pi * 5**2 * 10 / 3, [1, 3, 6])
    digests = {
        "model.SLDPRT": "6c0a13cae5a8df74a463681cc50f3dd550359e463da0935a293fec3865db87b0",
        "model.step": "ee18cc9c1f563347d015b6804f79488703f012123e8a2b3a3f0ee9d453e4f77d",
    }

    def test_conical_surfaces(self):
        for source, shape in (("reference", self.read_solid(self.fixture / "model.step")),
                              ("export", self.export_solid())):
            with self.subTest(source=source):
                faces = TopExp_Explorer(shape, TopAbs_FACE)
                cones = 0
                while faces.More():
                    surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
                    faces.Next()
                    if surface.GetType() != GeomAbs_Cone:
                        continue
                    cones += 1
                    cone = surface.Cone()
                    for value, expected in zip(cone.Apex().Coord(), (0, 10, 0), strict=True):
                        self.assertAlmostEqual(value, expected, delta=1e-6)
                    self.assertAlmostEqual(abs(cone.SemiAngle()), math.atan(0.5), delta=1e-9)
                    self.assertAlmostEqual(cone.Axis().Direction().X(), 0, delta=1e-9)
                    self.assertAlmostEqual(cone.Axis().Direction().Z(), 0, delta=1e-9)
                self.assertEqual(cones, 2)


class LoftTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-loft"
    expected = ((-5, 0, -5, 5, 10, 5), 739.8048832337074, [1, 6, 12])
    digests = {
        "model.SLDPRT": "3ec02e9bf6446f32040260f5924535892d2961e61fdf11afaf5c0bf8e8758973",
        "model.step": "d57f3dd48fcfc4fbd18004569ad7cfd9eb8bad9a1202b2a2696f543372773662",
    }

    def test_spline_sides_and_planar_caps(self):
        for source, shape in (("reference", self.read_solid(self.fixture / "model.step")),
                              ("export", self.export_solid())):
            with self.subTest(source=source):
                kinds = []
                faces = TopExp_Explorer(shape, TopAbs_FACE)
                while faces.More():
                    surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
                    faces.Next()
                    kinds.append(surface.GetType())
                    if surface.GetType() == GeomAbs_BSplineSurface:
                        # Direction labels may be exchanged without changing the patch.
                        directions = [(surface.UDegree(), surface.NbUPoles()),
                                      (surface.VDegree(), surface.NbVPoles())]
                        self.assertCountEqual(directions, [(3, 10), (1, 2)])
                self.assertCountEqual(kinds, [GeomAbs_BSplineSurface] * 4 + [GeomAbs_Plane] * 2)


class LegacyThroughHoleTest(ThroughHoleTest):
    fixture = FIXTURES / "sw2011-through-hole"
    digests = {
        "model.SLDPRT": "b472a5bb9a1e5bfd6e210042f5d1cc0e52bc8ec5fcc819d1d652e82c7218a55e",
        "model.step": "a9f3060196cac89886331b5435d7f15387b949d7464c22f992ed77f2cf68be0e",
    }

    def test_container_and_exporter_version(self):
        with (self.fixture / "model.SLDPRT").open("rb") as part:
            self.assertEqual(part.read(8), bytes.fromhex("d0 cf 11 e0 a1 b1 1a e1"))
        header = (self.fixture / "model.step").read_text().split("ENDSEC;", 1)[0]
        self.assertIn("'SolidWorks 2011'", header)


class SplitFaceTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-split-face"
    expected = ((0, 0, 0, 10, 10, 10), 1000, [1, 7, 15])
    digests = {
        "model.SLDPRT": "9fb2105af09af974e38550fc698aca9874a6e9dff775b2d1bdb07ea983567076",
        "model.step": "05da9d5740ba5892c87ce95b79e947938d592b692d1a004b356040267379f1f6",
    }

    def test_top_patch_centroids_and_areas(self):
        for source, shape in (("reference", self.read_solid(self.fixture / "model.step")),
                              ("export", self.export_solid())):
            with self.subTest(source=source):
                patches = []
                faces = TopExp_Explorer(shape, TopAbs_FACE)
                while faces.More():
                    face = faces.Current()
                    faces.Next()
                    area = GProp_GProps()
                    BRepGProp.SurfaceProperties_s(face, area)
                    x, y, z = area.CentreOfMass().Coord()
                    if abs(z - 10) <= 1e-6:
                        self.assertEqual(BRepAdaptor_Surface(TopoDS.Face_s(face)).GetType(),
                                         GeomAbs_Plane)
                        self.assertAlmostEqual(x, 5, delta=1e-6)
                        self.assertAlmostEqual(area.Mass(), 50, delta=1e-6)
                        patches.append(y)
                self.assertEqual(len(patches), 2)
                for y, expected in zip(sorted(patches), (2.5, 7.5), strict=True):
                    self.assertAlmostEqual(y, expected, delta=1e-6)


class TorusTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-torus"
    expected = ((-7, -2, -7, 7, 2, 7), 40 * math.pi**2, [1, 4, 8])
    digests = {
        "model.SLDPRT": "f2981cb684eb6bb0d3ad697ff223bf061c0dce4ff729d5254473579f0d194cee",
        "model.step": "3ed2ee3128f6d9f1c5fdac5479470ae026cda84148dd68ea08e46ff5693c8585",
    }

    def test_ring_and_tube(self):
        for source, shape in (("reference", self.read_solid(self.fixture / "model.step")),
                              ("export", self.export_solid())):
            with self.subTest(source=source):
                faces = TopExp_Explorer(shape, TopAbs_FACE)
                while faces.More():
                    surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
                    faces.Next()
                    self.assertEqual(surface.GetType(), GeomAbs_Torus)
                    torus = surface.Torus()
                    self.assertAlmostEqual(torus.MajorRadius(), 5, delta=1e-6)
                    self.assertAlmostEqual(torus.MinorRadius(), 2, delta=1e-6)
                    self.assertLessEqual(torus.Location().Distance(gp_Pnt(0, 0, 0)), 1e-6)
                    self.assertAlmostEqual(torus.Axis().Direction().X(), 0, delta=1e-9)
                    self.assertAlmostEqual(torus.Axis().Direction().Z(), 0, delta=1e-9)
                for x, expected in ((0, TopAbs_OUT), (5, TopAbs_IN), (8, TopAbs_OUT)):
                    state = BRepClass3d_SolidClassifier(shape, gp_Pnt(x, 0, 0), 1e-7).State()
                    self.assertEqual(state, expected)


class SphereTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-sphere"
    expected = ((-5, -5, -5, 5, 5, 5), 4 * math.pi * 5**3 / 3, [1, 2, 7])
    digests = {
        "model.SLDPRT": "03b72028c5a3169a2af63cb3da896f5df1546641f6a660f583d27e39431a36a1",
        "model.step": "8997139d676a549ba1562e30c218395a5e4ccf1b8681ac58903b515153a4826b",
    }


class CrossedCylindersTest(CubeReferenceTest):
    fixture = FIXTURES / "sw2022-crossed-cylinders"
    # Volume is the independently measured OCCT property of the paired STEP.
    expected = ((-10, -5, -10, 10, 5, 10), 2474.926181057216, [1, 12, 24])
    digests = {
        "model.SLDPRT": "eeb0d04faa29c60272e987b93fce54fc9694e6f335589cc115fb25b760a51a53",
        "model.step": "7f8225ead7b914f49ec2f50942032b7a67afab7ee29c3d093f4aefa47de7cb37",
    }
