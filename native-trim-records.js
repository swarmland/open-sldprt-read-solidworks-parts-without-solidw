const { cross, curvePoint, dist, dot, norm, sub, unit } = require("sldprt/src/geom/eval");
const { nativeReader, recordLayouts } = require("./native-record-reader");

const SCHEMA = "SCH_3101278_31100_13006";
const FACE = 14;
const LOOP = 15;
const EDGE = 16;
const FIN = 17;
const VERTEX = 18;
const POINT = 29;
const LINE = 30;
const CIRCLE = 31;
const INTERSECTION = 38;
const CYLINDER = 51;
const CONE = 52;
const SPHERE = 53;
const TORUS = 54;
const GEOMETRY = "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c";
const LAYOUTS = recordLayouts({
  [FACE]: "node_id:d attributes_groups:p tolerance:f next:p previous:p loop:p shell:p surface:p sense:c next_on_surface:p previous_on_surface:p next_front:p previous_front:p front_shell:p",
  [LOOP]: "node_id:d attributes_groups:p fin:p face:p next:p",
  [EDGE]: "node_id:d attributes_groups:p tolerance:f fin:p previous:p next:p curve:p next_on_curve:p previous_on_curve:p owner:p",
  [FIN]: "attributes_groups:p loop:p forward:p backward:p vertex:p other:p edge:p curve:p next_at_vx:p sense:c",
  [VERTEX]: "node_id:d attributes_groups:p fin:p previous:p next:p point:p tolerance:f owner:p",
  [POINT]: "node_id:d attributes_groups:p owner:p next:p previous:p pvec:v",
  [LINE]: GEOMETRY + " pvec:v direction:v",
  [CIRCLE]: GEOMETRY + " centre:v normal:v x_axis:v radius:f",
  [INTERSECTION]: GEOMETRY + " surface:p:2 chart:p start:p end:p intersection_data:p",
  [CYLINDER]: GEOMETRY + " pvec:v axis:v radius:f x_axis:v",
  [CONE]: GEOMETRY + " pvec:v axis:v radius:f sin_half_angle:f cos_half_angle:f x_axis:v",
  [SPHERE]: GEOMETRY + " centre:v radius:f axis:v x_axis:v",
  [TORUS]: GEOMETRY + " centre:v axis:v major_radius:f minor_radius:f x_axis:v",
});
const TURN = 2 * Math.PI;
const POSITION_EPSILON_METRES = 1e-10;
const ANGLE_EPSILON = 1e-12;
const hasSense = (value) => value === "+" || value === "-";
const isUnit = (direction) => Math.abs(norm(direction) - 1) < 1e-10;

function supportedFrame(axis, radial) {
  return isUnit(axis) && isUnit(radial) && Math.abs(dot(axis, radial)) < 1e-10;
}

function analyticSupport(read, index) {
  for (const [code, type] of [[CYLINDER, "cylinder"], [CONE, "cone"], [SPHERE, "sphere"], [TORUS, "torus"]]) {
    const raw = read(index, code);
    if (!raw) continue;
    if (!hasSense(raw.sense) || !supportedFrame(raw.axis, raw.x_axis)) return null;
    const base = { type, node: raw.node_id, a: unit(raw.axis), x: unit(raw.x_axis), sense: raw.sense === "+" ? 1 : -1 };
    if (type === "torus") {
      if (!(raw.major_radius > raw.minor_radius && raw.minor_radius > 0)) return null;
      return { ...base, c: raw.centre, R: raw.major_radius, r: raw.minor_radius };
    }
    if (raw.radius <= 0) return null;
    if (type === "sphere") return { ...base, c: raw.centre, r: raw.radius };
    const surface = { ...base, p: raw.pvec, r: raw.radius };
    if (type === "cone") {
      if (raw.sin_half_angle <= 0 || raw.cos_half_angle <= 0 ||
          Math.abs(Math.hypot(raw.sin_half_angle, raw.cos_half_angle) - 1) >= 1e-10) return null;
      surface.angle = Math.atan2(raw.sin_half_angle, raw.cos_half_angle);
    }
    return surface;
  }
  return null;
}

function readVertex(read, index) {
  const vertex = read(index, VERTEX);
  const point = vertex && read(vertex.point, POINT);
  return point?.owner === index ? { id: vertex.node_id, p: point.pvec } : null;
}

function analyticTrim(read, index, start, end) {
  const circle = read(index, CIRCLE);
  if (circle) {
    if (!hasSense(circle.sense) || !supportedFrame(circle.normal, circle.x_axis) || circle.radius <= 0) return null;
    const curve = { type: "circle", node: circle.node_id, c: circle.centre, n: unit(circle.normal),
      x: unit(circle.x_axis), r: circle.radius };
    const y = cross(curve.n, curve.x);
    const phase = (point) => {
      const radial = sub(point, curve.c);
      return Math.atan2(dot(radial, y), dot(radial, curve.x));
    };
    const t0 = phase(start);
    let t1 = phase(end);
    if (circle.sense === "+" && t1 <= t0) t1 += TURN;
    if (circle.sense === "-" && t1 >= t0) t1 -= TURN;
    return { curve, t0, t1 };
  }

  const line = read(index, LINE);
  if (!line || !hasSense(line.sense) || !isUnit(line.direction)) return null;
  const curve = { type: "line", node: line.node_id, p: line.pvec, d: unit(line.direction) };
  const t0 = dot(sub(start, curve.p), curve.d);
  const t1 = dot(sub(end, curve.p), curve.d);
  return (t1 > t0) === (line.sense === "+") ? { curve, t0, t1 } : null;
}

