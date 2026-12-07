const { add, dist, dot, mul, norm, sub, unit } = require("sldprt/src/geom/eval");
const { InvalidNativeRecord, nativeReader, recordLayouts } = require("./native-record-reader");

const SCHEMAS = new Set(["SCH_3101278_31100_13006", "SCH_3701250_37102_13006"]);
const FACE = 14;
const VERTICES = 45;
const SWEPT_SURF = 67;
const MULTIPLICITIES = 127;
const KNOTS = 128;
const B_CURVE = 134;
const NURBS_CURVE = 136;
const GEOMETRY = "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c";
const LAYOUTS = recordLayouts({
  [FACE]: "node_id:d attributes_groups:p tolerance:f next:p previous:p loop:p shell:p surface:p sense:c next_on_surface:p previous_on_surface:p next_front:p previous_front:p front_shell:p",
  [VERTICES]: "vertices:f:*",
  [SWEPT_SURF]: GEOMETRY + " section:p sweep:v scale:f",
  [MULTIPLICITIES]: "mult:n:*",
  [KNOTS]: "knots:f:*",
  [B_CURVE]: GEOMETRY + " nurbs:p data:p",
  [NURBS_CURVE]: "degree:n n_vertices:d vertex_dim:n n_knots:d knot_type:u periodic:l closed:l rational:l curve_form:u bspline_vertices:p knot_mult:p knots:p",
});
const POSITION_EPSILON_METRES = 1e-10;
const PARAMETER_EPSILON = 1e-12;
const UNSPECIFIED_NATIVE_SCALAR = -3.14158e13;

function readSection(read, index) {
  const record = read(index, B_CURVE);
  if (!record || record.sense !== "+") return null;
  const curve = read(record.nurbs, NURBS_CURVE);
  if (!curve || curve.degree < 1 || curve.degree > 8 || curve.n_vertices <= curve.degree ||
      curve.periodic || curve.closed || curve.vertex_dim !== (curve.rational ? 4 : 3)) return null;
  const coordinates = read(curve.bspline_vertices, VERTICES)?.vertices;
  const multiplicities = read(curve.knot_mult, MULTIPLICITIES)?.mult;
  const distinctKnots = read(curve.knots, KNOTS)?.knots;
  if (coordinates?.length !== curve.n_vertices * curve.vertex_dim ||
      multiplicities?.length !== curve.n_knots || distinctKnots?.length !== curve.n_knots) return null;
  if (multiplicities[0] !== curve.degree + 1 || multiplicities.at(-1) !== curve.degree + 1) return null;

  const control = [];
  const weights = [];
  for (let i = 0; i < coordinates.length; i += curve.vertex_dim) {
    const weight = curve.rational ? coordinates[i + 3] : 1;
    if (weight <= 0) return null;
    const point = coordinates.slice(i, i + 3).map((value) => value / weight);
    if (!point.every(Number.isFinite)) return null;
    control.push(point);
    weights.push(weight);
  }
  const knots = [];
  for (const [i, multiplicity] of multiplicities.entries()) {
    if (multiplicity < 1 || multiplicity > curve.degree + 1 ||
        (i && distinctKnots[i] <= distinctKnots[i - 1])) return null;
    knots.push(...Array(multiplicity).fill(distinctKnots[i]));
  }
  if (knots.length !== control.length + curve.degree + 1) return null;
  return { degree: curve.degree, ctrl: control, knots, weights: curve.rational ? weights : undefined, node: record.node_id };
}

function readRuledSweeps(part, brep) {
  const schema = brep.parsed.header?.schema;
  if (!SCHEMAS.has(schema)) return null;
  const reader = nativeReader(part, brep, schema, LAYOUTS);
  if (!reader) return null;
  const { read, nodes } = reader;
  const sweeps = new Map();
  try {
    for (const node of nodes) {
      if (node.type !== SWEPT_SURF) continue;
      const support = read(node.index, SWEPT_SURF);
      if (support.sense !== "+" || Math.abs(norm(support.sweep) - 1) > PARAMETER_EPSILON) continue;
      const face = read(support.owner, FACE);
      const curve = readSection(read, support.section);
      if (!face || face.surface !== node.index || !curve) continue;
      if (sweeps.has(face.node_id)) return null;
      const scale = support.scale === UNSPECIFIED_NATIVE_SCALAR ? null : support.scale;
      sweeps.set(face.node_id, { surfaceId: support.node_id, direction: unit(support.sweep), scale, curve });
    }
  } catch (error) {
    if (error instanceof InvalidNativeRecord) return null;
    throw error;
  }
  return sweeps.size ? sweeps : null;
}

