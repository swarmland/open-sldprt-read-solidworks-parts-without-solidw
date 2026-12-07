"""Strict model-space comparisons for single STEP roots with multiple solid children."""

from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

if __package__:
    from .verify_pair import LENGTH_TOL_MM, compare_solids, component_kind, components, read_step_root
else:
    from verify_pair import LENGTH_TOL_MM, compare_solids, component_kind, components, read_step_root


def read_solids(path):
    solids = list(components(read_step_root(path)))
    if not solids or any(component_kind(shape) != "solid" for shape in solids):
        raise ValueError(f"Expected only solid components in {path}")
    return solids


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    return box.Get()


def compare_multiple_steps(exported, reference, **checks):
    actual = read_solids(exported)
    expected = read_solids(reference)
    actual_bounds = [bounds(shape) for shape in actual]
    expected_bounds = [bounds(shape) for shape in expected]
    candidates = [[] for _ in actual]
    comparisons = []
    for export_index, export_bounds in enumerate(actual_bounds):
        for reference_index, reference_bounds in enumerate(expected_bounds):
            if any(abs(a - b) > LENGTH_TOL_MM for a, b in zip(export_bounds, reference_bounds, strict=True)):
                continue
            result = compare_solids(actual[export_index], expected[reference_index])
            comparisons.append({"export": export_index + 1, "reference": reference_index + 1, "comparison": result})
            if result["passed"]:
                candidates[export_index].append(reference_index)

    # Equal bounds alone do not resolve duplicate candidates. Find a one-to-one matching.
    owners = {}

    def assign(export_index, visited):
        for reference_index in candidates[export_index]:
            if reference_index in visited:
                continue
            visited.add(reference_index)
            owner = owners.get(reference_index)
            if owner is None or assign(owner, visited):
                owners[reference_index] = export_index
                return True
        return False

    for export_index in range(len(actual)):
        assign(export_index, set())
    matched_export = set(owners.values())
    report = {
        "passed": len(owners) == len(actual) == len(expected),
        "scope": "multi-solid",
        "export_solid_count": len(actual),
        "reference_solid_count": len(expected),
        "matched": [{"export": export_index + 1, "reference": reference_index + 1}
                    for reference_index, export_index in sorted(owners.items())],
        "unmatched_export": [i + 1 for i in range(len(actual)) if i not in matched_export],
        "unmatched_reference": [i + 1 for i in range(len(expected)) if i not in owners],
        "comparisons": comparisons,
    }
    if checks:
        # Keep the physical pairing independent of the additional checks.
        extended = [
            {**pair, "comparison": compare_solids(
                actual[pair["export"] - 1], expected[pair["reference"] - 1], **checks,
            )}
            for pair in report["matched"]
        ]
        report["extended_comparisons"] = extended
        report["passed"] = report["passed"] and all(row["comparison"]["passed"] for row in extended)
        comparisons = comparisons + extended
    if not report["passed"] and any("error" in row["comparison"] for row in comparisons):
        report["error"] = "One or more solid pairs could not be evaluated"
    return report
