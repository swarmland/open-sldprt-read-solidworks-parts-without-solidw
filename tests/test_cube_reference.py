import hashlib
import unittest
from pathlib import Path

from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedMapOfShape

FIXTURE = Path(__file__).parent / "fixtures" / "sw2022-cube"


class CubeReferenceTest(unittest.TestCase):
    def test_fixture_identity(self):
        digests = {
            "model.SLDPRT": "894f71955d59a990456467ec8abcaed5188025542e9660760b93f2236c0bae5e",
            "model.step": "711c2b8a1dfc547e09f9792562730d208e94d3f2f715daf06134e480464ee0d2",
        }
        for name, digest in digests.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest(), digest)

    def test_reference_geometry(self):
        reader = STEPControl_Reader()
        self.assertEqual(reader.ReadFile(str(FIXTURE / "model.step")), IFSelect_RetDone)
        reader.SetSystemLengthUnit(1.0)  # millimetres
        self.assertEqual(reader.TransferRoots(), 1)
        shape = reader.OneShape()
        self.assertTrue(BRepCheck_Analyzer(shape).IsValid())

        bounds = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape, bounds, False, False)
        for actual, expected in zip(bounds.Get(), (0, 0, 0, 20, 20, 20), strict=True):
            self.assertAlmostEqual(actual, expected, delta=1e-6)

        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, props)
        self.assertAlmostEqual(props.Mass(), 8000, delta=1e-6)

        for kind, expected in ((TopAbs_SOLID, 1), (TopAbs_FACE, 6), (TopAbs_EDGE, 12)):
            with self.subTest(kind=kind):
                entities = TopTools_IndexedMapOfShape()
                TopExp.MapShapes_s(shape, kind, entities)
                self.assertEqual(entities.Extent(), expected)
