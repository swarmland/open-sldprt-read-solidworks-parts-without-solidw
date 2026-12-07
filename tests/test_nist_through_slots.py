import math
from pathlib import Path
import subprocess
import tempfile
import unittest

from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_WIRE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from scripts.verify_pair import ROOT, load_step, load_wireframe_reference, material_probes

FIXTURE = ROOT / "tests/native-fixtures/nist-sw2018-ftc09"
THICKNESS = 3.03784
# End-center X coordinates, centerline Z and radius of the semicircular ends (mm).
SLOTS = [(38.1, 57.15, -95.25, 3.175), (38.1, 57.15, -76.2, 3.175),
         (33.3375, 61.9125, -50.8, 4.7625)]


class PlateThroughSlotTest(unittest.TestCase):
    def check_openings(self, solid):
        wires = TopExp_Explorer(solid, TopAbs_WIRE)
        openings = []
        while wires.More():
            wire = TopoDS.Wire_s(wires.Current())
            wires.Next()
            bounds = Bnd_Box()
            BRepBndLib.AddOptimal_s(wire, bounds, False, False)
            xmin, ymin, zmin, xmax, ymax, zmax = bounds.Get()
            if abs(ymax - ymin) < 1e-6:
                openings.append(((xmin, ymin, zmin, xmax, ymax, zmax), wire))
        for left, right, z, radius in SLOTS:
            for y in (0, THICKNESS):
                with self.subTest(z=z, y=y):
                    expected = (left - radius, y, z - radius, right + radius, y, z + radius)
                    matches = [wire for bounds, wire in openings if math.dist(bounds, expected) < 1e-6]
                    self.assertEqual(len(matches), 1)
                    face = BRepBuilderAPI_MakeFace(matches[0], True).Face()
                    props = GProp_GProps()
                    BRepGProp.SurfaceProperties_s(face, props)
                    area = 2 * radius * (right - left) + math.pi * radius**2
                    self.assertAlmostEqual(props.Mass(), area, delta=1e-6)

    def test_slot_openings_and_material(self):
        nominal, _ = load_wireframe_reference(FIXTURE / "nominal.step")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "export.step"
            with output.open("wb") as target:
                subprocess.run(["node", ROOT / "bin/open-sldprt.js", FIXTURE / "model.SLDPRT"],
                               stdout=target, check=True)
            shapes = (load_step(output), nominal)
            for shape in shapes:
                self.check_openings(shape)
            for left, right, z, r in SLOTS:
                mid = (left + right) / 2
                for x, depth, expected in ((mid, z, "out"), (left - r + 0.1, z, "out"),
                                           (right + r - 0.1, z, "out"), (left - r - 0.1, z, "in"),
                                           (right + r + 0.1, z, "in"), (mid, z + r + 0.1, "in"),
                                           (mid, z - r - 0.1, "in")):
                    with self.subTest(x=x, z=depth):
                        result, = material_probes(shapes, [(x, THICKNESS / 2, depth)])
                        self.assertEqual((result["export"], result["reference"]), (expected, expected))
