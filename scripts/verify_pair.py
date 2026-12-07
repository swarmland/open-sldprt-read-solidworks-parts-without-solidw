"""Compare a native SLDPRT export with a one-solid STEP reference in millimetres."""
from collections import Counter
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from OCP.BRep import BRep_Tool
from OCP.TopoDS import TopoDS, TopoDS_Iterator
from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.gp import gp_Pnt
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_COMPOUND, TopAbs_COMPSOLID, TopAbs_EDGE, TopAbs_FACE, TopAbs_SHELL, TopAbs_SOLID, TopAbs_VERTEX
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedMapOfShape

if __package__:
    from .shell_checks import compare_shells
    from .step_schema import validate_export_envelope, validate_export_model
    from .step_units import read_units
    from .surface_distance import SURFACE_DISTANCE_TOL_PERCENT, compare_boundaries
    from .topology_graph import compare_geometry_types, compare_topology, curve_type, surface_type
else:
    from shell_checks import compare_shells
    from step_schema import validate_export_envelope, validate_export_model
    from step_units import read_units
    from surface_distance import SURFACE_DISTANCE_TOL_PERCENT, compare_boundaries
    from topology_graph import compare_geometry_types, compare_topology, curve_type, surface_type

ROOT = Path(__file__).resolve().parents[1]
LENGTH_TOL_MM = 1e-6
VOLUME_TOL_MM3 = 1e-6
SURFACE_AREA_TOL_PERCENT = 0.5


def components(container):
    pending = [container]
    while pending:
        shape = pending.pop()
        if shape.ShapeType() in (TopAbs_COMPOUND, TopAbs_COMPSOLID):
            children = TopoDS_Iterator(shape)
            if not children.More():
                yield shape
            while children.More():
                pending.append(children.Value())
                children.Next()
        else:
            yield shape


def component_kind(shape):
    return shape.ShapeType().name.removeprefix("TopAbs_").lower()


def component_inventory(container):
    counts = Counter(component_kind(shape) for shape in components(container))
    return ", ".join(f"{kind}={counts[kind]}" for kind in sorted(counts))


def read_step_model(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f"Unable to read STEP file {path}")
    return reader


def transfer_step_root(reader, path):
    reader.SetSystemLengthUnit(1.0)
    if reader.NbRootsForTransfer() != 1 or reader.TransferRoots() != 1:
        raise ValueError(f"Expected one transferable root in {path}")
    shape = reader.OneShape()
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError(f"Invalid shape in {path}")
    return shape


def read_step_root(path, *, reader=None):
    if reader is None:
        reader = read_step_model(path)
    return transfer_step_root(reader, path)


def load_wireframe_reference(path, *, reader=None):
    solid = None
    omitted = Counter()
    for component in components(read_step_root(path, reader=reader)):
        kind = component_kind(component)
        if kind in ("edge", "wire", "vertex"):
            omitted[kind] += 1
        elif kind == "solid" and solid is None:
            solid = component
        else:
            raise ValueError(f"Unexpected {kind} in {path}, expected one solid with optional wireframe")
    if solid is None:
        raise ValueError(f"Missing solid in {path}")
    return solid, dict(omitted)


def single_solid(shape, path):
    while shape.ShapeType() in (TopAbs_COMPOUND, TopAbs_COMPSOLID):
        children = TopoDS_Iterator(shape)  # Compose parent location and orientation.
        if not children.More():
            raise ValueError(f"Empty container in {path}")
        child = children.Value()
        children.Next()
        if children.More():
            raise ValueError(f"Expected one solid without sibling geometry in {path} ({component_inventory(shape)})")
        shape = child
    if shape.ShapeType() != TopAbs_SOLID:
        raise ValueError(f"Expected a solid in {path}")
    return shape


def load_step(path, *, reader=None):
    return single_solid(read_step_root(path, reader=reader), path)


def volume(shape):
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    return properties.Mass()


def surface_area(shape):
    properties = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, properties, Eps=1e-7, SkipShared=True)
    area = properties.Mass()
    if not math.isfinite(area) or area <= 0:
        raise ValueError("Expected a finite, positive solid surface area")
    return area


