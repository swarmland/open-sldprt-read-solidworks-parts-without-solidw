"""Report project and pinned upstream exports against a published STEP pilot."""

import argparse
from collections import Counter
import hashlib
import json
import math
import re
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import unquote, urlparse
from urllib.request import urlopen

from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

if __package__:
    from .verify_multiple_solids import compare_multiple_steps
    from .verify_pair import ROOT, compare_steps, load_step
else:
    from verify_multiple_solids import compare_multiple_steps
    from verify_pair import ROOT, compare_steps, load_step


# The upstream invocation bypasses the project wrapper, its writer adaptations and fallbacks.
ENGINES = {
    "upstream": ["node", "-e",
                 'process.stdout.write(require("sldprt").toSTEP(require("node:fs").readFileSync(0)).text)'],
    "project": ["node", ROOT / "bin/open-sldprt.js", "-"],
}
EXTENDED_CHECKS = {"check_topology": True, "check_shells": True, "surface_distance_limit_percent": 0.05}


def pinned_public_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False
    if parsed.netloc == "osf.io":
        return (not parsed.fragment and re.fullmatch(r"/download/[A-Za-z0-9]+/", parsed.path) is not None
                and re.fullmatch(r"revision=[1-9][0-9]*", parsed.query) is not None)
    if parsed.netloc != "raw.githubusercontent.com" or parsed.query or parsed.fragment:
        return False
    path = unquote(parsed.path)
    if ".." in Path(path).parts:
        return False
    return re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/[0-9a-f]{40}/.+", path) is not None


