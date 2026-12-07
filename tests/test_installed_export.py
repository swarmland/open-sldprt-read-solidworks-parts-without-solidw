import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_cube_reference

ROOT = Path(__file__).resolve().parents[1]


class InstalledExportTest(unittest.TestCase):
    def test_packed_converter_uses_only_native_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            consumer = Path(directory)
            manifest = subprocess.check_output(
                ["npm", "pack", "--json", "--ignore-scripts", "--pack-destination", consumer],
                cwd=ROOT, text=True,
            )
            package, = json.loads(manifest)
            paths = {file["path"] for file in package["files"]}
            self.assertTrue({"LICENSE", "index.js", "package.json"} <= paths)
            self.assertFalse(any(path.startswith("tests/") for path in paths))
            subprocess.run(
                ["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund",
                 consumer / package["filename"]],
                cwd=consumer, check=True, capture_output=True,
            )
            command = [
                "node", "-e",
                "const {exportStep} = require('open-sldprt');"
                "process.stdout.write(exportStep(require('node:fs').readFileSync(0)));",
            ]
            oracle = test_cube_reference.CubeReferenceTest()
            native = (oracle.fixture / "model.SLDPRT").read_bytes()
            step = subprocess.run(command, input=native, cwd=consumer,
                                  capture_output=True, check=True).stdout
            output = consumer / "exported.step"
            output.write_bytes(step)

            original = oracle.fixture / "model.step"
            oracle.assert_geometry(oracle.measure(oracle.read_solid(output)),
                                   oracle.measure(oracle.read_solid(original)))

            failed = subprocess.run(command, input=native[:32], cwd=consumer, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(failed.stdout, b"")