def properties(shape, *, check_vertices=False):
    counts = {}
    kinds = [("solids", TopAbs_SOLID), ("faces", TopAbs_FACE), ("edges", TopAbs_EDGE)]
    if check_vertices:
        kinds.append(("vertices", TopAbs_VERTEX))
    for name, kind in kinds:
        entities = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape, kind, entities)
        counts[name] = entities.Extent()
    if counts["solids"] != 1:
        raise ValueError("Expected exactly one solid")
    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, bounds, False, False)
    return {"bounds_mm": bounds.Get(), "volume_mm3": volume(shape), "counts": counts}


def face_types(shape):
    faces = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_FACE, faces)
    counts = Counter()
    for index in range(1, faces.Extent() + 1):
        face = TopoDS.Face_s(faces.FindKey(index))
        kind = surface_type(face)
        counts[kind] += 1
    return dict(counts)


def edge_types(shape):
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_EDGE, edges)
    counts = {}
    for index in range(1, edges.Extent() + 1):
        edge = TopoDS.Edge_s(edges.FindKey(index))
        kind = curve_type(edge)
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def difference_volume(source, other):
    operation = BRepAlgoAPI_Cut(source, other)
    if not operation.IsDone():
        raise ValueError("Boolean difference failed")
    result = operation.Shape()
    if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise ValueError("Invalid Boolean difference")
    raw_volume = volume(result)
    solids = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(result, TopAbs_SOLID, solids)
    for index in range(1, solids.Extent() + 1):
        component = solids.FindKey(index)
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(component, props)
        if props.Mass() <= VOLUME_TOL_MM3:
            continue
        point = props.CentreOfMass().Coord()
        witness, = material_probes((component, other), [point])
        clearances = witness.get("shell_clearance_mm")
        if clearances is None:
            continue
        # A ball about the witness fits inside both solids. Discount the largest
        # stored topology tolerance before using it to contradict the subtraction.
        uncertainty = max(LENGTH_TOL_MM, *(BRep_Tool.MaxTolerance_s(shape, kind)
                          for shape in (component, other) for kind in (TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX)))
        radius = min(clearances.values()) - uncertainty
        if radius > 0 and 4 * math.pi * radius**3 / 3 > VOLUME_TOL_MM3:
            raise ValueError(f"Cut retained subtracted material at {point} mm; result and tool shell "
                             f"clearances {clearances['export']:.9g} and {clearances['reference']:.9g} mm; "
                             f"raw cut volume {raw_volume:.12g} mm3")
    return raw_volume


def material_probes(shapes, coordinates):
    classifiers = [BRepClass3d_SolidClassifier(shape) for shape in shapes]
    shells = []
    for shape in shapes:
        mapped = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape, TopAbs_SHELL, mapped)
        shells.append([mapped.FindKey(i) for i in range(1, mapped.Extent() + 1)])
    results = []
    for xyz in coordinates:
        if len(xyz) != 3 or not all(math.isfinite(v) for v in xyz):
            raise ValueError("Expected three finite coordinates per material probe")
        point = gp_Pnt(*xyz)
        row = {"point_mm": xyz}
        for side, classifier in zip(("export", "reference"), classifiers, strict=True):
            classifier.Perform(point, LENGTH_TOL_MM)
            row[side] = classifier.State().name.removeprefix("TopAbs_").lower()
        if row["export"] == row["reference"] == "in":
            vertex = BRepBuilderAPI_MakeVertex(point).Vertex()
            distances = {}
            for side, boundaries in zip(("export", "reference"), shells, strict=True):
                values = []
                for shell in boundaries:
                    distance = BRepExtrema_DistShapeShape(vertex, shell)
                    if not distance.IsDone():
                        raise ValueError("Unable to measure material probe shell clearance")
                    values.append(distance.Value())
                distances[side] = min(values)
            row["shell_clearance_mm"] = distances
        results.append(row)
    return results


def compare(native, reference, *, preserve_trimmed_cylinders=False, **checks):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "converted.step"
        with native.open("rb") as source, output.open("wb") as target:
            options = ["--preserve-trimmed-cylinders"] if preserve_trimmed_cylinders else []
            subprocess.run(
                ["node", ROOT / "bin/open-sldprt.js", *options, "-"],
                stdin=source, stdout=target, cwd=directory, check=True,
            )
        return compare_steps(output, reference, preserve_trimmed_cylinders=preserve_trimmed_cylinders, **checks)