function translatedRail(rail, section, origin, direction) {
  if (rail.degree !== section.degree || rail.ctrl.length !== section.ctrl.length ||
      rail.knots.length !== section.knots.length) return null;
  const height = dot(sub(rail.ctrl[0], origin), direction);
  const shift = mul(direction, height);
  const equalWeights = rail.ctrl.every((_, i) => {
    const current = rail.weights?.[i] ?? 1;
    const saved = section.weights?.[i] ?? 1;
    return current > 0 && current === saved;
  });
  if (!rail.ctrl.every((point, i) => dist(point, add(section.ctrl[i], shift)) <= POSITION_EPSILON_METRES) ||
      !rail.knots.every((knot, i) => knot === section.knots[i]) || !equalWeights) return null;
  return height;
}

function boundedRuledSurface(model, face, sweep) {
  const { surface, loops } = face;
  const { direction, curve, surfaceId, scale } = sweep;
  if (surface?.type !== "swept" || surface.node !== surfaceId || surface.scale !== scale || surface.curve?.node !== curve.node ||
      !surface.d || !(dist(direction, surface.d) <= PARAMETER_EPSILON) ||
      loops.length !== 1 || loops[0].coedges.length !== 4) return null;

  const origin = curve.ctrl[0];
  const height = (point) => dot(sub(point, origin), direction);
  if (!curve.ctrl.every((point) => Math.abs(height(point)) <= POSITION_EPSILON_METRES)) return null;
  const edges = loops[0].coedges.map(({ edge }) => model.edges.get(edge));
  if (edges.some((edge) => !edge?.v || !edge.curve || edge.v[0] === edge.v[1] || edge.tolerant || edge.pcurves?.length)) {
    return null;
  }
  const vertices = edges.flatMap((edge) => edge.v.map((id) => model.vertices.get(id)?.p));
  if (vertices.some((point) => !point?.every(Number.isFinite))) return null;
  const heights = vertices.map(height);
  const low = Math.min(...heights);
  const high = Math.max(...heights);
  if (!(high - low > POSITION_EPSILON_METRES) ||
      !heights.every((h) => Math.min(Math.abs(h - low), Math.abs(h - high)) <= POSITION_EPSILON_METRES)) return null;

  const rails = edges.filter((edge) => edge.curve.type === "bspline");
  const spans = edges.filter((edge) => edge.curve.type === "line" &&
    Math.abs(dot(unit(edge.curve.d), direction)) >= 1 - PARAMETER_EPSILON);
  if (rails.length !== 2 || spans.length !== 2) return null;
  const railHeights = rails.map((edge) => translatedRail(edge.curve, curve, origin, direction));
  if (railHeights.some((value) => value === null)) return null;
  const [first, second] = railHeights.sort((a, b) => a - b);
  if (!(Math.abs(first - low) <= POSITION_EPSILON_METRES && Math.abs(second - high) <= POSITION_EPSILON_METRES)) return null;
  return {
    type: "bspline", du: curve.degree, dv: 1, ku: curve.knots, kv: [0, 0, 1, 1],
    ctrl: curve.ctrl.map((point) => [add(point, mul(direction, low)), add(point, mul(direction, high))]),
    weights: curve.weights?.map((weight) => [weight, weight]),
  };
}

function withRuledSweeps(model, sweeps) {
  let count = 0;
  const faces = model.faces.map((face) => {
    const sweep = sweeps.get(face.id);
    if (!sweep) return face;
    const surface = boundedRuledSurface(model, face, sweep);
    if (!surface) return face;
    count++;
    return { ...face, surface };
  });
  return count ? { model: { ...model, faces }, count } : null;
}

module.exports = { readRuledSweeps, withRuledSweeps };
