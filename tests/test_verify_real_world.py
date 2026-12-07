from copy import deepcopy
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.verify_pair import ROOT
from scripts.verify_real_world import ENGINES, EXTENDED_CHECKS, load_manifest, measure, passes_extended_target, passes_topology_and_distance, pinned_public_url, verified_asset, verify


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


    def test_extended_target_requires_pinned_cases_and_measured_geometry(self):
        manifest = load_manifest(ROOT / "tests/real-world/cohort-24.json")
        project = measure("project", CUBE, CUBE.with_suffix(".step"), extended=True, typed=True)
        project["topology_distance_passed"] = True
        cases = []
        for case in manifest["pairs"]:
            case_project = deepcopy(project)
            if case.get("comparison") == "multi-solid":
                count = case.get("published_solids", 2)
                matched = [{"export": index, "reference": index} for index in range(1, count + 1)]
                case_project["comparison"] = {
                    "scope": "multi-solid",
                    "export_solid_count": count,
                    "reference_solid_count": count,
                    "matched": matched,
                    "comparisons": [{**pair, "comparison": project["comparison"]} for pair in matched],
                    "unmatched_export": [],
                    "unmatched_reference": [],
                    "extended_comparisons": [{**pair, "comparison": project["comparison"]} for pair in matched],
                }
            cases.append({
                "fixture": case["id"], "native_solidworks_year": case["native_solidworks_year"],
                "source_sha256": {role: case[role]["sha256"] for role in ("native", "step")},
                "engines": {"project": case_project},
            })
            if "published_solids" in case:
                cases[-1]["published_solids"] = case["published_solids"]
        report = {
            "extended_target": manifest["extended_target"],
            "extended_checks": EXTENDED_CHECKS,
            "total": 24,
            "unavailable_sources": 0,
            "typed_cases": [manifest["pairs"][0]["id"]],
            "cases": cases,
        }

        def passes(value):
            return passes_extended_target(value, expected=24, manifest=manifest,
                                          typed_cases=report["typed_cases"])

        self.assertTrue(passes(report))
        self.assertFalse(passes({**report, "unavailable_sources": 1}))
        self.assertFalse(passes({**report, "cases": report["cases"][:-1]}))
        self.assertFalse(passes({**report, "cases": [*report["cases"][:-1], report["cases"][0]]}))
        self.assertFalse(passes({**report, "extended_checks": {**EXTENDED_CHECKS, "surface_distance_limit_percent": 0.1}}))
        self.assertFalse(passes({key: value for key, value in report.items() if key != "typed_cases"}))
        for field, wrong in (("fixture", "substitute"), ("native_solidworks_year", 2017),
                             ("source_sha256", {"native": "wrong", "step": "wrong"})):
            with self.subTest(field=field):
                altered = deepcopy(report)
                altered["cases"][0][field] = wrong
                self.assertFalse(passes(altered))
        for key in ("brep_topology", "shell_topology", "geometry_types"):
            with self.subTest(measurement=key):
                altered = deepcopy(report)
                altered["cases"][0]["engines"]["project"]["comparison"].pop(key)
                self.assertFalse(passes(altered))
        altered = deepcopy(report)
        distance = altered["cases"][0]["engines"]["project"]["comparison"]["surface_distance"]
        distance["reference_to_export_mm"] = distance["limit_mm"] * 2
        self.assertFalse(passes(altered))
        altered["cases"][0]["engines"]["project"]["comparison"] = []
        self.assertFalse(passes(altered))

        altered = deepcopy(report)
        altered["cases"][0]["engines"]["project"]["comparison"]["shell_topology"]["export"]["shells"][0]["closed"] = False
        self.assertFalse(passes(altered))

        altered = deepcopy(report)
        row = next(row for row in altered["cases"] if row["fixture"] == "Sheet_Mold_Frame")
        shortened = row["engines"]["project"]["comparison"]
        for key in ("matched", "comparisons", "extended_comparisons"):
            shortened[key].pop()
        shortened.update(export_solid_count=3, reference_solid_count=3)
        row["published_solids"] = 3
        self.assertFalse(passes(altered))

    def test_extended_multi_solid_evidence_covers_the_whole_pairing(self):
        solid = measure("project", CUBE, CUBE.with_suffix(".step"), extended=True)["comparison"]
        matched = [{"export": 1, "reference": 2}, {"export": 2, "reference": 1}]
        report = {
            "scope": "multi-solid",
            "export_solid_count": 2,
            "reference_solid_count": 2,
            "matched": matched,
            "comparisons": [{**pair, "comparison": solid} for pair in matched],
            "unmatched_export": [],
            "unmatched_reference": [],
            "extended_comparisons": [{**pair, "comparison": solid} for pair in matched],
        }
        self.assertTrue(passes_topology_and_distance(report))
        self.assertFalse(passes_topology_and_distance({**report, "extended_comparisons": report["extended_comparisons"][:1]}))
        duplicated = [report["extended_comparisons"][0]] * 2
        self.assertFalse(passes_topology_and_distance({**report, "extended_comparisons": duplicated}))
        self.assertFalse(passes_topology_and_distance({**report, "unmatched_export": [2]}))
        forged_pair = {"export": 1, "reference": 1}
        altered = {**report, "matched": [forged_pair], "export_solid_count": 1, "reference_solid_count": 1,
                   "extended_comparisons": [{**forged_pair, "comparison": solid}]}
        self.assertFalse(passes_topology_and_distance(altered))