def compare_steps(exported, reference, *, allow_reference_wireframe=False, preserve_trimmed_cylinders=False,
            probes=(), check_surface_area=False, check_vertices=False, check_surface_distance=False, check_shells=False,
            check_export_schema=False, check_topology=False, check_units=False, check_geometry_types=False,
            surface_distance_limit_percent=None):
    schema = None
    if check_export_schema:
        validate_export_envelope(exported)
    reader = read_step_model(exported)
    if check_export_schema:
        schema = validate_export_model(reader)
    export_units = read_units(reader) if check_units else None
    actual_shape = single_solid(transfer_step_root(reader, exported), exported)
    reference_reader = read_step_model(reference) if check_units else None
    reference_units = read_units(reference_reader) if check_units else None
    if allow_reference_wireframe:
        expected_shape, omitted = load_wireframe_reference(reference, reader=reference_reader)
    else:
        expected_shape = load_step(reference, reader=reference_reader)
    report = compare_solids(
        actual_shape, expected_shape, probes=probes, check_surface_area=check_surface_area,
        check_vertices=check_vertices, check_surface_distance=check_surface_distance, check_shells=check_shells,
        check_topology=check_topology, check_geometry_types=check_geometry_types,
        surface_distance_limit_percent=surface_distance_limit_percent,
    )
    if schema is not None:
        report["export_schema"] = schema
    if check_units:
        units_match = export_units["effective_factors"] == reference_units["effective_factors"]
        report["unit_comparison"] = {"passed": units_match, "export": export_units, "reference": reference_units}
        report["passed"] = report["passed"] and units_match
    if allow_reference_wireframe:
        report["comparison_scope"] = "export against the sole reference solid"
        report["omitted_reference_components"] = omitted
    if preserve_trimmed_cylinders:
        report["export_options"] = {"preserve_trimmed_cylinders": True}
    return report


