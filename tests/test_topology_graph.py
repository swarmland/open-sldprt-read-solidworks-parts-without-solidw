import unittest

from OCP.BRep import BRep_Builder
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeVertex
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeHalfSpace, BRepPrimAPI_MakePrism
from OCP.TopAbs import TopAbs_FACE, TopAbs_INTERNAL
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt, gp_Vec

from scripts.shell_checks import occurrences
from scripts.topology_graph import boundary_graph, compare_geometry_types, compare_topology, isomorphic
from scripts.verify_pair import properties


class TopologyGraphTest(unittest.TestCase):
    def test_relabelled_brep_graph_matches(self):
        labels, links = boundary_graph(BRepPrimAPI_MakeBox(10, 10, 10).Shape())
        order = list(reversed(range(len(labels))))
        renamed = {old: new for new, old in enumerate(order)}
        permuted = [labels[index] for index in order], [
            {renamed[target]: roles for target, roles in links[index].items()} for index in order
        ]
        self.assertTrue(isomorphic((labels, links), permuted))

    def test_equal_degree_nonisomorphic_graphs_require_exact_search(self):
        def graph(pairs):
            links = [{} for _ in range(6)]
            for left, right in pairs:
                links[left][right] = {"incidence"}
                links[right][left] = {"incidence"}
            return ["node"] * 6, links

        bipartite = graph((left, right) for left in range(3) for right in range(3, 6))
        prism = graph([(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3), (0, 3), (1, 4), (2, 5)])
        self.assertTrue(all(len(neighbors) == 3 for _, links in (bipartite, prism) for neighbors in links))
        self.assertFalse(isomorphic(bipartite, prism))

    def test_unpaired_directed_arcs_preserve_both_directions(self):
        left = ["node"] * 4, [{target: {"next"}} for target in (2, 2, 3, 2)]
        right = ["node"] * 4, [{target: {"next"}} for target in (2, 3, 3, 2)]
        self.assertFalse(isomorphic(left, right))

    def test_cube_and_clipped_prism_have_equal_counts_but_different_incidence(self):
        triangle = BRepBuilderAPI_MakePolygon(gp_Pnt(0, 0, 0), gp_Pnt(2, 0, 0), gp_Pnt(0, 2, 0), True)
        prism = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(triangle.Wire()).Face(), gp_Vec(0, 0, 2)).Shape()
        cut_plane = BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0.5, 0, 0), gp_Dir(1, 1, 1))).Face()
        half_space = BRepPrimAPI_MakeHalfSpace(cut_plane, gp_Pnt(0, 0, 0)).Solid()
        clipped = BRepAlgoAPI_Cut(prism, half_space).Shape()
        cube = BRepPrimAPI_MakeBox(2, 2, 2).Shape()

        for shape in (clipped, cube):
            self.assertTrue(BRepCheck_Analyzer(shape).IsValid())
            self.assertEqual(properties(shape, check_vertices=True)["counts"],
                             {"solids": 1, "faces": 6, "edges": 12, "vertices": 8})
        report = compare_topology(cube, clipped)
        self.assertEqual(report["export_node_counts"], report["reference_node_counts"])
        self.assertFalse(report["isomorphic"])

    def test_face_internal_vertex_incidence_is_preserved(self):
        def box_with_internal_vertices(face_indices):
            box = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
            faces = list(occurrences(box, TopAbs_FACE))
            builder = BRep_Builder()
            for index, fraction in zip(face_indices, (1 / 3, 2 / 3), strict=True):
                face = TopoDS.Face_s(faces[index])
                surface = BRepAdaptor_Surface(face)
                u = surface.FirstUParameter() + fraction * (surface.LastUParameter() - surface.FirstUParameter())
                v = (surface.FirstVParameter() + surface.LastVParameter()) / 2
                vertex = BRepBuilderAPI_MakeVertex(surface.Value(u, v)).Vertex()
                vertex.Orientation(TopAbs_INTERNAL)
                builder.UpdateVertex(vertex, u, v, face, 1e-7)
                face.Free(True)
                builder.Add(face, vertex)
            return box

        same_face = box_with_internal_vertices((0, 0))
        different_faces = box_with_internal_vertices((0, 1))
        for shape in (same_face, different_faces):
            self.assertTrue(BRepCheck_Analyzer(shape).IsValid())
            self.assertEqual(properties(shape, check_vertices=True)["counts"]["vertices"], 10)
        report = compare_topology(same_face, different_faces)
        self.assertEqual(report["export_node_counts"]["face vertex use"], 2)
        self.assertEqual(report["export_node_counts"], report["reference_node_counts"])
        self.assertFalse(report["isomorphic"])

    def test_same_topology_with_a_different_surface_type_fails(self):
        cylinder = BRepPrimAPI_MakeCylinder(10, 10).Shape()
        frustum = BRepPrimAPI_MakeCone(10, 5, 10).Shape()
        self.assertTrue(compare_topology(cylinder, frustum)["isomorphic"])
        types = compare_geometry_types(cylinder, frustum)
        self.assertFalse(types["isomorphic"])
        self.assertEqual(types["export"]["surfaces"], {"Cylinder": 1, "Plane": 2})
        self.assertEqual(types["reference"]["surfaces"], {"Cone": 1, "Plane": 2})
        self.assertEqual(types["export"]["curves"], types["reference"]["curves"])

    def test_equal_histograms_can_have_different_incidence(self):
        links = [{(i - 1) % 4: {"incidence"}, (i + 1) % 4: {"incidence"}} for i in range(4)]
        adjacent = ["face:Plane", "face:Plane", "face:Cylinder", "face:Cylinder"]
        alternating = ["face:Plane", "face:Cylinder", "face:Plane", "face:Cylinder"]
        self.assertFalse(isomorphic((adjacent, links), (alternating, links)))

    def test_different_sizes_with_equal_brep_structure_match(self):
        small = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
        large = BRepPrimAPI_MakeBox(20, 20, 20).Shape()
        report = compare_topology(small, large)
        self.assertTrue(report["isomorphic"])
        self.assertEqual(report["export_node_counts"], report["reference_node_counts"])
        self.assertEqual(report["export_node_counts"]["edge use"], 24)
        self.assertEqual(report["export_node_counts"]["edge endpoint"], 24)
        self.assertEqual(report["export_node_counts"]["vertex"], 8)
