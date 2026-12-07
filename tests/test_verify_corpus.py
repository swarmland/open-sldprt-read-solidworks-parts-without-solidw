import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BORE = ROOT / "tests/fixtures/sw2022-through-hole"


def run_corpus(root, *options):
    run = subprocess.run([sys.executable, ROOT / "scripts/verify_corpus.py", *options, root],
                         text=True, capture_output=True)
    return run.returncode, json.loads(run.stdout)


class CorpusVerificationTest(unittest.TestCase):
    def test_forwards_optional_geometry_checks_to_each_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(BORE, root / "c-match")
            code, report = run_corpus(root, "--check-surface-area", "--check-vertices", "--surface-distance-limit-percent", "0.01", "--check-shells", "--check-export-schema", "--check-topology", "--check-units", "--check-geometry-types")
            self.assertEqual(code, 0, report)
            comparison = report["cases"][0]["result"]
            self.assertGreater(comparison["reference"]["surface_area_mm2"], 0)
            self.assertLessEqual(abs(comparison["surface_area_delta_percent"]), 0.5)
            self.assertEqual(comparison["export"]["counts"]["edges"], comparison["reference"]["counts"]["edges"])
            self.assertLessEqual(comparison["surface_distance"]["max_percent_of_reference_diagonal"], 0.01)
            self.assertEqual(comparison["surface_distance"]["limit_percent_of_reference_diagonal"], 0.01)
            self.assertTrue(comparison["shell_topology"]["passed"])
            self.assertGreater(comparison["export_schema"]["entities_checked"], 0)
            self.assertTrue(comparison["brep_topology"]["isomorphic"])
            self.assertTrue(comparison["unit_comparison"]["passed"])
            self.assertTrue(comparison["geometry_types"]["isomorphic"])
            self.assertGreater(comparison["reference"]["counts"]["vertices"], 0)
            self.assertEqual(comparison["export"]["counts"]["vertices"], comparison["reference"]["counts"]["vertices"])

    def test_negative_scientific_limit_preserves_pair_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(BORE, root / "c-match")
            code, report = run_corpus(root, "--surface-distance-limit-percent=-1e-6")
            self.assertEqual(code, 2, report)
            self.assertIn("finite, positive surface-distance limit", report["cases"][0]["result"]["error"])

    def test_empty_and_mixed_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            code, result = run_corpus(root)
            self.assertEqual(code, 2)
            self.assertFalse(result["passed"])

            shutil.copytree(BORE, root / "c-match")
            code, result = run_corpus(root)
            self.assertEqual(code, 0, result)
            self.assertTrue(result["passed"])

            shutil.copytree(BORE, root / "b-mismatch")
            shutil.copyfile(ROOT / "tests/controls/moved-hole.step", root / "b-mismatch/model.step")
            code, result = run_corpus(root)
            self.assertEqual(code, 1)
            self.assertEqual(result["totals"], {"match": 1, "mismatch": 1, "error": 0})

            (root / "a-incomplete").mkdir()
            code, result = run_corpus(root)
            self.assertEqual(code, 2)
            self.assertEqual(result["totals"], {"match": 1, "mismatch": 1, "error": 1})
            self.assertEqual([c["fixture"] for c in result["cases"]],
                             ["a-incomplete", "b-mismatch", "c-match"])
            self.assertGreater(result["cases"][1]["result"]["extra_mm3"], 97)
