import unittest

from scripts.summarize_corpus import RELEASE_FIXTURES, summarize


class CorpusSummaryTest(unittest.TestCase):
    def setUp(self):
        self.report = {"cases": [
            {
                "fixture": name,
                "status": "match",
                "result": {
                    "bounds_delta_mm": [0, 0, 0, 0, 0, -2e-9],
                    "volume_delta_mm3": 3e-9,
                    "surface_area_delta_percent": 0,
                    "geometry_types": {"isomorphic": True},
                    "unit_comparison": {"passed": True},
                    "brep_topology": {"isomorphic": True},
                    "export_schema": {"entities_checked": 170},
                    "shell_topology": {"passed": True},
                    "surface_distance": {"max_percent_of_reference_diagonal": 0,
                                         "limit_percent_of_reference_diagonal": 0.01},
                    "export": {"counts": {"faces": 6, "edges": 12, "vertices": 8}},
                    "reference": {"counts": {"faces": 6, "edges": 12, "vertices": 8}},
                },
            }
            for name in RELEASE_FIXTURES["SW2022"]
        ]}

    def test_summary_uses_absolute_deltas_and_all_face_counts(self):
        self.report["cases"][1]["result"]["volume_delta_mm3"] = -4e-9
        self.report["cases"][1]["result"]["surface_area_delta_percent"] = -0.125
        self.report["cases"][1]["result"]["surface_distance"]["max_percent_of_reference_diagonal"] = 0.004
        summary = summarize(self.report, "SW2022")
        self.assertIn("Reviewed fixtures passing strict comparison: 24/24", summary)
        self.assertIn("delta: 2e-09 mm", summary)
        self.assertIn("delta: 4e-09 mm³", summary)
        self.assertIn("Matching face counts: 24/24", summary)
        self.assertIn("Matching edge counts: 24/24", summary)
        self.assertIn("Matching vertex counts: 24/24", summary)
        self.assertIn("Matching closed shells and edge incidence: 24/24", summary)
        self.assertIn("Generated AP214 STEP model checks passed: 24/24", summary)
        self.assertIn("Matching B-rep incidence graphs: 24/24", summary)
        self.assertIn("Matching STEP unit scales: 24/24", summary)
        self.assertIn("Matching STEP surface and curve types: 24/24", summary)
        self.assertIn("Largest absolute relative surface area delta: 0.125%", summary)
        self.assertIn("Largest sampled symmetric Hausdorff distance: 0.004%", summary)
        self.assertIn("(limit 0.01%)", summary)

    def test_mixed_distance_limits_fail(self):
        self.report["cases"][0]["result"]["surface_distance"]["limit_percent_of_reference_diagonal"] = 0.1
        with self.assertRaisesRegex(ValueError, "inconsistent surface-distance limits"):
            summarize(self.report, "SW2022")

    def test_missing_area_measurement_fails(self):
        self.report["cases"][0]["result"].pop("surface_area_delta_percent")
        with self.assertRaisesRegex(KeyError, "surface_area_delta_percent"):
            summarize(self.report, "SW2022")

    def test_missing_case_fails(self):
        self.report["cases"].pop()
        with self.assertRaisesRegex(ValueError, "missing: C24_cube_sw2022_native"):
            summarize(self.report, "SW2022")

    def test_same_length_substitution_or_duplicate_fails(self):
        for name in ("C99_unreviewed", "C23_cube_sw2011_to_2022"):
            with self.subTest(name=name):
                self.report["cases"][-1]["fixture"] = name
                with self.assertRaisesRegex(ValueError, f"unexpected or repeated: {name}"):
                    summarize(self.report, "SW2022")

    def test_failed_comparison_does_not_produce_a_success_summary(self):
        self.report["cases"][0]["status"] = "mismatch"
        with self.assertRaisesRegex(ValueError, "failed comparisons: C00_cube_10mm"):
            summarize(self.report, "SW2022")
