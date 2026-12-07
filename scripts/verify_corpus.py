"""Verify each immediate fixture directory containing model.SLDPRT and model.step."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

PAIR_VERIFIER = Path(__file__).resolve().with_name("verify_pair.py")


def verify_directory(root):
    cases = []
    totals = {"match": 0, "mismatch": 0, "error": 0}
    try:
        folders = sorted(path for path in root.iterdir() if path.is_dir())
        if not folders:
            raise ValueError("No fixture directories found")
    except (OSError, ValueError) as error:
        return 2, {"passed": False, "error": str(error), "totals": totals, "cases": cases}

    for folder in folders:
        run = subprocess.run(
            [sys.executable, PAIR_VERIFIER, folder / "model.SLDPRT", folder / "model.step"],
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
    status, report = verify_directory(parser.parse_args().root)
    print(json.dumps(report, indent=2))
    sys.exit(status)
