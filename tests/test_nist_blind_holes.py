import hashlib
import math
import subprocess
import tempfile
import unittest
from pathlib import Path

from OCP.Bnd import Bnd_Box
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder
from OCP.gp import gp_Pnt
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN, TopAbs_OUT, TopAbs_SOLID
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopTools import TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS

from scripts.verify_pair import ROOT, load_step

FIXTURE = ROOT / "tests/native-fixtures/nist-sw2018-ctc01"


class BlindDrillTest(unittest.TestCase):
    def check_drills(self, solid):
        cylinders, tips = set(), set()
        faces = TopExp_Explorer(solid, TopAbs_FACE)
        while faces.More():
            face = TopoDS.Face_s(faces.Current())
            faces.Next()
            surface = BRepAdaptor_Surface(face)
            if surface.GetType() == GeomAbs_Cylinder:
                cylinder = surface.Cylinder()
                x, _, z = cylinder.Location().Coord()
                if abs(abs(x) - 30) > 1e-6 or abs(z + 25) > 1e-6:
                    continue
                self.assertAlmostEqual(abs(cylinder.Axis().Direction().Y()), 1, delta=1e-9)
                self.assertAlmostEqual(cylinder.Radius(), 10, delta=1e-6)
                bounds = Bnd_Box()
                BRepBndLib.AddOptimal_s(face, bounds, False, False)
                self.assertAlmostEqual(bounds.Get()[1], -125, delta=1e-6)
                self.assertAlmostEqual(bounds.Get()[4], -80, delta=1e-6)
                cylinders.add(round(x))
            elif surface.GetType() == GeomAbs_Cone:
                cone = surface.Cone()
                x, y, z = cone.Apex().Coord()
                self.assertAlmostEqual(abs(x), 30, delta=1e-6)
                self.assertAlmostEqual(y, -80 + 10 / math.tan(math.radians(59)), delta=1e-6)
                self.assertAlmostEqual(z, -25, delta=1e-6)
                self.assertAlmostEqual(abs(cone.Axis().Direction().Y()), 1, delta=1e-9)
                self.assertAlmostEqual(abs(cone.SemiAngle()), math.radians(59), delta=1e-8)
                tips.add(round(x))
        self.assertEqual(cylinders, {-30, 30})
        self.assertEqual(tips, cylinders)
        for x in cylinders:
            for dx, y, state in ((0, -100, TopAbs_OUT), (0, -75, TopAbs_OUT),
                                 (8, -75, TopAbs_IN), (0, -73, TopAbs_IN)):
                with self.subTest(x=x + dx, y=y):
                    point = gp_Pnt(x + dx, y, -25)
                    self.assertEqual(BRepClass3d_SolidClassifier(solid, point, 1e-7).State(), state)

    def test_blind_holes_in_native_export(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "converted.step"
            with path.open("wb") as target:
                subprocess.run(["node", ROOT / "bin/open-sldprt.js", FIXTURE / "model.SLDPRT"],
                               cwd=directory, stdout=target, check=True)
            self.check_drills(load_step(path))

    def test_blind_holes_in_nominal_solid(self):
        path = FIXTURE / "nominal.step"
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         "e081d518484d5c708c6729353237f94a7d97da2b74a10d60d4c0d146d67a5855")
        reader = STEPControl_Reader()
        self.assertEqual(reader.ReadFile(str(path)), IFSelect_RetDone)
        reader.SetSystemLengthUnit(1)
        self.assertEqual(reader.TransferRoots(), 1)
        solids = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(reader.OneShape(), TopAbs_SOLID, solids)
        self.assertEqual(solids.Extent(), 1)
        self.check_drills(solids.FindKey(1))
