"""Compare exact typed incidence of the independently imported STEP B-reps."""

from collections import Counter, defaultdict

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepTools import BRepTools
from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_VERTEX, TopAbs_WIRE
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS, TopoDS_Iterator

if __package__:
    from .shell_checks import occurrences, ordered_edges
else:
    from shell_checks import occurrences, ordered_edges


def surface_type(face):
    return BRepAdaptor_Surface(face).GetType().name.removeprefix("GeomAbs_")


def curve_type(edge):
    if BRep_Tool.Degenerated_s(edge):
        return "degenerate"
    return BRepAdaptor_Curve(edge).GetType().name.removeprefix("GeomAbs_")


def boundary_graph(shape, *, geometry_types=False, vertex_locations=None):
    labels = []
    links = []
    entity_indices = {}

    def node(label):
        labels.append(label)
        links.append(defaultdict(set))
        return len(labels) - 1

    def connect(left, right, outgoing="incidence", incoming="incidence"):
        links[left][right].add(outgoing)
        links[right][left].add(incoming)

    def entity_node(label, shape):
        if label not in entity_indices:
            entity_indices[label] = TopTools_IndexedMapOfShape(), {}
        entities, nodes = entity_indices[label]
        key = entities.Add(shape)
        created = key not in nodes
        if created:
            nodes[key] = node(label)
            if label == "vertex" and vertex_locations is not None:
                point = BRep_Tool.Pnt_s(TopoDS.Vertex_s(shape))
                vertex_locations[nodes[key]] = tuple(round(value * 1e6) for value in point.Coord())
        return nodes[key], created

    body_node = node("solid")
    for shell in occurrences(shape, TopAbs_SHELL):
        shell_node = node("shell")
        connect(body_node, shell_node)
        for face in occurrences(shell, TopAbs_FACE):
            face_node = node("face:" + surface_type(TopoDS.Face_s(face)) if geometry_types else "face")
            connect(shell_node, face_node)
            children = TopoDS_Iterator(face)
            while children.More():
                child = children.Value()
                if child.ShapeType() == TopAbs_VERTEX:
                    occurrence = node("face vertex use")
                    vertex_node, _ = entity_node("vertex", child)
                    connect(face_node, occurrence)
                    connect(occurrence, vertex_node, child.Orientation().name, "face vertex")
                elif child.ShapeType() != TopAbs_WIRE:
                    raise ValueError(f"Unsupported STEP face child: {child.ShapeType().name}")
                children.Next()
            outer = BRepTools.OuterWire_s(TopoDS.Face_s(face))
            for wire in occurrences(face, TopAbs_WIRE):
                wire_node = node("outer wire" if wire.IsSame(outer) else "inner wire")
                connect(face_node, wire_node)
                wire_uses = []
                for use in ordered_edges(face, wire):
                    edge = TopoDS.Edge_s(use)
                    if geometry_types:
                        label = "edge:" + curve_type(edge)
                    else:
                        label = "degenerate edge" if BRep_Tool.Degenerated_s(edge) else "edge"
                    edge_node, created = entity_node(label, edge)
                    if created:
                        for vertex in occurrences(edge, TopAbs_VERTEX):
                            endpoint = node("edge endpoint")
                            connect(edge_node, endpoint)
                            vertex_node, _ = entity_node("vertex", vertex)
                            connect(endpoint, vertex_node)

                    use = node("edge use")
                    wire_uses.append(use)
                    connect(wire_node, use)
                    connect(use, edge_node)
                    for vertex, role in ((TopExp.FirstVertex_s(edge, True), "start"),
                                         (TopExp.LastVertex_s(edge, True), "end")):
                        if not vertex.IsNull():
                            vertex_node, _ = entity_node("vertex", vertex)
                            connect(use, vertex_node, role, role + " of")
                for current, following in zip(wire_uses, wire_uses[1:] + wire_uses[:1]):
                    connect(current, following, "next", "previous")
    return labels, links


