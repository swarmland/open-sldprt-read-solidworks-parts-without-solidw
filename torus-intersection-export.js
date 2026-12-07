const { resolve } = require("sldprt/src/brep/procedural");
const { split } = require("sldprt/src/brep/split");
const { fitPoints } = require("sldprt/src/brep/fit");
const { cross, curvePoint, curveRange, dot, sub } = require("sldprt/src/geom/eval");
const { isBoundedCylinder } = require("./bounded-cylinders");
const { pointOnIntersection } = require("./native-intersection-rings");

const TURN = 2 * Math.PI;
const FIT_TOLERANCE_METRES = 1e-11;
const FACE_RADIAL_CLEARANCE_METRES = 1e-10;

function edgeOnNegativeSide(edge, surface) {
  const { curve, t0, t1 } = edge;
  const radial = (t) => dot(sub(curvePoint(curve, t), surface.p), surface.x);
  let maximum = Math.max(radial(t0), radial(t1));
  if (curve.type === "circle") {
    // The radial projection of a circle reaches its maximum at this phase.
    const phase = Math.atan2(dot(cross(curve.n, curve.x), surface.x), dot(curve.x, surface.x));
    const start = Math.min(t0, t1);
    const end = Math.max(t0, t1);
    const peak = phase + Math.ceil((start - phase) / TURN) * TURN;
    if (peak <= end) maximum = Math.max(maximum, radial(peak));
  }
  return maximum < -FACE_RADIAL_CLEARANCE_METRES;
}

function fittedRing(ring, forward, nextId) {
  const direction = forward ? ring.direction : -ring.direction;
  const position = (quarter) => pointOnIntersection(ring, direction * quarter * Math.PI / 2);
  const vertices = Array.from({ length: 4 }, (_, i) => ({ id: nextId(), p: position(i) }));
  if (vertices.some(({ p }) => !p.every(Number.isFinite))) return null;
  const edges = [];
  for (let i = 0; i < 4; i++) {
    const positionOnArc = (t) => position(i + t);
    const initial = Array.from({ length: 9 }, (_, j) => j / 8);
    if (initial.some((t) => !positionOnArc(t).every(Number.isFinite))) return null;
    const fitted = fitPoints(positionOnArc, initial, FIT_TOLERANCE_METRES);
    if (!fitted.curve || !Number.isFinite(fitted.error) || fitted.error > FIT_TOLERANCE_METRES) return null;
    const [t0, t1] = curveRange(fitted.curve);
    edges.push({
      id: nextId(),
      v: [vertices[i].id, vertices[(i + 1) % 4].id],
      curve: fitted.curve, t0, t1, sameSense: true, pcurves: [],
    });
  }
  return { vertices, edges };
}

function matchesNativeRing(edge, ring) {
  if (!edge || edge.v !== null || edge.pcurves?.length || edge.curve?.type !== "intersection" ||
      edge.curve.node !== ring.curveId || typeof edge.sameSense !== "boolean") return false;
  const [cylinder, torus] = edge.curve.surfaces;
  return cylinder?.node === ring.cylinder.node && torus?.node === ring.torus.node;
}

function withIntersectionRings(native, rings) {
  const resolved = resolve(native);
  const { fittedCurves, fittedSurfaces, pcurveEdges, tolerantEdges } = resolved.report;
  if (fittedCurves !== rings.size || fittedSurfaces || pcurveEdges || tolerantEdges) return null;
  const uses = new Map();
  for (const face of resolved.faces) {
    for (const { coedges } of face.loops) {
      for (const use of coedges) {
        if (!rings.has(use.edge)) continue;
        if (!uses.has(use.edge)) uses.set(use.edge, []);
        uses.get(use.edge).push({ node: face.surface.node, sense: use.sense });
      }
    }
  }

  let largestId = 0;
  for (const id of resolved.vertices.keys()) largestId = Math.max(largestId, id);
  for (const id of resolved.edges.keys()) largestId = Math.max(largestId, id);
  for (const face of resolved.faces) largestId = Math.max(largestId, face.id);
  const nextId = () => ++largestId;
  const vertices = new Map(resolved.vertices);
  const edges = new Map(resolved.edges);
  const replacements = new Map();
  for (const [id, ring] of rings) {
    const nativeEdge = native.edges.get(id);
    const ringUses = uses.get(id);
    if (!matchesNativeRing(nativeEdge, ring) || ringUses?.length !== 2 ||
        ringUses[0].sense === ringUses[1].sense ||
        !ringUses.some(({ node }) => node === ring.cylinder.node) ||
        !ringUses.some(({ node }) => node === ring.torus.node)) return null;
    const result = fittedRing(ring, nativeEdge.sameSense, nextId);
    if (!result) return null;
    for (const vertex of result.vertices) vertices.set(vertex.id, vertex);
    for (const edge of result.edges) edges.set(edge.id, edge);
    edges.delete(id);
    replacements.set(id, result.edges.map((edge) => edge.id));
  }

  const kept = new Map();
  const faces = resolved.faces.map((face) => {
    const loops = face.loops.map((loop) => ({
      ...loop,
      coedges: loop.coedges.flatMap((use) => {
        const pieces = replacements.get(use.edge);
        if (!pieces) return [use];
        return (use.sense ? pieces : [...pieces].reverse()).map((edge) => ({ ...use, edge }));
      }),
    }));
    if (isBoundedCylinder(face, resolved.edges) &&
        face.loops[0].coedges.every(({ edge }) => edgeOnNegativeSide(resolved.edges.get(edge), face.surface))) {
      // A bounded patch lying entirely on the other side of the selected seam
      // does not need a second cut through the back radial direction.
      kept.set(face.id, face.surface);
      return { ...face, loops, surface: { ...face.surface, type: "bounded-cylinder" } };
    }
    return { ...face, loops };
  });
  const output = split({ ...resolved, vertices, edges, faces });
  for (const face of output.faces) {
    if (kept.has(face.id)) face.surface = kept.get(face.id);
  }
  return output;
}

module.exports = { withIntersectionRings };
