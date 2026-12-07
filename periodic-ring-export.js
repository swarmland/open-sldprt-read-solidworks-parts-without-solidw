const { resolve } = require("sldprt/src/brep/procedural");
const { split } = require("sldprt/src/brep/split");
const { cross, curvePoint, dist, dot, mul, norm, sub } = require("sldprt/src/geom/eval");

const TURN = 2 * Math.PI;
const ANGLE_EPSILON = 1e-12;
const LENGTH_EPSILON_METRES = 1e-10;

function coaxialRing(surface, circle) {
  const offset = sub(circle.c, surface.p);
  const height = dot(offset, surface.a);
  const axisDistance = norm(sub(offset, mul(surface.a, height)));
  const radius = surface.r + height * Math.tan(surface.angle ?? 0);
  return norm(cross(circle.n, surface.a)) < ANGLE_EPSILON &&
    axisDistance < LENGTH_EPSILON_METRES && Math.abs(circle.r - radius) < LENGTH_EPSILON_METRES;
}

function hasFullRange(edge) {
  return edge.sameSense ? edge.t0 === 0 && edge.t1 === TURN : edge.t0 === TURN && edge.t1 === 0;
}

function matchesResolvedFace(face, candidate, edges) {
  if (face.sameSense !== candidate.sameSense || face.surface.node !== candidate.surface.node ||
      face.surface.type !== candidate.surface.type || face.loops.length !== 2) return false;
  return candidate.rings.every((ring, i) => {
    const edge = edges.get(ring.id);
    const uses = face.loops[i].coedges;
    return uses.length === 1 && uses[0].edge === ring.id && uses[0].sense === ring.sense &&
      edge?.v === null && edge.curve.type === "circle" && edge.curve.node === ring.curve.node &&
      !edge.pcurves?.length && edge.sameSense === ring.curveForward && hasFullRange(edge) &&
      coaxialRing(candidate.surface, ring.curve);
  });
}

function splitRing(model, stock, radial, nextId) {
  const { curve, id } = stock;
  const y = cross(curve.n, curve.x);
  const phase = Math.atan2(dot(radial, y), dot(radial, curve.x));
  if (Math.abs(phase) < ANGLE_EPSILON) return { vertex: stock.v[0], pieces: [id] };
  const parameter = phase < 0 ? phase + TURN : phase;
  const vertex = nextId();
  const tail = nextId();
  model.vertices.set(vertex, { id: vertex, p: curvePoint(curve, parameter) });
  model.edges.set(id, { ...stock, v: [stock.v[0], vertex], t1: parameter });
  model.edges.set(tail, { ...stock, id: tail, v: [vertex, stock.v[1]], t0: parameter });
  return { vertex, pieces: [tail, id] };
}

function traverse(pieces, sense) {
  return (sense ? pieces : [...pieces].reverse()).map((edge) => ({ edge, sense }));
}

function withPeriodicRings(model, candidates) {
  const resolved = resolve(model);
  const { fittedCurves, fittedSurfaces, pcurveEdges, tolerantEdges, maxError, maxEdgeGap } = resolved.report;
  if (fittedCurves || fittedSurfaces || pcurveEdges || tolerantEdges || maxError || maxEdgeGap) return null;
  const byId = new Map(resolved.faces.map((face) => [face.id, face]));
  const ringAxes = new Map();
  for (const [id, candidate] of candidates) {
    const face = byId.get(id);
    if (!face || !matchesResolvedFace(face, candidate, resolved.edges)) return null;
    for (const ring of candidate.rings) {
      const radial = ringAxes.get(ring.id);
      if (radial && dist(radial, candidate.surface.x) >= ANGLE_EPSILON) return null;
      ringAxes.set(ring.id, candidate.surface.x);
      resolved.edges.set(ring.id, { ...resolved.edges.get(ring.id), curve: ring.curve });
    }
  }

  // Leave these native faces out of the automatic periodic cuts. The remaining
  // faces still use the dependency's regular splitter and shell mapping.
  const splitModel = split({ ...resolved, faces: resolved.faces.map((face) => candidates.has(face.id)
    ? { ...face, surface: { ...face.surface, type: "native-periodic-ring" } } : face) });
  let largestId = 0;
  for (const id of splitModel.vertices.keys()) largestId = Math.max(largestId, id);
  for (const id of splitModel.edges.keys()) largestId = Math.max(largestId, id);
  for (const { id } of splitModel.faces) largestId = Math.max(largestId, id);
  const nextId = () => ++largestId;

  const rings = new Map();
  for (const [id, radial] of ringAxes) {
    const stock = splitModel.edges.get(id);
    if (!stock || stock.source !== id || stock.v[0] !== stock.v[1] ||
        !hasFullRange(stock)) return null;
    rings.set(id, splitRing(splitModel, stock, radial, nextId));
  }
  for (const face of splitModel.faces) {
    const candidate = candidates.get(face.id);
    if (!candidate) {
      for (const loop of face.loops) {
        loop.coedges = loop.coedges.flatMap((use) => {
          const ring = rings.get(use.edge);
          if (!ring || ring.pieces.length === 1) return [use];
          // Neighboring faces keep their existing start and share both ring segments.
          return traverse([...ring.pieces].reverse(), use.sense);
        });
      }
      continue;
    }
    const [first, second] = candidate.rings;
    const a = rings.get(first.id);
    const b = rings.get(second.id);
    const start = splitModel.vertices.get(a.vertex).p;
    const end = splitModel.vertices.get(b.vertex).p;
    const length = dist(start, end);
    if (!Number.isFinite(length) || length < LENGTH_EPSILON_METRES) return null;
    const seam = nextId();
    const curve = { type: "bspline", degree: 1, ctrl: [start, end], knots: [0, 0, length, length], closed: false };
    splitModel.edges.set(seam, {
      id: seam, source: "seam", v: [a.vertex, b.vertex], curve, t0: 0, t1: length, sameSense: true,
    });
    face.surface = candidate.surface;
    face.sameSense = candidate.sameSense;
    face.loops = [{ coedges: [
      ...traverse(a.pieces, first.sense), { edge: seam, sense: true },
      ...traverse(b.pieces, second.sense), { edge: seam, sense: false },
    ] }];
  }
  return splitModel;
}

module.exports = { withPeriodicRings };
