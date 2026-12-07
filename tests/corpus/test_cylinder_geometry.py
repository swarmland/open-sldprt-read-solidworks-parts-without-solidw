"""Cross-check native cylinder supports against the pinned reference STEP solids."""
import json
import math
import os
from pathlib import Path
import subprocess
import unittest

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from scripts.verify_pair import ROOT, LENGTH_TOL_MM, load_step


def support(point, direction, radius):
    # The point closest to the model origin is invariant under axis reversal
    # and under translation of the given point along the same axis.
    along = sum(p * d for p, d in zip(point, direction, strict=True))
    closest = [p - along * d for p, d in zip(point, direction, strict=True)]
    return closest, direction, radius


def same_support(first, second):
    p, u, r = first
    q, v, s = second
    direction_delta = min(math.dist(u, v), math.dist(u, [-x for x in v]))
    return direction_delta <= 1e-9 and math.dist(p, q) <= LENGTH_TOL_MM and abs(r - s) <= LENGTH_TOL_MM


class CylinderGeometryTest(unittest.TestCase):
    def test_native_cylinders_have_the_same_supports_as_step(self):
        corpus = Path(os.environ["CORPUS_ROOT"]).resolve()
        for path in sorted(corpus.glob("*/model.SLDPRT")):
            with self.subTest(case=path.parent.name):
                output = subprocess.check_output([
                    "node", "-e",
                    'const bytes = require("node:fs").readFileSync(process.argv[1]);'
                    'console.log(JSON.stringify(require("./").readCylindricalFaces(bytes)));',
                    path,
                ], cwd=ROOT, text=True)
                native = []
                for face in json.loads(output):
                    self.assertAlmostEqual(math.hypot(*face["axisDirection"]), 1, delta=1e-9)
                    native.append(support(face["axisPointMm"], face["axisDirection"], face["radiusMm"]))
                reference = []
                faces = TopExp_Explorer(load_step(path.with_suffix(".step")), TopAbs_FACE)
                while faces.More():
                    surface = BRepAdaptor_Surface(TopoDS.Face_s(faces.Current()))
                    faces.Next()
                    if surface.GetType() == GeomAbs_Cylinder:
                        cylinder = surface.Cylinder()
                        reference.append(support(cylinder.Location().Coord(), cylinder.Axis().Direction().Coord(),
                                                 cylinder.Radius()))
                # One native face may become several STEP faces on the same support.
                for sources, targets in ((native, reference), (reference, native)):
                    for source in sources:
                        self.assertTrue(any(same_support(source, target) for target in targets), source)
