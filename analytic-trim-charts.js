const { resolve } = require("sldprt/src/brep/procedural");
const { split } = require("sldprt/src/brep/split");
const { add, cross, curvePoint, dist, dot, mul, sub, surfaceInverse, unit } = require("sldprt/src/geom/eval");
const { InvalidNativeRecord } = require("./native-record-reader");
const { FACE, readAnalyticFace } = require("./native-trim-records");

const TURN = 2 * Math.PI;
const POSITION_EPSILON_METRES = 1e-10;
const ANGLE_EPSILON = 1e-9;
const projection = (point, origin, direction) => dot(sub(point, origin), direction);

function projectedCircle(curve, origin, direction) {
  const a = curve.r * dot(curve.x, direction);
  const b = curve.r * dot(cross(curve.n, curve.x), direction);
  return { a, b, center: projection(curve.c, origin, direction), phase: Math.atan2(b, a), radius: Math.hypot(a, b) };
}

function firstInTurn(phase, lower) {
  return phase + Math.ceil((lower - phase) / TURN) * TURN;
}

function projectionBounds(edge, origin, direction) {
  const { curve, t0, t1 } = edge;
  const begin = Math.min(t0, t1);
  const end = Math.max(t0, t1);
  const at = (t) => projection(curvePoint(curve, t), origin, direction);
  let min = Math.min(at(begin), at(end));
  let max = Math.max(at(begin), at(end));

  if (curve.type === "circle") {
    const { phase, center, radius } = projectedCircle(curve, origin, direction);
    if (firstInTurn(phase, begin) <= end) max = Math.max(max, center + radius);
    if (firstInTurn(phase + Math.PI, begin) <= end) min = Math.min(min, center - radius);
  } else if (curve.type === "bspline") {
    const firstKnot = curve.knots[curve.degree];
    const lastKnot = curve.knots[curve.ctrl.length];
    if (!(begin >= firstKnot && end <= lastKnot) ||
        curve.weights?.some((weight) => !Number.isFinite(weight) || weight <= 0)) return null;
    for (const point of curve.ctrl) {
      const value = projection(point, origin, direction);
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
  } else if (curve.type !== "line") {
    return null;
  }
  const padding = edge.fit ?? 0;
  return Number.isFinite(min) && Number.isFinite(max) ? [min - padding, max + padding] : null;
}

function crossingsOnNegativeRay(edge, forward, surface, origin, cutNormal) {
  const bounds = projectionBounds(edge, origin, cutNormal);
  if (!bounds) return null;
  if (bounds[0] > POSITION_EPSILON_METRES || bounds[1] < -POSITION_EPSILON_METRES) return [];
  if (edge.curve.type !== "circle") return null;
  const circle = projectedCircle(edge.curve, origin, cutNormal);
  if (!(circle.radius > POSITION_EPSILON_METRES &&
        Math.abs(circle.center) < circle.radius - POSITION_EPSILON_METRES)) return null;

  const lower = Math.min(edge.t0, edge.t1);
  const upper = Math.max(edge.t0, edge.t1);
  if (upper - lower >= TURN - ANGLE_EPSILON) return null;
  const offset = Math.acos(-circle.center / circle.radius);
  const hits = [];
  for (const phase of [circle.phase - offset, circle.phase + offset]) {
    const t = firstInTurn(phase, lower - ANGLE_EPSILON);
    if (t > upper + ANGLE_EPSILON) continue;
    if (t <= lower + ANGLE_EPSILON || t >= upper - ANGLE_EPSILON) return null;
    const point = curvePoint(edge.curve, t);
    if (!(projection(point, origin, surface.x) < -POSITION_EPSILON_METRES)) return null;
    const derivative = -circle.a * Math.sin(t) + circle.b * Math.cos(t);
    if (!(Math.abs(derivative) >= POSITION_EPSILON_METRES)) return null;
    const traversal = Math.sign(edge.t1 - edge.t0) * (forward ? 1 : -1);
    hits.push({ point, direction: -Math.sign(derivative) * traversal });
  }
  return hits;
}

function avoidsSeam(face) {
  const { surface, uses, edges } = face;
  if (uses.length < 4) return false;
  const origin = surface.p ?? surface.c;
  const cutNormal = cross(surface.a, surface.x);
  let torusHalf = 0;
  if (surface.type === "torus") {
    const heights = uses.map(({ edge }) => projectionBounds(edges.get(edge), origin, surface.a));
    if (heights.some((value) => value === null)) return false;
    const positive = heights.every(([min]) => min >= -POSITION_EPSILON_METRES);
    const negative = heights.every(([, max]) => max <= POSITION_EPSILON_METRES);
    if (positive === negative) return false;
    torusHalf = positive ? 1 : -1;
  }

  const hits = uses.map(({ edge, sense }) => crossingsOnNegativeRay(edges.get(edge), sense, surface, origin, cutNormal));
  if (hits.some((value) => value === null)) return false;
  const crossings = hits.flat();
  if (crossings.length !== 2) return false;
  function heightParameter({ point }) {
    const v = surfaceInverse(surface, point).v;
    const begin = torusHalf > 0 ? -ANGLE_EPSILON : -Math.PI - ANGLE_EPSILON;
    return torusHalf ? ((v - begin) % TURN + TURN) % TURN + begin : v;
  }
  crossings.sort((a, b) => heightParameter(a) - heightParameter(b));
  const [lower, upper] = crossings;
  const sense = face.sameSense ? 1 : -1;
  return heightParameter(upper) - heightParameter(lower) > POSITION_EPSILON_METRES &&
    lower.direction === sense && upper.direction === -sense;
}

function sameFace(raw, adapted) {
  if (!adapted || adapted.loops.length !== 1 || adapted.sameSense !== raw.sameSense) return false;
  const a = raw.surface;
  const b = adapted.surface;
  if (a.type !== b.type || a.node !== b.node || a.sense !== b.sense || a.r !== b.r || a.R !== b.R || a.angle !== b.angle) {
    return false;
  }
  if (!["a", "x", a.c ? "c" : "p"].every((key) => a[key].every((v, i) => v === b[key]?.[i]))) return false;
  const uses = adapted.loops[0].coedges;
  return uses.length === raw.uses.length && raw.uses.every((use, i) =>
    use.edge === uses[i].edge && use.sense === uses[i].sense);
}

function transverseSphereAxis(output, face, native) {
  if (face.id !== native.id || face.loops.length !== 1 || face.loops[0].coedges.length !== 3) return null;
  const { surface } = native;
  const sides = [];
  const starts = [];
  for (const [i, use] of face.loops[0].coedges.entries()) {
    const edge = output.edges.get(use.edge);
    const raw = native.uses[i];
    const trim = native.edges.get(raw.edge);
    if (edge?.source !== raw.edge || use.sense !== raw.sense || !edge.v || edge.curve?.type !== "circle" ||
        trim.curve.type !== "circle" || edge.v[0] !== trim.v[0] || edge.v[1] !== trim.v[1] ||
        edge.pcurves?.length || !(dist(edge.curve.c, surface.c) / surface.r <= 1e-10) ||
        !(Math.abs(edge.curve.r - surface.r) / surface.r <= 1e-10) ||
        !(Math.abs(edge.t1 - edge.t0) < Math.PI - ANGLE_EPSILON)) return null;
    const phase = edge.t0 - trim.t0;
    if (!(Math.abs(Math.atan2(Math.sin(phase), Math.cos(phase))) <= ANGLE_EPSILON) ||
        !(Math.abs((edge.t1 - edge.t0) - (trim.t1 - trim.t0)) <= ANGLE_EPSILON)) return null;
    const [start, end] = use.sense ? edge.v : [...edge.v].reverse();
    const point = (id) => output.vertices.get(id)?.p;
    if (!point(start) || !point(end) ||
        !(dist(point(edge.v[0]), curvePoint(edge.curve, edge.t0)) <= POSITION_EPSILON_METRES) ||
        !(dist(point(edge.v[1]), curvePoint(edge.curve, edge.t1)) <= POSITION_EPSILON_METRES)) return null;
    const a = unit(sub(point(start), surface.c));
    const b = unit(sub(point(end), surface.c));
    const inward = mul(unit(cross(a, b)), native.sameSense ? 1 : -1);
    const alignment = dot(inward, edge.curve.n);
    if (!(Math.abs(alignment) >= 1 - ANGLE_EPSILON)) return null;
    const normal = mul(edge.curve.n, Math.sign(alignment));
    const offset = dot(sub(edge.curve.c, surface.c), normal) / surface.r;
    sides.push({ normal, offset });
    starts.push(a);
  }
  const center = unit(starts.reduce((sum, vertex) => add(sum, vertex), [0, 0, 0]));
  if (!sides.every(({ normal, offset }) => dot(normal, center) - offset > 1e-7) ||
      !starts.some((vertex) => Math.abs(dot(vertex, surface.a)) > 1 - 1e-12)) return null;
  const axis = unit(cross(surface.a, surface.x));
  const outside = (pole) => sides.some(({ normal, offset }) => dot(normal, pole) - offset < -1e-7);
  return outside(axis) && outside(mul(axis, -1)) ? axis : null;
}

function withAnalyticTrimCharts(native, reader) {
  if (native.bodies.length !== 1 || native.bodies[0].type !== "solid") return null;
  const resolved = resolve(native);
  const { maxError, maxEdgeGap } = resolved.report;
  if (!Number.isFinite(maxError) || maxError > 1e-6 || !Number.isFinite(maxEdgeGap)) return null;
  const facesById = new Map(resolved.faces.map((face) => [face.id, face]));
  const kept = new Map();
  const triangles = new Map();
  try {
    for (const node of reader.nodes) {
      if (node.type !== FACE) continue;
      const raw = readAnalyticFace(reader.read, node.index, native.edges, resolved.edges);
      if (!raw || !sameFace(raw, facesById.get(raw.id))) continue;
      if (raw.surface.type === "sphere") {
        if (raw.uses.length === 3) triangles.set(raw.id, raw);
        continue;
      }
      if (!avoidsSeam(raw)) continue;
      // STEP assembly keeps the resolved edge parameters. Certify those
      // intervals too, since equal endpoints can delimit different arcs.
      const outputEdges = new Map(raw.uses.map(({ edge }) => [edge, resolved.edges.get(edge)]));
      if (avoidsSeam({ ...raw, edges: outputEdges })) kept.set(raw.id, raw.surface);
    }
  } catch (error) {
    if (error instanceof InvalidNativeRecord) return null;
    throw error;
  }
  if (!kept.size && !triangles.size) return null;
  const faces = resolved.faces.map((face) => kept.has(face.id)
    ? { ...face, surface: { type: "bounded-analytic-chart" } } : face);
  const output = split({ ...resolved, faces });
  let reframed = 0;
  for (const face of output.faces) {
    if (kept.has(face.id)) face.surface = kept.get(face.id);
    const triangle = triangles.get(face.source);
    const axis = triangle && transverseSphereAxis(output, face, triangle);
    if (axis) {
      face.surface = { ...triangle.surface, a: axis };
      reframed++;
    }
  }
  if (!kept.size && !reframed) return null;
  const uncertainty = Math.max(1e-5, maxError * 1000, maxEdgeGap * 1000);
  return { model: output, count: kept.size, reframed, uncertainty };
}

module.exports = { withAnalyticTrimCharts };
