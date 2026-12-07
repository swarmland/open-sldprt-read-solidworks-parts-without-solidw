import hashlib
import subprocess
import tempfile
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

    def measure(self, path):
        reader = STEPControl_Reader()
        self.assertEqual(reader.ReadFile(str(path)), IFSelect_RetDone)
        reader.SetSystemLengthUnit(1.0)  # millimetres
        self.assertEqual(reader.TransferRoots(), 1)
        shape = reader.OneShape()
        self.assertTrue(BRepCheck_Analyzer(shape).IsValid())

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
        reference = self.measure(FIXTURE / "model.step")
        self.assert_geometry(reference, ((0, 0, 0, 20, 20, 20), 8000, [1, 6, 12]))

    def test_native_export_matches_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "converted.step"
            # Only native bytes travel into the converter process.
            result = subprocess.run(
                ["node", "-e", "process.stdout.write(require(process.argv[1]).exportStep("
                 "require('node:fs').readFileSync(0)))", str(FIXTURE.parents[2])],
                input=(FIXTURE / "model.SLDPRT").read_bytes(),
                cwd=directory, capture_output=True, check=True,
            )
            output.write_bytes(result.stdout)
            self.assert_geometry(self.measure(output), self.measure(FIXTURE / "model.step"))