def isomorphic(left, right):
    left_labels, left_links = left
    right_labels, right_links = right
    if Counter(left_labels) != Counter(right_labels):
        return False

    # Refine both graphs together so equivalent neighborhoods share a label.
    while True:
        signatures = {}

        def refine(labels, links):
            result = []
            for label, adjacent in zip(labels, links, strict=True):
                neighbors = tuple(sorted(
                    (labels[target], tuple(sorted(roles))) for target, roles in adjacent.items()
                ))
                signature = (label, neighbors)
                result.append(signatures.setdefault(signature, len(signatures)))
            return result

        left_refined = refine(left_labels, left_links)
        right_refined = refine(right_labels, right_links)
        if Counter(left_refined) != Counter(right_refined):
            return False
        stable = len(set(left_refined)) == len(set(left_labels))
        left_labels, right_labels = left_refined, right_refined
        if stable:
            break

    candidates_by_label = defaultdict(set)
    for index, label in enumerate(right_labels):
        candidates_by_label[label].add(index)

    mapped = {
        index: next(iter(candidates_by_label[label]))
        for index, label in enumerate(left_labels) if len(candidates_by_label[label]) == 1
    }
    used = set(mapped.values())
    for left_index, right_index in mapped.items():
        left_fixed_links = {mapped[target]: roles for target, roles in left_links[left_index].items() if target in mapped}
        right_fixed_links = {target: roles for target, roles in right_links[right_index].items() if target in used}
        if left_fixed_links != right_fixed_links:
            return False

    def available(left_index):
        return [
            right_index for right_index in candidates_by_label[left_labels[left_index]] - used
            if left_links[left_index].get(left_index) == right_links[right_index].get(right_index)
            and all(left_links[left_index].get(old) == right_links[right_index].get(new)
                    and left_links[old].get(left_index) == right_links[new].get(right_index)
                    for old, new in mapped.items())
        ]

    stack = []
    while len(mapped) < len(left_labels):
        choices = ((index, available(index)) for index in range(len(left_labels)) if index not in mapped)
        left_index, candidates = min(choices, key=lambda option: len(option[1]))
        options = iter(candidates)
        right_index = next(options, None)
        while right_index is None:
            if not stack:
                return False
            left_index, options = stack.pop()
            used.remove(mapped.pop(left_index))
            right_index = next(options, None)
        mapped[left_index] = right_index
        used.add(right_index)
        stack.append((left_index, options))
    return True


def compare_topology(exported, reference):
    def graph_with_vertex_locations(shape):
        locations = {}
        return boundary_graph(shape, vertex_locations=locations), locations

    def anchored(graph, locations):
        labels, links = graph
        distinct = labels.copy()
        for index, coordinate in locations.items():
            distinct[index] = f"vertex:{coordinate}"
        return distinct, links

    actual, actual_vertices = graph_with_vertex_locations(exported)
    expected, expected_vertices = graph_with_vertex_locations(reference)
    # A position-constrained bijection is also an ordinary graph bijection.
    # If the anchors do not resolve it, run the unrestricted exact search.
    matched = bool(actual_vertices) and isomorphic(
        anchored(actual, actual_vertices), anchored(expected, expected_vertices),
    )
    return {
        "isomorphic": matched or isomorphic(actual, expected),
        "export_node_counts": dict(sorted(Counter(actual[0]).items())),
        "reference_node_counts": dict(sorted(Counter(expected[0]).items())),
    }


def compare_geometry_types(exported, reference):
    actual = boundary_graph(exported, geometry_types=True)
    expected = boundary_graph(reference, geometry_types=True)

    def counts(graph):
        labels = Counter(graph[0])
        return {
            "surfaces": {label[5:]: count for label, count in sorted(labels.items()) if label.startswith("face:")},
            "curves": {label[5:]: count for label, count in sorted(labels.items()) if label.startswith("edge:")},
        }

    return {"isomorphic": isomorphic(actual, expected), "export": counts(actual), "reference": counts(expected)}
