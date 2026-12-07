import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.verify_pair import ROOT
from scripts.verify_real_world import ENGINES, load_manifest, measure, passes_extended_target, passes_topology_and_distance, pinned_public_url, verified_asset, verify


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

    def test_frozen_cohort_counts_unavailable_assets(self):
        manifest = load_manifest(ROOT / "tests/real-world/cohort.json")
        self.assertEqual(len(manifest["pairs"]), 12)
        self.assertEqual(manifest["expected_native_years"], [2021, 2022, 2024])
        with TemporaryDirectory() as directory:
            report = verify(Path(directory), manifest)
        self.assertEqual(report["unavailable_sources"], 12)
        self.assertEqual(report["native_decoding_recoveries"], [])
        self.assertFalse(report["milestone_passed"])
        self.assertEqual(report["total"], 12)
        self.assertEqual(report["counts"], {engine: {"source-error": 12} for engine in ENGINES})


    def test_project_fallback_has_zero_native_decodes(self):
        match = measure("project", CUBE, CUBE.with_suffix(".step"), native_periodic=True)
        self.assertEqual(match["status"], "match")
        self.assertEqual(match["native_periodic_faces"], 0)


    def test_extended_result_contains_exact_graph_and_directed_distances(self):
        ordinary = measure("project", CUBE, CUBE.with_suffix(".step"))
        measured = measure("project", CUBE, CUBE.with_suffix(".step"), extended=True)
        self.assertEqual(measured["status"], "match")
        comparison = measured["comparison"]
        self.assertTrue(comparison["brep_topology"]["isomorphic"])
        self.assertTrue(passes_topology_and_distance({**comparison, "passed": False}))
        distance = comparison["surface_distance"]
        self.assertEqual(distance["limit_percent_of_reference_diagonal"], 0.05)
        self.assertEqual(distance["export_to_reference_mm"], 0)
        self.assertEqual(distance["reference_to_export_mm"], 0)
        self.assertNotIn("surface_distance", ordinary["comparison"])


    def test_expanded_cohort_preserves_the_frozen_pairs_and_five_releases(self):
        frozen = load_manifest(ROOT / "tests/real-world/cohort.json")
        expanded = load_manifest(ROOT / "tests/real-world/cohort-24.json")
        self.assertEqual(expanded["pairs"][:12], frozen["pairs"])
        self.assertEqual(len(expanded["pairs"]), 24)
        self.assertEqual(expanded["expected_native_years"], [2020, 2021, 2022, 2023, 2024])
        self.assertEqual(expanded["extended_target"]["matches"], 24)

    def test_fetch_accepts_only_public_archive_or_commit_pinned_asset_urls(self):
        prefix = "https://raw.githubusercontent.com/model-author/public-design/"
        pinned = prefix + "a" * 40
        self.assertTrue(pinned_public_url(pinned + "/Engineering%20Parts/body.SLDPRT"))
        self.assertTrue(pinned_public_url("https://osf.io/download/7nq8u/?revision=1"))
        self.assertFalse(pinned_public_url("https://osf.io/download/7nq8u/"))
        self.assertFalse(pinned_public_url(prefix + "main/body.SLDPRT"))
        self.assertFalse(pinned_public_url(pinned + "/%2e%2e/body.SLDPRT"))
        self.assertFalse(pinned_public_url("https://example.com/download/body.SLDPRT"))


    def test_extended_target_requires_every_row_and_original_distance(self):
        row = {"engines": {"project": {"topology_distance_passed": True}}}
        report = {
            "extended_target": {"matches": 24, "surface_distance_limit_percent": 0.05},
            "extended_checks": {"surface_distance_limit_percent": 0.05},
            "total": 24,
            "unavailable_sources": 0,
            "cases": [row] * 24,
        }
        self.assertTrue(passes_extended_target(report))
        smaller = {**report, "total": 23, "cases": [row] * 23,
                   "extended_target": {**report["extended_target"], "matches": 23}}
        self.assertFalse(passes_extended_target(smaller, expected=24))
        self.assertFalse(passes_extended_target({**report, "unavailable_sources": 1}))
        self.assertFalse(passes_extended_target({**report, "cases": [row] * 23}))
        failing_row = {"engines": {"project": {"topology_distance_passed": False}}}
        self.assertFalse(passes_extended_target({**report, "cases": [row] * 23 + [failing_row]}))
        self.assertFalse(passes_extended_target({
            **report, "extended_checks": {"surface_distance_limit_percent": 0.1},
        }))
