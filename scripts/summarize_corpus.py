"""Check the pinned CI report against the expected release and summarize its geometry."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path


COMMON_FIXTURES = (
    "C00_cube_10mm",
    "C01_cube_20mm",
    "C02_cube_translated",
    "C03_cube_fillet_1mm",
    "C04_cube_hole_5mm",
    "C05_cube_hole_3mm",
    "C06_cube_hole_moved",
    "C07_cube_two_holes",
    "C08_cube_second_hole_modified",
    "C09_cube_chamfer_1mm",
    "C10_cube_shell_1mm",
    "C11_cube_hole_4mm",
    "C12_cube_fillet_1mm_edge2",
    "C13_cone",
    "C14_sphere",
    "C15_torus",
    "C16_loft_spline",
    "C17_torus_quarter",
    "C18_cube_split_line",
    "C19_half_cylinder",
    "C20_cylinders_crossed",
    "C21_cylinder_fillet",
)
RELEASE_FIXTURES = {
    "SW2011": COMMON_FIXTURES + (
        "C22_cube_sw2011_native", "C25_cone_sw2011_native", "C26_cube_hole_sw2011_native",
    ),
    "SW2022": COMMON_FIXTURES + ("C23_cube_sw2011_to_2022", "C24_cube_sw2022_native"),
}


def summarize(report, release):
    cases = report["cases"]
    expected = Counter(RELEASE_FIXTURES[release])
    actual = Counter(case["fixture"] for case in cases)
    if actual != expected:
        missing = ", ".join(sorted((expected - actual).elements())) or "none"
        unexpected = ", ".join(sorted((actual - expected).elements())) or "none"
        raise ValueError(f"{release} fixture list differs (missing: {missing}, unexpected or repeated: {unexpected})")

    failures = [case["fixture"] for case in cases if case["status"] != "match"]
    if failures:
        raise ValueError(f"{release} failed comparisons: {', '.join(failures)}")

    results = [case["result"] for case in cases]
    bounds = max(abs(delta) for result in results for delta in result["bounds_delta_mm"])
    volume = max(abs(result["volume_delta_mm3"]) for result in results)
    faces = sum(result["export"]["counts"]["faces"] == result["reference"]["counts"]["faces"] for result in results)
    edges = sum(result["export"]["counts"]["edges"] == result["reference"]["counts"]["edges"] for result in results)
    vertices = sum(result["export"]["counts"]["vertices"] == result["reference"]["counts"]["vertices"]
                   for result in results)
    area_deltas = [abs(result["surface_area_delta_percent"]) for result in results]
    if not all(math.isfinite(delta) for delta in area_deltas):
        raise ValueError(f"{release} report contains a non-finite surface area delta")
    distances = [result["surface_distance"]["max_percent_of_reference_diagonal"] for result in results]
    if not all(math.isfinite(distance) and distance >= 0 for distance in distances):
        raise ValueError(f"{release} report contains an invalid sampled surface distance")
    shell_matches = sum(result["shell_topology"]["passed"] for result in results)
    schema_checks = sum(result["export_schema"]["entities_checked"] > 0 for result in results)
    topology_matches = sum(result["brep_topology"]["isomorphic"] for result in results)
    unit_matches = sum(result["unit_comparison"]["passed"] for result in results)
    type_matches = sum(result["geometry_types"]["isomorphic"] for result in results)
    limits = {result["surface_distance"]["limit_percent_of_reference_diagonal"] for result in results}
    if len(limits) != 1:
        raise ValueError(f"{release} report used inconsistent surface-distance limits")
    limit, = limits
    total = len(expected)
    return "\n".join((
        f"### {release} STEP comparison",
        "",
        f"- Reviewed fixtures passing strict comparison: {len(cases)}/{total}",
        f"- Largest absolute bounding-box delta: {bounds:.6g} mm",
        f"- Largest absolute volume delta: {volume:.6g} mm³",
        f"- Matching face counts: {faces}/{total}",
        f"- Matching edge counts: {edges}/{total}",
        f"- Matching vertex counts: {vertices}/{total}",
        f"- Matching closed shells and edge incidence: {shell_matches}/{total}",
        f"- Generated AP214 STEP model checks passed: {schema_checks}/{total}",
        f"- Matching B-rep incidence graphs: {topology_matches}/{total}",
        f"- Matching STEP unit scales: {unit_matches}/{total}",
        f"- Matching STEP surface and curve types: {type_matches}/{total}",
        f"- Largest absolute relative surface area delta: {max(area_deltas):.6g}%",
        f"- Largest sampled symmetric Hausdorff distance: {max(distances):.6g}% of reference diagonal (limit {limit:g}%)",
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", choices=RELEASE_FIXTURES)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        print(summarize(json.loads(args.report.read_text()), args.release))
    except (KeyError, ValueError) as error:
        parser.exit(1, f"{error}\n")
