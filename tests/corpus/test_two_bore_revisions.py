"""Run with CORPUS_ROOT pointing to one pinned SW2011 or SW2022 fixture folder."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from scripts.verify_pair import ROOT, load_step


class TwoBoreRevisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        corpus = Path(os.environ["CORPUS_ROOT"]).resolve()
        cls.initial = corpus / "C07_cube_two_holes"
        cls.revised = corpus / "C08_cube_second_hole_modified"

    def assert_bores(self, shape, second_radius):
        faces = TopExp_Explorer(shape, TopAbs_FACE)
        centers = set()
        while faces.More():
            surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
            faces.Next()
            if surface.GetType() != GeomAbs_Cylinder:
                continue
            cylinder = surface.Cylinder()
            self.assertAlmostEqual(abs(cylinder.Axis().Direction().Z()), 1, delta=1e-9)
            x, y, _ = cylinder.Location().Coord()
            center = (3, 3) if abs(x - 3) <= 1e-6 else (7, 7)
            self.assertAlmostEqual(x, center[0], delta=1e-6)
            self.assertAlmostEqual(y, center[1], delta=1e-6)
            radius = 2.5 if center == (3, 3) else second_radius
            self.assertAlmostEqual(cylinder.Radius(), radius, delta=1e-6)
            centers.add(center)
        self.assertEqual(centers, {(3, 3), (7, 7)})

    def test_bore_axes_and_radii(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "native-export.step"
            for folder, radius in ((self.initial, 2.5), (self.revised, 1.5)):
                with self.subTest(revision=folder.name):
                    self.assert_bores(load_step(folder / "model.step"), radius)
                    with output.open("wb") as target:
                        subprocess.run(["node", ROOT / "bin/open-sldprt.js", folder / "model.SLDPRT"],
                                       stdout=target, cwd=directory, check=True)
                    self.assert_bores(load_step(output), radius)

    def test_added_annulus(self):
        run = subprocess.run([sys.executable, ROOT / "scripts/verify_pair.py",
                              self.revised / "model.SLDPRT", self.initial / "model.step"],
                             capture_output=True, text=True)
        report = json.loads(run.stdout)
        self.assertEqual(run.returncode, 1, report)
        self.assertFalse(report["passed"])
        self.assertEqual(report["export"]["counts"], report["reference"]["counts"])
        for delta in report["bounds_delta_mm"]:
            self.assertAlmostEqual(delta, 0, delta=1e-6)
        for field in ("extra_mm3", "volume_delta_mm3"):
            self.assertAlmostEqual(report[field], 40 * math.pi, delta=1e-6)
        self.assertAlmostEqual(report["missing_mm3"], 0, delta=1e-6)