function sameInterval(native, adapted) {
  if (native.curve.type === "circle") {
    const phase = native.t0 - adapted.t0;
    const spanError = (native.t1 - native.t0) - (adapted.t1 - adapted.t0);
    return Math.abs(Math.atan2(Math.sin(phase), Math.cos(phase))) <= ANGLE_EPSILON &&
      Math.abs(spanError) <= ANGLE_EPSILON;
  }
  return Math.abs(native.t0 - adapted.t0) <= POSITION_EPSILON_METRES &&
    Math.abs(native.t1 - adapted.t1) <= POSITION_EPSILON_METRES;
}

function trimEdge(read, raw, nativeEdges, resolvedEdges) {
  const fin = read(raw.fin, FIN);
  const other = fin && read(fin.other, FIN);
  if (fin?.sense !== "+" || other?.sense !== "-" || other.other !== raw.fin || fin.curve || other.curve) return null;
  const start = readVertex(read, other.vertex);
  const end = readVertex(read, fin.vertex);
  if (!start || !end || start.id === end.id || !(dist(start.p, end.p) > POSITION_EPSILON_METRES)) return null;

  const resolved = resolvedEdges.get(raw.node_id);
  if (resolved?.v?.[0] !== start.id || resolved.v[1] !== end.id || resolved.pcurves?.length) return null;
  const intersection = read(raw.curve, INTERSECTION);
  let trim;
  if (intersection) {
    const native = nativeEdges.get(raw.node_id);
    if (!hasSense(intersection.sense) || native?.curve?.type !== "intersection" ||
        native.curve.node !== intersection.node_id || resolved.curve?.type !== "bspline" ||
        !Number.isFinite(resolved.fit) || resolved.fit > 1e-6) return null;
    // The fit already represents this same native intersection. Only use its
    // control hull as a conservative seam-exclusion bound.
    trim = { curve: resolved.curve, t0: resolved.t0, t1: resolved.t1, fit: resolved.fit };
  } else {
    trim = analyticTrim(read, raw.curve, start.p, end.p);
    if (trim && (trim.curve.type !== resolved.curve?.type || trim.curve.node !== resolved.curve.node ||
        !sameInterval(trim, resolved))) return null;
  }
  if (!trim || !Number.isFinite(trim.t0) || !Number.isFinite(trim.t1) ||
      !(dist(start.p, curvePoint(trim.curve, trim.t0)) <= POSITION_EPSILON_METRES) ||
      !(dist(end.p, curvePoint(trim.curve, trim.t1)) <= POSITION_EPSILON_METRES)) return null;
  return { ...trim, id: raw.node_id, v: [start.id, end.id] };
}

function readAnalyticFace(read, index, nativeEdges, resolvedEdges) {
  const face = read(index, FACE);
  const surface = analyticSupport(read, face.surface);
  const loop = read(face.loop, LOOP);
  if (!surface || !hasSense(face.sense) || !loop || loop.face !== index || loop.next) return null;

  const uses = [];
  const edges = new Map();
  const visited = new Set();
  let current = loop.fin;
  let previous;
  do {
    if (visited.size >= 64 || visited.has(current)) return null;
    const fin = read(current, FIN);
    if (!fin || fin.loop !== face.loop || !hasSense(fin.sense) ||
        (previous !== undefined && fin.backward !== previous)) return null;
    const opposite = read(fin.other, FIN);
    const raw = read(fin.edge, EDGE);
    const sense = fin.sense === "+";
    if (!opposite || opposite.edge !== fin.edge || opposite.other !== current ||
        opposite.sense !== (sense ? "-" : "+") || raw?.fin !== (sense ? current : fin.other)) return null;
    const edge = trimEdge(read, raw, nativeEdges, resolvedEdges);
    if (!edge || edges.has(edge.id)) return null;
    edges.set(edge.id, edge);
    uses.push({ edge: edge.id, sense });
    visited.add(current);
    previous = current;
    current = fin.forward;
  } while (current !== loop.fin);

  if (read(loop.fin, FIN).backward !== previous || uses.some(({ edge, sense }, i) => {
    const next = uses[(i + 1) % uses.length];
    return edges.get(edge).v[sense ? 1 : 0] !== edges.get(next.edge).v[next.sense ? 0 : 1];
  })) return null;

  return { id: face.node_id, surface, sameSense: (face.sense === "+") === (surface.sense > 0), uses, edges };
}

function nativeTrimReader(part, brep) {
  return nativeReader(part, brep, SCHEMA, LAYOUTS);
}

module.exports = { FACE, nativeTrimReader, readAnalyticFace };