def verified_asset(source, asset, *, fetch=False):
    relative = Path(asset["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Expected a source-relative asset path: {relative}")
    path = source / relative
    if fetch and not path.exists() and asset.get("url"):
        url = asset["url"]
        if not pinned_public_url(url):
            raise ValueError(f"Unexpected CAD asset URL for {relative}")
        for attempt in range(3):
            try:
                with urlopen(url, timeout=30) as response:
                    raw = response.read()
                break
            except OSError:
                if attempt == 2:
                    raise
        digest = hashlib.sha256(raw).hexdigest()
        if digest != asset["sha256"]:
            raise ValueError(f"Published SHA-256 mismatch for {relative}: {digest}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != asset["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {relative}: {digest}")
    return path


def native_decode_evidence(exported):
    with exported.open("rb") as step:
        header = step.read(512).split(b"ENDSEC;", 1)[0]
    marker = re.search(rb"(?m)^FILE_DESCRIPTION\(\('Open SLDPRT ([^']*)'\),", header)
    evidence = {"native_periodic_faces": 0}
    if not marker:
        return evidence
    patterns = {
        "native_periodic_faces": rb"decoded ([1-9][0-9]*) native periodic faces",
        "native_intersection_rings": rb"decoded ([1-9][0-9]*) native torus-cylinder intersection rings",
        "native_ruled_sweeps": rb"decoded ([1-9][0-9]*) native ruled sweeps",
        "native_bounded_patches": rb"retained ([1-9][0-9]*) native bounded patches",
        "native_analytic_trim_charts": rb"retained ([1-9][0-9]*) native analytic trim charts",
        "native_spherical_trims": rb"reframed ([1-9][0-9]*) native spherical trims",
    }
    for name, pattern in patterns.items():
        count = re.search(pattern, marker[1])
        if count:
            evidence[name] = int(count[1])
    return evidence


def adaptive_volume(exported, reference):
    export_shape = load_step(exported)
    reference_shape = load_step(reference)
    samples = []
    for epsilon in (1e-5, 1e-7, 1e-9):
        export_properties = GProp_GProps()
        reference_properties = GProp_GProps()
        export_error = BRepGProp.VolumeProperties_s(export_shape, export_properties, epsilon, True)
        reference_error = BRepGProp.VolumeProperties_s(reference_shape, reference_properties, epsilon, True)
        export_volume = export_properties.Mass()
        reference_volume = reference_properties.Mass()
        delta = export_volume - reference_volume
        if not all(map(math.isfinite, (export_volume, reference_volume, delta, export_error, reference_error))):
            raise ValueError("Non-finite adaptive volume measurement")
        samples.append({
            "relative_epsilon": epsilon,
            "export_mm3": export_volume,
            "reference_mm3": reference_volume,
            "delta_mm3": delta,
            "export_relative_error_estimate": export_error,
            "reference_relative_error_estimate": reference_error,
        })
    return {"samples": samples}


def measure(engine, native, reference, *, multi_solid=False, native_periodic=False, extended=False, typed=False,
            report_adaptive_volume=False):
    command = ENGINES[engine]
    if native_periodic:
        command = [*command[:-1], "--native-periodic-rings", command[-1]]
    with tempfile.TemporaryDirectory() as directory:
        exported = Path(directory) / "output.step"
        with native.open("rb") as source, exported.open("wb") as target:
            export = subprocess.run(command, stdin=source, stdout=target, stderr=subprocess.PIPE,
                                    text=True, cwd=ROOT)
        if export.returncode:
            return {"status": "export-error", "exit_code": export.returncode, "error": export.stderr.strip()}
        evidence = native_decode_evidence(exported) if native_periodic else {}
        try:
            compare = compare_multiple_steps if multi_solid else compare_steps
            checks = dict(EXTENDED_CHECKS) if extended else {}
            if typed:
                checks["check_geometry_types"] = True
            result = compare(exported, reference, **checks)
        except (OSError, ValueError, RuntimeError) as error:
            return {**evidence, "status": "comparison-error", "error": str(error).replace(str(exported), "exported STEP")}
        if "error" in result:
            return {**evidence, "status": "comparison-error", "comparison": result}
        if (report_adaptive_volume and engine == "project" and extended and not multi_solid
                and passes_topology_and_distance(result)
                and abs(result["volume_delta_mm3"]) > result["tolerances"]["volume_mm3"]):
            try:
                evidence["adaptive_volume"] = adaptive_volume(exported, reference)
            except (OSError, ValueError, RuntimeError) as error:
                evidence["adaptive_volume"] = {"error": str(error).replace(str(exported), "exported STEP")}
        return {**evidence, "status": "match" if result["passed"] else "mismatch", "comparison": result}


def passes_topology_and_distance(result):
    if "error" in result:
        return False
    if result.get("scope") == "multi-solid":
        if result["unmatched_export"] or result["unmatched_reference"]:
            return False
        bodies = [row["comparison"] for row in result.get("extended_comparisons", [])]
    else:
        bodies = [result]
    return bool(bodies) and all(
        body.get("brep_topology", {}).get("isomorphic")
        and body.get("shell_topology", {}).get("passed")
        and body.get("geometry_types", {"isomorphic": True})["isomorphic"]
        and body["surface_distance"]["max_mm"] <= body["surface_distance"]["limit_mm"]
        for body in bodies
    )


def load_manifest(path):
    manifest = json.loads(path.read_text())
    if "source_manifests" not in manifest:
        return manifest
    parts = [json.loads(verified_asset(path.parent, item).read_text()) for item in manifest["source_manifests"]]
    cases = [case for part in parts for case in part["pairs"]]
    releases = sorted({case["native_solidworks_year"] for case in cases})
    if len(cases) != manifest["expected_pairs"] or releases != manifest["expected_native_years"]:
        raise ValueError("Frozen cohort count or release coverage differs from its definition")
    for kind in ("native", "step"):
        if len({case[kind]["sha256"] for case in cases}) != len(cases):
            raise ValueError(f"Frozen cohort repeats a {kind} asset")
    return {**manifest, "pairs": cases, "sources": [part["source"] for part in parts]}


def passes_extended_target(report, expected=None):
    target = report.get("extended_target")
    if not target or report.get("unavailable_sources", 0):
        return False
    limit = report.get("extended_checks", {}).get("surface_distance_limit_percent")
    required = target["matches"]
    if expected is not None and required != expected:
        return False
    rows = report["cases"]
    return (limit == target["surface_distance_limit_percent"]
            and len(rows) == report["total"] == required
            and all(row["engines"]["project"]["topology_distance_passed"] for row in rows))


def verify(source, manifest, *, fetch=False, extended=False, typed_cases=(), report_adaptive_volume=False):
    cases = []
    seen = set()
    unavailable = 0
    frozen = manifest["stage"] == "frozen"
    for case in manifest["pairs"]:
        identifier = case["id"]
        if identifier in seen:
            raise ValueError(f"Duplicate pilot case ID: {identifier}")
        seen.add(identifier)
        try:
            native = verified_asset(source, case["native"], fetch=fetch)
            reference = verified_asset(source, case["step"], fetch=fetch)
        except (OSError, ValueError) as error:
            if not frozen:
                raise
            unavailable += 1
            results = {engine: {"status": "source-error", "error": str(error)} for engine in ENGINES}
        else:
            multi_solid = case.get("comparison") == "multi-solid"
            results = {
                engine: measure(engine, native, reference, multi_solid=multi_solid,
                                native_periodic=frozen and engine == "project", extended=extended,
                                typed=identifier in typed_cases, report_adaptive_volume=report_adaptive_volume)
                for engine in ENGINES
            }
        if extended:
            for result in results.values():
                result["topology_distance_passed"] = passes_topology_and_distance(result.get("comparison", {}))
        row = {"fixture": identifier, "native_solidworks_year": case["native_solidworks_year"], "engines": results}
        if "published_solids" in case:
            row["published_solids"] = case["published_solids"]
        cases.append(row)
    if not cases:
        raise ValueError("Expected at least one admitted pilot case")
    lock = json.loads((ROOT / "package-lock.json").read_text())
    report = {
        "stage": manifest["stage"],
        "upstream_package": lock["packages"]["node_modules/sldprt"]["resolved"],
        "total": len(cases),
        "counts": {engine: dict(sorted(Counter(case["engines"][engine]["status"] for case in cases).items()))
                   for engine in ENGINES},
        "cases": cases,
    }
    if "sources" in manifest:
        report.update(sources=manifest["sources"], native_years=manifest["expected_native_years"])
    else:
        report["source_revision"] = manifest["source"]["revision"]

    if extended:
        if "sources" in manifest:
            report["unavailable_sources"] = unavailable
        report["extended_checks"] = EXTENDED_CHECKS
        if "extended_target" in manifest:
            report["extended_target"] = manifest["extended_target"]
        if typed_cases:
            report["typed_cases"] = sorted(typed_cases)
        report["topology_distance_matches"] = {
            engine: sum(case["engines"][engine]["topology_distance_passed"] for case in cases)
            for engine in ENGINES
        }
        if "extended_target" in manifest:
            report["extended_target_passed"] = passes_extended_target(report)
    elif "target" in manifest:
        recoveries = [
            case["fixture"] for case in cases
            if case["engines"]["upstream"]["status"] != "match"
            and case["engines"]["project"]["status"] == "match"
            and case["engines"]["project"].get("native_periodic_faces", 0) > 0
        ]
        target = manifest["target"]
        passed = (unavailable == 0 and report["counts"]["project"].get("match", 0) >= target["matches"]
                  and len(recoveries) >= target["project_decoding_recoveries"])
        report.update(target=target, unavailable_sources=unavailable,
                      native_decoding_recoveries=recoveries, milestone_passed=passed)
    elif "sources" in manifest:
        report["unavailable_sources"] = unavailable
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Checkout of the pinned public CAD repository")
    parser.add_argument("--manifest", type=Path, default=ROOT / "tests/real-world/pilot.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fetch-public", "--fetch-osf", action="store_true",
                        help="Fetch missing revision-pinned public CAD assets")
    scoring = parser.add_mutually_exclusive_group()
    scoring.add_argument("--require-target", action="store_true", help="Fail if the frozen cohort falls below its target")
    scoring.add_argument("--check-extended", action="store_true",
                         help="Report exact B-Rep topology and 0.05%% sampled boundary distance")
    parser.add_argument("--require-extended-case", action="append", default=[], metavar="ID",
                        help="Require exact topology, closed shells and sampled distance for this extended case")
    parser.add_argument("--require-typed-case", action="append", default=[], metavar="ID",
                        help="Also require exact geometry classes for this extended case")
    parser.add_argument("--require-extended-target", type=int, metavar="PAIRS",
                        help="Require this many frozen pairs to meet the manifest's exact topology and distance target")
    parser.add_argument("--report-adaptive-volume", action="store_true",
                        help="Report adaptive volume measurements for single-solid project exports with legacy volume failures")
    args = parser.parse_args()
    required_cases = set(args.require_extended_case) | set(args.require_typed_case)
    if args.require_extended_target is not None and args.require_extended_target < 1:
        parser.error("--require-extended-target requires a positive pair count")
    if (required_cases or args.require_extended_target is not None or args.report_adaptive_volume) and not args.check_extended:
        parser.error("Extended gates and adaptive volume reporting require --check-extended")
    try:
        report = verify(args.source, load_manifest(args.manifest), fetch=args.fetch_public,
                        extended=args.check_extended, typed_cases=args.require_typed_case,
                        report_adaptive_volume=args.report_adaptive_volume)
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (OSError, KeyError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    if report.get("unavailable_sources"):
        parser.exit(2, "Some frozen CAD assets could not be verified. See the retained report.\n")
    if args.require_target and not report.get("milestone_passed"):
        parser.exit(1, "The frozen cohort falls below its target. See the retained report.\n")
    if required_cases:
        passed = {case["fixture"] for case in report["cases"] if case["engines"]["project"]["topology_distance_passed"]}
        failed = sorted(required_cases - passed)
        if failed:
            parser.exit(1, f"Extended topology or distance failed: {', '.join(failed)}\n")
    required = args.require_extended_target
    if required is not None and not passes_extended_target(report, expected=required):
        matches = report["topology_distance_matches"]["project"]
        parser.exit(1, f"Extended cohort target failed: {matches}/{report['total']} cases passed, {required} required.\n")