def compare_solids(actual_shape, expected_shape, *, probes=(), check_surface_area=False, check_vertices=False,
                   check_surface_distance=False, check_shells=False, check_topology=False, check_geometry_types=False,
                   surface_distance_limit_percent=None):
    actual = properties(actual_shape, check_vertices=check_vertices)
    expected = properties(expected_shape, check_vertices=check_vertices)
    if actual["counts"]["faces"] != expected["counts"]["faces"]:
        actual["face_types"] = face_types(actual_shape)
        expected["face_types"] = face_types(expected_shape)
    if actual["counts"]["edges"] != expected["counts"]["edges"]:
        actual["edge_types"] = edge_types(actual_shape)
        expected["edge_types"] = edge_types(expected_shape)
    bounds_delta = [a - b for a, b in zip(actual["bounds_mm"], expected["bounds_mm"], strict=True)]
    volume_delta = actual["volume_mm3"] - expected["volume_mm3"]
    report = {
        "passed": False, "export": actual, "reference": expected,
        "bounds_delta_mm": bounds_delta, "volume_delta_mm3": volume_delta,
        "tolerances": {"length_mm": LENGTH_TOL_MM, "volume_mm3": VOLUME_TOL_MM3, "counts": 0},
    }
    area_matches = True
    if check_surface_area:
        actual_area = surface_area(actual_shape)
        reference_area = surface_area(expected_shape)
        actual["surface_area_mm2"] = actual_area
        expected["surface_area_mm2"] = reference_area
        area_delta = actual_area - reference_area
        area_delta_percent = 100 * (area_delta / reference_area)
        report["surface_area_delta_mm2"] = area_delta
        report["surface_area_delta_percent"] = area_delta_percent
        report["tolerances"]["surface_area_percent"] = SURFACE_AREA_TOL_PERCENT
        area_tolerance = reference_area * (SURFACE_AREA_TOL_PERCENT / 100)
        area_matches = reference_area - area_tolerance <= actual_area <= reference_area + area_tolerance
    shells_match = True
    if check_shells:
        report["shell_topology"] = compare_shells(actual_shape, expected_shape)
        shells_match = report["shell_topology"]["passed"]
    topology_matches = True
    if check_topology:
        report["brep_topology"] = compare_topology(actual_shape, expected_shape)
        topology_matches = report["brep_topology"]["isomorphic"]
    geometry_types_match = True
    if check_geometry_types:
        report["geometry_types"] = compare_geometry_types(actual_shape, expected_shape)
        geometry_types_match = report["geometry_types"]["isomorphic"]
    distance_matches = True
    if check_surface_distance or surface_distance_limit_percent is not None:
        limit = SURFACE_DISTANCE_TOL_PERCENT if surface_distance_limit_percent is None else surface_distance_limit_percent
        distance = compare_boundaries(actual_shape, expected_shape, expected["bounds_mm"], limit_percent=limit)
        report["surface_distance"] = distance
        distance_matches = distance["max_mm"] <= distance["limit_mm"]
    if probes:
        report["material_probes"] = material_probes((actual_shape, expected_shape), probes)
    errors = []
    for field, source, other in (("extra_mm3", actual_shape, expected_shape),
                                 ("missing_mm3", expected_shape, actual_shape)):
        try:
            report[field] = difference_volume(source, other)
        except (ValueError, RuntimeError) as error:
            report[field] = None
            errors.append(f"{field}: {error}")
    if errors:
        report["error"] = "; ".join(errors)
    else:
        report["passed"] = (
            all(abs(d) <= LENGTH_TOL_MM for d in bounds_delta)
            and all(abs(d) <= VOLUME_TOL_MM3 for d in (volume_delta, report["extra_mm3"], report["missing_mm3"]))
            and actual["counts"] == expected["counts"]
            and area_matches
            and distance_matches
            and shells_match
            and topology_matches
            and geometry_types_match
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--allow-reference-wireframe", action="store_true",
                        help="Compare the sole reference solid and report detached edges, wires and vertices")
    parser.add_argument("--preserve-trimmed-cylinders", action="store_true",
                        help="Request preservation of bounded cylindrical patches in the native export")
    parser.add_argument("--probe-mm", action="append", nargs=3, type=float, metavar=("X", "Y", "Z"),
                        help="Record occupancy at this model-space point, in millimetres (repeatable)")
    parser.add_argument("--check-surface-area", action="store_true",
                        help=f"Require surface area within {SURFACE_AREA_TOL_PERCENT:g}% of the reference")
    parser.add_argument("--check-vertices", action="store_true", help="Require exact unique STEP vertex counts")
    parser.add_argument("--check-surface-distance", action="store_true",
                        help="Require sampled symmetric Hausdorff distance within 0.1% of the reference diagonal")
    parser.add_argument("--check-shells", action="store_true", help="Require matching closed oriented STEP shells")
    parser.add_argument("--check-export-schema", action="store_true",
                        help="Check the generated AP214 STEP header and model diagnostics before transfer")
    parser.add_argument("--check-topology", action="store_true", help="Require an exact typed STEP B-rep incidence match")
    parser.add_argument("--check-units", action="store_true", help="Require the same effective STEP unit scales")
    parser.add_argument("--check-geometry-types", action="store_true",
                        help="Require matching surface and curve types in the STEP B-rep correspondence")
    parser.add_argument("--surface-distance-limit-percent", type=float,
                        help="Enable a sampled symmetric Hausdorff limit as a percentage of the reference diagonal")
    args = parser.parse_args()
    # OCCT writes parser diagnostics directly to file descriptor 1.
    # Reserve the original stdout for the single JSON document.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w") as output:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        try:
            report = compare(args.native, args.reference,
                             allow_reference_wireframe=args.allow_reference_wireframe,
                             preserve_trimmed_cylinders=args.preserve_trimmed_cylinders, probes=args.probe_mm,
                             check_surface_area=args.check_surface_area, check_vertices=args.check_vertices,
                             check_surface_distance=args.check_surface_distance, check_shells=args.check_shells,
                             check_export_schema=args.check_export_schema, check_topology=args.check_topology,
                             check_units=args.check_units, check_geometry_types=args.check_geometry_types,
                             surface_distance_limit_percent=args.surface_distance_limit_percent)
            status = 2 if "error" in report else 0 if report["passed"] else 1
            payload = json.dumps(report, allow_nan=False)
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
            payload = json.dumps({"passed": False, "error": str(error)})
            status = 2
        print(payload, file=output)
    sys.exit(status)
