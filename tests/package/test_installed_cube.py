import json
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.verify_pair import ROOT, difference_volume, load_step, properties


class PackedConsumerTest(unittest.TestCase):
    def test_installed_reader_and_cli(self):
        fixture = ROOT / "tests/fixtures/sw2022-cube"
        with tempfile.TemporaryDirectory() as directory:
            consumer = Path(directory)
            packed = subprocess.check_output(["npm", "pack", "--json", "--pack-destination", consumer],
                                             cwd=ROOT, text=True)
            archive = consumer / json.loads(packed)[0]["filename"]
            with tarfile.open(archive) as package:
                entries = set(package.getnames())
                self.assertTrue({"package/LICENSE", "package/README.md", "package/bin/open-sldprt.js",
                                 "package/index.js"} <= entries)
                self.assertFalse(any(name.startswith("package/tests/") for name in entries))
                self.assertTrue(json.load(package.extractfile("package/package.json"))["private"])
            (consumer / "package.json").write_text('{"name":"test-consumer","private":true}')
            subprocess.run(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", archive],
                           cwd=consumer, check=True)
            native = (fixture / "model.SLDPRT").read_bytes()
            script = 'console.log(JSON.stringify(require("open-sldprt").inspectPart(require("fs").readFileSync(0))))'
            inspection = subprocess.check_output(["node", "-e", script], cwd=consumer, input=native)
            self.assertEqual(json.loads(inspection), {
                "bodies": 1, "faces": 6, "edges": 12, "vertices": 8, "facesBySurface": {"plane": 6},
            })
            shutil.copyfile(Path(__file__).with_name("consumer.mts"), consumer / "consumer.mts")
            subprocess.run(["node", ROOT / "node_modules/typescript/bin/tsc", "--strict", "--target", "ES2022",
                            "--module", "NodeNext", "consumer.mts"], cwd=consumer, check=True)
            esm = ('import { measure } from "./consumer.mjs"; import { readFileSync } from "node:fs";'
                   'console.log(JSON.stringify(measure(readFileSync(0))));')
            typed = subprocess.check_output(["node", "--input-type=module", "-e", esm], cwd=consumer, input=native)
            self.assertEqual(json.loads(typed), {
                "solids": 1, "planes": 6, "cylinders": 0, "histogramCylinders": 0, "vertices": 8, "edgesWithStart": 12, "step": True,
            })
            output = consumer / "cube.step"
            with output.open("wb") as target:
                subprocess.run(["npm", "exec", "--offline", "--", "open-sldprt", "-"],
                               cwd=consumer, input=native, stdout=target, check=True)
            shape = load_step(output)
            reference = load_step(fixture / "model.step")
            props = properties(shape)
            self.assertEqual(props["counts"], {"solids": 1, "faces": 6, "edges": 12})
            self.assertAlmostEqual(props["volume_mm3"], 8000, delta=1e-6)
            for value, expected in zip(props["bounds_mm"], (0, 0, 0, 20, 20, 20), strict=True):
                self.assertAlmostEqual(value, expected, delta=1e-6)
            for a, b in ((shape, reference), (reference, shape)):
                self.assertAlmostEqual(difference_volume(a, b), 0, delta=1e-6)
