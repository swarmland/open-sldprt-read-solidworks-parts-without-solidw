"""Report project and pinned upstream exports against a published STEP pilot."""

import argparse
from collections import Counter
import hashlib
import json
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


def measure(engine, native, reference, *, multi_solid=False):
    with tempfile.TemporaryDirectory() as directory:
        exported = Path(directory) / "output.step"
        with native.open("rb") as source, exported.open("wb") as target:
            export = subprocess.run(ENGINES[engine], stdin=source, stdout=target, stderr=subprocess.PIPE,
                                    text=True, cwd=ROOT)
        if export.returncode:
            return {"status": "export-error", "exit_code": export.returncode, "error": export.stderr.strip()}
        try:
            compare = compare_multiple_steps if multi_solid else compare_steps
            result = compare(exported, reference)
        except (OSError, ValueError, RuntimeError) as error:
            return {"status": "comparison-error", "error": str(error).replace(str(exported), "exported STEP")}
        if "error" in result:
            return {"status": "comparison-error", "comparison": result}
        return {"status": "match" if result["passed"] else "mismatch", "comparison": result}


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


def verify(source, manifest, *, fetch=False):
    cases = []
    seen = set()
    unavailable = 0
    for case in manifest["pairs"]:
        identifier = case["id"]
        if identifier in seen:
            raise ValueError(f"Duplicate pilot case ID: {identifier}")
        seen.add(identifier)
        try:
            native = verified_asset(source, case["native"], fetch=fetch)
            reference = verified_asset(source, case["step"], fetch=fetch)
        except (OSError, ValueError) as error:
            if manifest["stage"] != "frozen":
                raise
            unavailable += 1
            results = {engine: {"status": "source-error", "error": str(error)} for engine in ENGINES}
        else:
            multi_solid = case.get("comparison") == "multi-solid"
            results = {engine: measure(engine, native, reference, multi_solid=multi_solid) for engine in ENGINES}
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
        report.update(sources=manifest["sources"], native_years=manifest["expected_native_years"],
                      target=manifest["target"], unavailable_sources=unavailable)
    else:
        report["source_revision"] = manifest["source"]["revision"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Checkout of the pinned public CAD repository")
    parser.add_argument("--manifest", type=Path, default=ROOT / "tests/real-world/pilot.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fetch-osf", action="store_true", help="Fetch missing versioned OSF assets")
    args = parser.parse_args()
    try:
        report = verify(args.source, load_manifest(args.manifest), fetch=args.fetch_osf)
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (OSError, KeyError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    if report.get("unavailable_sources"):
        parser.exit(2, "Some frozen CAD assets could not be verified. See the retained report.\n")
