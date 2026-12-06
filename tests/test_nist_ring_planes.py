import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from OCP.GeomAbs import GeomAbs_Plane

from scripts.verify_pair import ROOT, load_step
from test_edge_finishes import surfaces

FIXTURE = ROOT / "tests/native-fixtures/nist-sw2018-ftc11"


class RingPlanesTest(unittest.TestCase):
    def plane_elevations(self, path):
        elevations = []
        for surface in surfaces(load_step(path)):
            if surface.GetType() == GeomAbs_Plane:
                plane = surface.Plane()
                self.assertAlmostEqual(abs(plane.Axis().Direction().Z()), 1, delta=1e-12)
                elevations.append(plane.Location().Z())
        self.assertEqual(len(elevations), 2)
        return sorted(elevations)

    def test_source_identity(self):
        for name, expected in (
            ("model.SLDPRT", "07f8b1f55d6adba7c76901bc1655f2d04e14509ffc2d82426c3ce28af67f7db5"),
            ("nominal.step", "a5abfea460499dc31bc812aca68917948a117565fea4f5a080e36eb32f39650d"),
        ):
            self.assertEqual(hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest(), expected)

    def test_absolute_plane_elevations(self):
        part = FIXTURE / "model.SLDPRT"
        probe = """
            const { readBrep, brep } = require("sldprt");
            const file = require("node:fs").readFileSync(process.argv[1]);
            const planes = brep.model(readBrep(file).parsed).faces
                .map(face => face.surface).filter(surface => surface.type === "plane");
            console.log(JSON.stringify(planes.map(plane => [plane.p[2] * 1000, plane.n[2]])));
        """
        output = subprocess.check_output(["node", "-e", probe, part], cwd=ROOT, text=True)
        native = sorted(json.loads(output))
        self.assertEqual(len(native), 2)
        with tempfile.TemporaryDirectory() as directory:
            converted = Path(directory) / "converted.step"
            with converted.open("wb") as target:
                subprocess.run(["node", ROOT / "bin/open-sldprt.js", part], stdout=target,
                               check=True, cwd=directory)
            exported = self.plane_elevations(converted)
        nominal = self.plane_elevations(FIXTURE / "nominal.step")
        for (native_z, normal_z), export_z, nominal_z, expected_z in zip(
                native, exported, nominal, (-1.499997, 0.425003), strict=True):
            self.assertAlmostEqual(abs(normal_z), 1, delta=1e-12)
            self.assertAlmostEqual(native_z, expected_z, delta=1e-10)
            self.assertAlmostEqual(export_z, native_z, delta=1e-10)
            self.assertAlmostEqual(native_z - nominal_z, 0.000003, delta=1e-10)
