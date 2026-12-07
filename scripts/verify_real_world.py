"""Report project and pinned upstream exports against a published STEP pilot."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

if __package__:
    from .verify_pair import ROOT, compare_steps
else:
    from verify_pair import ROOT, compare_steps


# The upstream invocation bypasses the project wrapper, its writer adaptations and fallbacks.
ENGINES = {
    "upstream": ["node", "-e",
                 'process.stdout.write(require("sldprt").toSTEP(require("node:fs").readFileSync(0)).text)'],
    "project": ["node", ROOT / "bin/open-sldprt.js", "-"],
}


def verified_asset(source, asset):
    relative = Path(asset["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Expected a source-relative asset path: {relative}")
    path = source / relative
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != asset["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {relative}: {digest}")
    return path


def measure(engine, native, reference):
    with tempfile.TemporaryDirectory() as directory:
        exported = Path(directory) / "output.step"
        with native.open("rb") as source, exported.open("wb") as target:
            export = subprocess.run(ENGINES[engine], stdin=source, stdout=target, stderr=subprocess.PIPE,
                                    text=True, cwd=ROOT)
        if export.returncode:
            return {"status": "export-error", "exit_code": export.returncode, "error": export.stderr.strip()}
        try:
            result = compare_steps(exported, reference)
        except (OSError, ValueError, RuntimeError) as error:
            return {"status": "comparison-error", "error": str(error).replace(str(exported), "exported STEP")}
        if "error" in result:
            return {"status": "comparison-error", "comparison": result}
        return {"status": "match" if result["passed"] else "mismatch", "comparison": result}


def verify(source, manifest):
    cases = []
    seen = set()
    for case in manifest["pairs"]:
        identifier = case["id"]
        if identifier in seen:
            raise ValueError(f"Duplicate pilot case ID: {identifier}")
        seen.add(identifier)
        native = verified_asset(source, case["native"])
        reference = verified_asset(source, case["step"])
        cases.append({
            "fixture": identifier,
            "native_solidworks_year": case["native_solidworks_year"],
            "engines": {engine: measure(engine, native, reference) for engine in ENGINES},
        })
    if not cases:
        raise ValueError("Expected at least one admitted pilot case")
    lock = json.loads((ROOT / "package-lock.json").read_text())
    return {
        "stage": manifest["stage"],
        "source_revision": manifest["source"]["revision"],
        "upstream_package": lock["packages"]["node_modules/sldprt"]["resolved"],
        "total": len(cases),
        "counts": {engine: dict(sorted(Counter(case["engines"][engine]["status"] for case in cases).items()))
                   for engine in ENGINES},
        "cases": cases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Checkout of the pinned public CAD repository")
    parser.add_argument("--manifest", type=Path, default=ROOT / "tests/real-world/pilot.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.source, json.loads(args.manifest.read_text()))
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (OSError, KeyError, ValueError) as error:
        parser.exit(2, f"{error}\n")
