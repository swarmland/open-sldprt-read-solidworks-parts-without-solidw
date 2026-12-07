"""Deterministic sampled symmetric Hausdorff estimates for imported STEP boundaries."""

import math

from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.Extrema import Extrema_ExtFlag_MIN
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN, TopAbs_ON
from OCP.TopExp import TopExp
from OCP.TopLoc import TopLoc_Location
from OCP.TopTools import TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Pnt2d


SURFACE_DISTANCE_TOL_PERCENT = 0.1
MESH_DEFLECTION_FRACTION = 0.25
MESH_ANGLE_RAD = 0.2


def sample_boundary(shape, deflection_mm):
    mesh = BRepMesh_IncrementalMesh(shape, deflection_mm, False, MESH_ANGLE_RAD, False)
    if not mesh.IsDone():
        raise ValueError("Unable to tessellate STEP boundary")

    faces = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, TopAbs_FACE, faces)
    boundary = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(boundary)
    points = {}
    for index in range(1, faces.Extent() + 1):
        face = TopoDS.Face_s(faces.FindKey(index))
        builder.Add(boundary, face)
        location = TopLoc_Location()
        triangulation = BRep_Tool.Triangulation_s(face, location)
        if triangulation is None or not triangulation.NbTriangles() or not triangulation.HasUVNodes():
            raise ValueError(f"No surface samples for STEP face {index}")
        transform = location.Transformation()
        for node in range(1, triangulation.NbNodes() + 1):
            point = triangulation.Node(node).Transformed(transform)
            points[point.Coord()] = point
        adaptor = BRepAdaptor_Surface(face)
        for triangle in range(1, triangulation.NbTriangles() + 1):
            uv = [triangulation.UVNode(node) for node in triangulation.Triangle(triangle).Get()]
            u = sum(point.X() for point in uv) / 3
            v = sum(point.Y() for point in uv) / 3
            classifier = BRepClass_FaceClassifier(face, gp_Pnt2d(u, v), 1e-9)
            if classifier.State() in (TopAbs_IN, TopAbs_ON):
                point = adaptor.Value(u, v)
                points[point.Coord()] = point
    if not points:
        raise ValueError("Empty STEP boundary")
    return points.values(), boundary


def directed_distance(points, target_boundary):
    # A face compound measures distance to the boundary even for an interior point.
    distance = BRepExtrema_DistShapeShape()
    distance.SetFlag(Extrema_ExtFlag_MIN)
    distance.SetDeflection(1e-10)
    distance.LoadS2(target_boundary)
    maximum = 0.0
    witness = None
    for point in points:
        distance.LoadS1(BRepBuilderAPI_MakeVertex(point).Vertex())
        if not distance.Perform():
            raise ValueError("Unable to measure point-to-STEP-boundary distance")
        value = distance.Value()
        if not math.isfinite(value) or value < 0:
            raise ValueError("Invalid point-to-STEP-boundary distance")
        if witness is None or value > maximum:
            sample = point.Coord()
            # OCCT can return several solutions within the extrema deflection.
            targets = (distance.PointOnShape2(index).Coord() for index in range(1, distance.NbSolution() + 1))
            nearest = min(targets, key=lambda coords: (math.dist(sample, coords), coords))
            if not all(math.isfinite(coord) for coord in sample + nearest):
                raise ValueError("Invalid STEP boundary point coordinates")
            maximum = value
            witness = {"sample": sample, "nearest": nearest}
    return maximum, witness


def compare_boundaries(exported, reference, reference_bounds, *, limit_percent=SURFACE_DISTANCE_TOL_PERCENT):
    if not math.isfinite(limit_percent) or limit_percent <= 0:
        raise ValueError("Expected a finite, positive surface-distance limit percentage")
    diagonal = math.dist(reference_bounds[:3], reference_bounds[3:])
    if not math.isfinite(diagonal) or diagonal <= 0:
        raise ValueError("Expected a finite, positive reference bounding-box diagonal")
    limit = diagonal * (limit_percent / 100)
    deflection = limit * MESH_DEFLECTION_FRACTION
    if not math.isfinite(limit) or deflection <= 0:
        raise ValueError("Surface-distance limit is outside the measurable range")
    export_points, export_boundary = sample_boundary(exported, deflection)
    reference_points, reference_boundary = sample_boundary(reference, deflection)
    export_distance, export_witness = directed_distance(export_points, reference_boundary)
    reference_distance, reference_witness = directed_distance(reference_points, export_boundary)
    maximum = max(export_distance, reference_distance)
    return {
        "method": "sampled_symmetric_hausdorff",
        "export_to_reference_mm": export_distance,
        "reference_to_export_mm": reference_distance,
        "export_to_reference_points_mm": export_witness,
        "reference_to_export_points_mm": reference_witness,
        "max_mm": maximum,
        "max_percent_of_reference_diagonal": 100 * (maximum / diagonal),
        "reference_diagonal_mm": diagonal,
        "limit_mm": limit,
        "limit_percent_of_reference_diagonal": limit_percent,
        "export_samples": len(export_points),
        "reference_samples": len(reference_points),
        "mesh_deflection_mm": deflection,
        "mesh_angular_deflection_rad": MESH_ANGLE_RAD,
    }
