import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts.verify_pair import ROOT
from scripts.verify_real_world import ENGINES, measure, verified_asset


CUBE = ROOT / "tests/fixtures/sw2022-cube/model.SLDPRT"


class RealWorldRunnerTest(unittest.TestCase):
    def test_engines_both_use_independent_geometry_comparison(self):
        for engine in ENGINES:
            with self.subTest(engine=engine):
                match = measure(engine, CUBE, CUBE.with_suffix(".step"))
                self.assertEqual(match["status"], "match")
                self.assertEqual(match["comparison"]["export"]["counts"], {"solids": 1, "faces": 6, "edges": 12})

    def test_export_failure_keeps_exit_code_and_diagnostic(self):
        command = [sys.executable, "-c", 'import sys; print("cannot convert", file=sys.stderr); sys.exit(7)']
        with patch.dict(ENGINES, {"upstream": command}):
            failure = measure("upstream", CUBE, CUBE.with_suffix(".step"))
        self.assertEqual(failure, {"status": "export-error", "exit_code": 7, "error": "cannot convert"})

    def test_asset_must_match_digest(self):
        asset = {"path": CUBE.name, "sha256": hashlib.sha256(CUBE.read_bytes()).hexdigest()}
        self.assertEqual(verified_asset(CUBE.parent, asset), CUBE)
        asset["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            verified_asset(CUBE.parent, asset)
        asset["path"] = Path("..") / CUBE.name
        with self.assertRaisesRegex(ValueError, "source-relative"):
            verified_asset(CUBE.parent, asset)
