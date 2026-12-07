"""Verify each immediate fixture directory containing model.SLDPRT and model.step."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

PAIR_VERIFIER = Path(__file__).resolve().with_name("verify_pair.py")


def verify_directory(root, *, check_surface_area=False, check_vertices=False, check_surface_distance=False,
                     check_shells=False, check_export_schema=False, check_topology=False, check_units=False,
                     check_geometry_types=False, surface_distance_limit_percent=None):
    cases = []
    totals = {"match": 0, "mismatch": 0, "error": 0}
    try:
        folders = sorted(path for path in root.iterdir() if path.is_dir())
        if not folders:
            raise ValueError("No fixture directories found")
    except (OSError, ValueError) as error:
        return 2, {"passed": False, "error": str(error), "totals": totals, "cases": cases}

    options = ["--check-surface-area"] if check_surface_area else []
    if check_vertices:
        options.append("--check-vertices")
    if check_surface_distance:
        options.append("--check-surface-distance")
    if check_shells:
        options.append("--check-shells")
    if check_export_schema:
        options.append("--check-export-schema")
    if check_topology:
        options.append("--check-topology")
    if check_units:
        options.append("--check-units")
    if check_geometry_types:
        options.append("--check-geometry-types")
    if surface_distance_limit_percent is not None:
        options.append(f"--surface-distance-limit-percent={surface_distance_limit_percent}")
    for folder in folders:
        run = subprocess.run(
            [sys.executable, PAIR_VERIFIER, *options, folder / "model.SLDPRT", folder / "model.step"],
            stdout=subprocess.PIPE, text=True,
        )
        try:
            result = json.loads(run.stdout)
            state = {0: "match", 1: "mismatch", 2: "error"}[run.returncode]
        except (ValueError, KeyError):
            state = "error"
            result = {"passed": False, "error": f"Verifier exited {run.returncode} without a valid result"}
        totals[state] += 1
        cases.append({"fixture": folder.name, "status": state, "result": result})

    status = 2 if totals["error"] else 1 if totals["mismatch"] else 0
    return status, {"passed": status == 0, "totals": totals, "cases": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-surface-area", action="store_true",
                        help="Require surface area within 0.5% of each reference")
    parser.add_argument("--check-vertices", action="store_true", help="Require exact unique STEP vertex counts")
    parser.add_argument("--check-surface-distance", action="store_true",
                        help="Require sampled symmetric Hausdorff distance within 0.1% of the reference diagonal")
    parser.add_argument("--check-shells", action="store_true", help="Require matching closed oriented STEP shells")
    parser.add_argument("--check-export-schema", action="store_true",
                        help="Check each generated AP214 STEP header and model diagnostics")
    parser.add_argument("--check-topology", action="store_true", help="Require an exact typed STEP B-rep incidence match")
    parser.add_argument("--check-units", action="store_true", help="Require the same effective STEP unit scales")
    parser.add_argument("--check-geometry-types", action="store_true",
                        help="Require matching surface and curve types in the STEP B-rep correspondence")
    parser.add_argument("--surface-distance-limit-percent", type=float,
                        help="Enable a sampled symmetric Hausdorff limit as a percentage of each reference diagonal")
    args = parser.parse_args()
    status, report = verify_directory(args.root, check_surface_area=args.check_surface_area,
                                      check_vertices=args.check_vertices, check_surface_distance=args.check_surface_distance,
                                      check_shells=args.check_shells, check_export_schema=args.check_export_schema,
                                      check_topology=args.check_topology, check_units=args.check_units,
                                      check_geometry_types=args.check_geometry_types,
                                      surface_distance_limit_percent=args.surface_distance_limit_percent)
    print(json.dumps(report, indent=2))
    sys.exit(status)
