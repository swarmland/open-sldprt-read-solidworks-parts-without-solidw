import itertools
import math
from pathlib import Path
import subprocess
import tempfile
import unittest

from OCP.Bnd import Bnd_Box
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN, TopAbs_OUT
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from scripts.verify_pair import ROOT, load_step, load_wireframe_reference

FIXTURE = ROOT / "tests/native-fixtures/nist-sw2018-ftc09"
CENTERS = set(itertools.product((-82.55, 82.55), (-107.95, 107.95)))


class CountersinkTest(unittest.TestCase):
    def check_countersinks(self, solid):
        bores, cones = set(), set()
        faces = TopExp_Explorer(solid, TopAbs_FACE)
        while faces.More():
            face = TopoDS.Face_s(faces.Current())
            faces.Next()
            surface = BRepAdaptor_Surface(face)
            kind = surface.GetType()
            if kind not in (GeomAbs_Cylinder, GeomAbs_Cone):
                continue
            support = surface.Cylinder() if kind == GeomAbs_Cylinder else surface.Cone()
            x, _, z = support.Location().Coord()
            center = next((c for c in CENTERS if math.dist(c, (x, z)) < 1e-6), None)
            if center is None:
                continue
            self.assertAlmostEqual(abs(support.Axis().Direction().Y()), 1, delta=1e-9)
            bounds = Bnd_Box()
            BRepBndLib.AddOptimal_s(face, bounds, False, False)
            low, high = bounds.Get()[1::3]
            if kind == GeomAbs_Cylinder:
                self.assertAlmostEqual(support.Radius(), 2.9718, delta=1e-6)
                self.assertAlmostEqual(low, 0, delta=1e-6)
                self.assertAlmostEqual(high, 2.27584, delta=1e-6)
                bores.add(center)
            else:
                self.assertAlmostEqual(low, 2.27584, delta=1e-6)
                self.assertAlmostEqual(high, 3.03784, delta=1e-6)
                angle = abs(support.SemiAngle())
                self.assertAlmostEqual(angle, math.pi / 4, delta=1e-8)
                mouth_radius = abs(high - support.Apex().Y()) * math.tan(angle)
                self.assertAlmostEqual(mouth_radius, 3.7338, delta=1e-6)
                cones.add(center)
        self.assertEqual(bores, CENTERS)
        self.assertEqual(cones, CENTERS)
        classifier = BRepClass3d_SolidClassifier(solid)
        for x, z in CENTERS:
            for dx, y, expected in ((0, 0.1, TopAbs_OUT), (3.1, 0.5, TopAbs_IN),
                                    (3.1, 2.9, TopAbs_OUT), (3.8, 2.9, TopAbs_IN)):
                with self.subTest(center=(x, z), dx=dx, y=y):
                    classifier.Perform(gp_Pnt(x + dx, y, z), 1e-6)
                    self.assertEqual(classifier.State(), expected)

    def test_nominal_solid(self):
        solid, omitted = load_wireframe_reference(FIXTURE / "nominal.step")
        self.assertEqual(omitted, {"wire": 3})
        self.check_countersinks(solid)

    def test_native_export(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "export.step"
            with path.open("wb") as target:
                subprocess.run(["node", ROOT / "bin/open-sldprt.js", FIXTURE / "model.SLDPRT"],
                               stdout=target, cwd=directory, check=True)
            self.check_countersinks(load_step(path))
