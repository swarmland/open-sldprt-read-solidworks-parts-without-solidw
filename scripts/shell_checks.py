"""Inspect closed-shell parity and ordinary edge incidence after STEP import."""

from collections import defaultdict

from OCP.BRep import BRep_Tool
from OCP.BRepCheck import BRepCheck_NoError, BRepCheck_Shell, BRepCheck_Wire
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_FORWARD, TopAbs_REVERSED, TopAbs_SHELL, TopAbs_VERTEX, TopAbs_WIRE
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopTools import TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS


def occurrences(shape, kind):
    explorer = TopExp_Explorer(shape, kind)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def ordered_edges(face, wire):
    explorer = BRepTools_WireExplorer(TopoDS.Wire_s(wire), TopoDS.Face_s(face))
    ordered = []
    while explorer.More():
        ordered.append(explorer.Current())
        explorer.Next()
    if len(ordered) != sum(1 for _ in occurrences(wire, TopAbs_EDGE)):
        raise ValueError("Wire traversal did not visit every edge occurrence")
    return ordered


def connected_items(adjacent):
    visited = set()
    pending = [next(iter(adjacent))] if adjacent else []
    while pending:
        item = pending.pop()
        if item not in visited:
            visited.add(item)
            pending.extend(neighbor for neighbor in adjacent[item] if neighbor not in visited)
    return visited


def invalid_vertex_links(shell):
    vertices = TopTools_IndexedMapOfShape()
    edges = TopTools_IndexedMapOfShape()
    links = defaultdict(lambda: defaultdict(list))
    bad_vertices = set()
    for face in occurrences(shell, TopAbs_FACE):
        for wire in occurrences(face, TopAbs_WIRE):
            ordinary = []
            for edge in ordered_edges(face, wire):
                if BRep_Tool.Degenerated_s(edge):
                    continue
                edge_index = edges.Add(edge)
                start, end = (0, 1) if edge.Orientation() == TopAbs_FORWARD else (1, 0)
                start_vertex = vertices.Add(TopExp.FirstVertex_s(edge, True))
                end_vertex = vertices.Add(TopExp.LastVertex_s(edge, True))
                ordinary.append((start_vertex, (edge_index, start), end_vertex, (edge_index, end)))
            for (_, _, end_vertex, left), (start_vertex, right, _, _) in zip(ordinary, ordinary[1:] + ordinary[:1]):
                if end_vertex != start_vertex:
                    bad_vertices.update((end_vertex, start_vertex))
                    continue
                links[end_vertex][left].append(right)
                links[end_vertex][right].append(left)
    for vertex, link in links.items():
        if any(len(neighbors) != 2 for neighbors in link.values()) or len(connected_items(link)) != len(link):
            bad_vertices.add(vertex)
    return len(bad_vertices)


def inspect_shell(shell):
    edges = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shell, TopAbs_EDGE, edges)
    uses = defaultdict(list)
    faces = list(occurrences(shell, TopAbs_FACE))
    wire_count = 0
    open_wires = 0
    for face_index, face in enumerate(faces):
        for wire in occurrences(face, TopAbs_WIRE):
            wire_count += 1
            if BRepCheck_Wire(TopoDS.Wire_s(wire)).Closed() != BRepCheck_NoError:
                open_wires += 1
        for edge in occurrences(face, TopAbs_EDGE):
            uses[edges.FindIndex(edge)].append((face_index, edge.Orientation()))

    neighbors = [set() for _ in faces]
    collapsed_edges = 0
    collapsed_uses = 0
    seam_edges = 0
    invalid_edges = 0
    for edge_index in range(1, edges.Extent() + 1):
        edge = TopoDS.Edge_s(edges.FindKey(edge_index))
        incident = uses[edge_index]
        if BRep_Tool.Degenerated_s(edge):
            collapsed_edges += 1
            collapsed_uses += len(incident)
            continue
        orientations = {orientation for _, orientation in incident}
        if len(incident) != 2 or orientations != {TopAbs_FORWARD, TopAbs_REVERSED}:
            invalid_edges += 1
            continue
        (first, _), (second, _) = incident
        if first == second:
            seam_edges += 1
        neighbors[first].add(second)
        neighbors[second].add(first)

    connected_faces = connected_items(dict(enumerate(neighbors)))

    check = BRepCheck_Shell(shell)
    return {
        "faces": len(faces),
        "wires": wire_count,
        "open_wires": open_wires,
        "ordinary_edges": edges.Extent() - collapsed_edges,
        "degenerate_edges": collapsed_edges,
        "degenerate_edge_uses": collapsed_uses,
        "seam_edges": seam_edges,
        "invalid_ordinary_edges": invalid_edges,
        "invalid_vertex_links": invalid_vertex_links(shell) if open_wires == 0 else None,
        "closed": check.Closed() == BRepCheck_NoError,
        "oriented": check.Orientation() == BRepCheck_NoError,
        "connected": bool(faces) and len(connected_faces) == len(faces),
    }


def shell_summaries_match(actual, expected):
    return bool(actual["shells"]) and actual == expected and not actual["vertices_shared_between_shells"] and all(
        shell["closed"] and shell["oriented"] and shell["connected"]
        and shell["open_wires"] == 0 and shell["invalid_ordinary_edges"] == 0 and shell["invalid_vertex_links"] == 0
        for shell in actual["shells"]
    )


def compare_shells(exported, reference):
    def inspect(shape):
        records = []
        vertices = TopTools_IndexedMapOfShape()
        shared_vertices = set()
        for shell in occurrences(shape, TopAbs_SHELL):
            records.append(inspect_shell(TopoDS.Shell_s(shell)))
            shell_vertices = TopTools_IndexedMapOfShape()
            TopExp.MapShapes_s(shell, TopAbs_VERTEX, shell_vertices)
            for index in range(1, shell_vertices.Extent() + 1):
                vertex = shell_vertices.FindKey(index)
                if vertices.Contains(vertex):
                    shared_vertices.add(vertices.FindIndex(vertex))
                else:
                    vertices.Add(vertex)
        records.sort(key=lambda record: tuple(-1 if value is None else value for value in record.values()))
        return {"shells": records, "vertices_shared_between_shells": len(shared_vertices)}

    actual = inspect(exported)
    expected = inspect(reference)
    return {"passed": shell_summaries_match(actual, expected), "export": actual, "reference": expected}
