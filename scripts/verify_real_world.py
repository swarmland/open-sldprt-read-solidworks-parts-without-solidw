"""Report project and pinned upstream exports against a published STEP pilot."""

import argparse
from collections import Counter
import hashlib
import json
import re
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import urlparse
from urllib.request import urlopen

if __package__:
    from .verify_multiple_solids import compare_multiple_steps
    from .verify_pair import ROOT, compare_steps
else:
    from verify_multiple_solids import compare_multiple_steps
    from verify_pair import ROOT, compare_steps


# The upstream invocation bypasses the project wrapper, its writer adaptations and fallbacks.
ENGINES = {
    "upstream": ["node", "-e",
                 'process.stdout.write(require("sldprt").toSTEP(require("node:fs").readFileSync(0)).text)'],
    "project": ["node", ROOT / "bin/open-sldprt.js", "-"],
}
EXTENDED_CHECKS = {"check_topology": True, "surface_distance_limit_percent": 0.05}


def verified_asset(source, asset, *, fetch=False):
    relative = Path(asset["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Expected a source-relative asset path: {relative}")
    path = source / relative
    if fetch and not path.exists() and asset.get("url"):
        url = asset["url"]
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "osf.io" or not parsed.path.startswith("/download/"):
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


def native_periodic_face_count(exported):
    with exported.open("rb") as step:
        header = step.read(512).split(b"ENDSEC;", 1)[0]
    decoded = re.search(rb"(?m)^FILE_DESCRIPTION\(\('Open SLDPRT decoded ([1-9][0-9]*) native periodic faces'\),", header)
    return int(decoded[1]) if decoded else 0


def measure(engine, native, reference, *, multi_solid=False, native_periodic=False, extended=False):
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
        evidence = {"native_periodic_faces": native_periodic_face_count(exported)} if native_periodic else {}
        try:
            compare = compare_multiple_steps if multi_solid else compare_steps
            result = compare(exported, reference, **(EXTENDED_CHECKS if extended else {}))
        except (OSError, ValueError, RuntimeError) as error:
            return {**evidence, "status": "comparison-error", "error": str(error).replace(str(exported), "exported STEP")}
        if "error" in result:
            return {**evidence, "status": "comparison-error", "comparison": result}
        return {**evidence, "status": "match" if result["passed"] else "mismatch", "comparison": result}


def load_manifest(path):
    manifest = json.loads(path.read_text())
    if "source_manifests" not in manifest:
        return manifest
    parts = [json.loads(verified_asset(path.parent, item).read_text()) for item in manifest["source_manifests"]]
    cases = [case for part in parts for case in part["pairs"]]
    releases = sorted({case["native_solidworks_year"] for case in cases})
    if len(cases) != manifest["expected_pairs"] or releases != manifest["expected_native_years"]:
        raise ValueError("Frozen cohort count or release coverage differs from its definition")
    if len({case["native"]["sha256"] for case in cases}) != len(cases):
        raise ValueError("Frozen cohort repeats a native asset")
    return {**manifest, "pairs": cases, "sources": [part["source"] for part in parts]}


def verify(source, manifest, *, fetch=False, extended=False):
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
                                native_periodic=frozen and engine == "project", extended=extended)
                for engine in ENGINES
            }
        cases.append({
            "fixture": identifier,
            "native_solidworks_year": case["native_solidworks_year"],
            "engines": results,
        })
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
    elif "sources" in manifest:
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
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Checkout of the pinned public CAD repository")
    parser.add_argument("--manifest", type=Path, default=ROOT / "tests/real-world/pilot.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fetch-osf", action="store_true", help="Fetch missing versioned OSF assets")
    scoring = parser.add_mutually_exclusive_group()
    scoring.add_argument("--require-target", action="store_true", help="Fail if the frozen cohort falls below its target")
    scoring.add_argument("--check-extended", action="store_true",
                         help="Report exact B-Rep topology and 0.05%% sampled boundary distance")
    args = parser.parse_args()
    try:
        report = verify(args.source, load_manifest(args.manifest), fetch=args.fetch_osf,
                        extended=args.check_extended)
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (OSError, KeyError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    if report.get("unavailable_sources"):
        parser.exit(2, "Some frozen CAD assets could not be verified. See the retained report.\n")
    if args.require_target and not report.get("milestone_passed"):
        parser.exit(1, "The frozen cohort falls below its target. See the retained report.\n")
