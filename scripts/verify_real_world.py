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

if __package__:
    from .shell_checks import shell_summaries_match
    from .verify_multiple_solids import compare_multiple_steps
    from .verify_pair import ROOT, compare_steps
else:
    from shell_checks import shell_summaries_match
    from verify_multiple_solids import compare_multiple_steps
    from verify_pair import ROOT, compare_steps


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


def measure(engine, native, reference, *, multi_solid=False, native_periodic=False, extended=False, typed=False):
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
        return {**evidence, "status": "match" if result["passed"] else "mismatch", "comparison": result}


def extended_bodies(result):
    if result.get("scope") != "multi-solid":
        return [result]
    count = result["reference_solid_count"]
    rows = result["extended_comparisons"]
    if (count <= 0 or result["export_solid_count"] != count or len(rows) != count
            or result["unmatched_export"] != [] or result["unmatched_reference"] != []):
        return []
    pairing = [{"export": row["export"], "reference": row["reference"]} for row in rows]
    indices = set(range(1, count + 1))
    if pairing != result["matched"] or any({pair[side] for pair in pairing} != indices
                                           for side in ("export", "reference")):
        return []
    legacy = result["comparisons"]
    if any(row["export"] not in indices or row["reference"] not in indices for row in legacy):
        return []
    legacy_matches = {(row["export"], row["reference"]) for row in legacy if row["comparison"]["passed"] is True}
    if any((row["export"], row["reference"]) not in legacy_matches for row in pairing):
        return []
    return [row["comparison"] for row in rows]


def passes_extended_body(body, require_geometry_types):
    if "error" in body:
        return False
    graph = body["brep_topology"]
    shell = body["shell_topology"]
    if (graph["isomorphic"] is not True or graph["export_node_counts"] != graph["reference_node_counts"]
            or shell["passed"] is not True or not shell_summaries_match(shell["export"], shell["reference"])):
        return False
    if require_geometry_types or "geometry_types" in body:
        types = body["geometry_types"]
        if types["isomorphic"] is not True or types["export"] != types["reference"]:
            return False
    distance = body["surface_distance"]
    bounds = body["reference"]["bounds_mm"]
    if len(bounds) != 6:
        return False
    diagonal = math.dist(bounds[:3], bounds[3:])
    limit_percent = EXTENDED_CHECKS["surface_distance_limit_percent"]
    limit = diagonal * (limit_percent / 100)
    directions = (distance["export_to_reference_mm"], distance["reference_to_export_mm"])
    return (math.isfinite(diagonal) and diagonal > 0
            and distance["limit_percent_of_reference_diagonal"] == limit_percent
            and math.isclose(distance["limit_mm"], limit, rel_tol=1e-12)
            and all(math.isfinite(value) and 0 <= value <= limit for value in directions)
            and distance["max_mm"] == max(directions))


def passes_topology_and_distance(result, *, require_geometry_types=False):
    try:
        if "error" in result:
            return False
        bodies = extended_bodies(result)
        return bool(bodies) and all(passes_extended_body(body, require_geometry_types) for body in bodies)
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        return False


def case_identity(case):
    return {
        "fixture": case["id"],
        "native_solidworks_year": case["native_solidworks_year"],
        "source_sha256": {role: case[role]["sha256"] for role in ("native", "step")},
    }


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


def passes_extended_target(report, expected=None, *, manifest, typed_cases=()):
    try:
        target = report["extended_target"]
        if report.get("unavailable_sources", 0) or report["extended_checks"] != EXTENDED_CHECKS:
            return False
        required = target["matches"]
        if (target["surface_distance_limit_percent"] != EXTENDED_CHECKS["surface_distance_limit_percent"]
                or (expected is not None and required != expected)):
            return False
        rows = report["cases"]
        by_id = {row["fixture"]: row for row in rows}
        if not len(by_id) == len(rows) == report["total"] == required or required <= 0:
            return False
        declared_typed = set(report.get("typed_cases", []))
        if not set(typed_cases) <= declared_typed <= by_id.keys():
            return False
        pinned = {case["id"]: case for case in manifest["pairs"]}
        if (len(pinned) != len(manifest["pairs"]) or pinned.keys() != by_id.keys()
                or target != manifest["extended_target"]):
            return False
        for fixture, case in pinned.items():
            row = by_id[fixture]
            if any(row[key] != value for key, value in case_identity(case).items()):
                return False
            comparison = row["engines"]["project"]["comparison"]
            is_multi = comparison.get("scope") == "multi-solid"
            if is_multi != (case.get("comparison") == "multi-solid"):
                return False
            if "published_solids" in case:
                count = case["published_solids"]
                if row.get("published_solids") != count or comparison["reference_solid_count"] != count:
                    return False
        for fixture, row in by_id.items():
            project = row["engines"]["project"]
            if (project["status"] not in ("match", "mismatch")
                    or project["topology_distance_passed"] is not True
                    or not passes_topology_and_distance(project["comparison"],
                                                       require_geometry_types=fixture in declared_typed)):
                return False
        return True
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        return False


def verify(source, manifest, *, fetch=False, extended=False, typed_cases=()):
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
                                typed=identifier in typed_cases)
                for engine in ENGINES
            }
        if extended:
            for result in results.values():
                result["topology_distance_passed"] = passes_topology_and_distance(
                    result.get("comparison", {}), require_geometry_types=identifier in typed_cases)
        row = {"fixture": identifier, "native_solidworks_year": case["native_solidworks_year"], "engines": results}
        if frozen:
            row.update(case_identity(case))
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
            report["extended_target_passed"] = passes_extended_target(report, manifest=manifest, typed_cases=typed_cases)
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
    args = parser.parse_args()
    required_cases = set(args.require_extended_case) | set(args.require_typed_case)
    if args.require_extended_target is not None and args.require_extended_target < 1:
        parser.error("--require-extended-target requires a positive pair count")
    if (required_cases or args.require_extended_target is not None) and not args.check_extended:
        parser.error("Extended case and target gates require --check-extended")
    try:
        manifest = load_manifest(args.manifest)
        report = verify(args.source, manifest, fetch=args.fetch_public,
                        extended=args.check_extended, typed_cases=args.require_typed_case)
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
    if required is not None and not passes_extended_target(
            report, expected=required, manifest=manifest, typed_cases=args.require_typed_case):
        matches = report["topology_distance_matches"]["project"]
        parser.exit(1, f"Extended cohort target failed: {matches}/{report['total']} cases passed, {required} required.\n")
