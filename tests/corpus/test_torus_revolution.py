"""Measure full and partial revolutions against their analytic dimensions."""
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepGProp import BRepGProp
from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Torus
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from scripts.verify_pair import ROOT, load_step, material_probes, volume


class TorusRevolutionTest(unittest.TestCase):
    def check_faces(self, shape, quarter):
        caps = []
        faces = TopExp_Explorer(shape, TopAbs_FACE)
        while faces.More():
            face = TopoDS.Face_s(faces.Current())
            faces.Next()
            surface = BRepAdaptor_Surface(face)
            if surface.GetType() == GeomAbs_Torus:
                torus = surface.Torus()
                self.assertAlmostEqual(torus.MajorRadius(), 5, delta=1e-6)
                self.assertAlmostEqual(torus.MinorRadius(), 2, delta=1e-6)
            else:
                self.assertEqual(surface.GetType(), GeomAbs_Plane)
                props = GProp_GProps()
                BRepGProp.SurfaceProperties_s(face, props)
                self.assertAlmostEqual(props.Mass(), 4 * math.pi, delta=1e-6)
                caps.append(props.CentreOfMass().Coord())
        expected = [(0, 0, -5), (5, 0, 0)] if quarter else []
        self.assertEqual(len(caps), len(expected))
        for actual, center in zip(sorted(caps), expected):
            self.assertLess(math.dist(actual, center), 1e-6)

    def test_full_and_quarter_sweeps(self):
        corpus = Path(os.environ["CORPUS_ROOT"]).resolve()
        diagonal = 5 / math.sqrt(2)
        quadrants = [(1, -1), (1, 1), (-1, 1), (-1, -1)]
        probes = [(x * diagonal, 0, z * diagonal) for x, z in quadrants]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "native.step"
            for model, quarter in (("C15_torus", False), ("C17_torus_quarter", True)):
                with self.subTest(model=model):
                    folder = corpus / model
                    with output.open("wb") as target:
                        subprocess.run(["node", ROOT / "bin/open-sldprt.js", folder / "model.SLDPRT"],
                                       stdout=target, check=True)
                    shapes = [load_step(output), load_step(folder / "model.step")]
                    for shape in shapes:
                        self.assertAlmostEqual(volume(shape), (10 if quarter else 40) * math.pi**2,
                                               delta=1e-6)
                        self.check_faces(shape, quarter)
                    for quadrant, result in zip(quadrants, material_probes(shapes, probes)):
                        expected = "in" if not quarter or quadrant == (1, -1) else "out"
                        self.assertEqual((result["export"], result["reference"]), (expected, expected))
