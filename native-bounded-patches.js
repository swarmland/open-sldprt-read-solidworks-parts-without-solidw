const { resolve } = require("sldprt/src/brep/procedural");
const { split } = require("sldprt/src/brep/split");
const { add, cross, curvePoint, dist, dot, mul, norm, sub } = require("sldprt/src/geom/eval");
const { InvalidNativeRecord, nativeReader, recordLayouts } = require("./native-record-reader");

const SCHEMA = "SCH_3401254_34101_13006";
const SHELL = 13;
const FACE = 14;
const CYLINDER = 51;
const TORUS = 54;
const GEOMETRY = "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c";
const LAYOUTS = recordLayouts({
  [SHELL]: "node_id:d attributes_groups:p body:p next:p face:p edge:p vertex:p region:p front_face:p",
  [FACE]: "node_id:d attributes_groups:p tolerance:f next:p previous:p loop:p shell:p surface:p sense:c next_on_surface:p previous_on_surface:p next_front:p previous_front:p front_shell:p",
  [CYLINDER]: GEOMETRY + " pvec:v axis:v radius:f x_axis:v",
  [TORUS]: GEOMETRY + " centre:v axis:v major_radius:f minor_radius:f x_axis:v",
});
const POSITION_EPSILON_METRES = 1e-10;
const ANGLE_EPSILON = 1e-9;
const near = (a, b) => dist(a, b) <= POSITION_EPSILON_METRES;
const close = (a, b) => Math.abs(a - b) <= POSITION_EPSILON_METRES;
const parallel = (a, b) => Math.abs(dot(a, b)) >= 1 - ANGLE_EPSILON;
const identity = (body, id) => `${body}:${id}`;

function readBoundedSupports(part, brep) {
  const reader = nativeReader(part, brep, SCHEMA, LAYOUTS);
  if (!reader) return null;
  const { read, nodes } = reader;
  const supports = new Map();
  try {
    for (const node of nodes) {
      if (node.type !== FACE) continue;
      const face = read(node.index, FACE);
      const cylinder = read(face.surface, CYLINDER);
      const torus = !cylinder && read(face.surface, TORUS);
      const geometry = cylinder || torus;
      if (!geometry || geometry.owner !== node.index || !["+", "-"].includes(geometry.sense)) continue;
      const body = read(face.shell, SHELL)?.body || read(face.front_shell, SHELL)?.body;
      const a = geometry.axis;
      const x = geometry.x_axis;
      const major = cylinder ? geometry.radius : geometry.major_radius;
      if (!body || Math.abs(norm(a) - 1) > ANGLE_EPSILON || Math.abs(norm(x) - 1) > ANGLE_EPSILON ||
          Math.abs(dot(a, x)) > ANGLE_EPSILON || major <= POSITION_EPSILON_METRES ||
          (torus && (geometry.minor_radius <= POSITION_EPSILON_METRES || geometry.minor_radius >= major))) continue;
      const native = { a, x, node: geometry.node_id, sense: geometry.sense === "+" ? 1 : -1 };
      const surface = cylinder
        ? { ...native, type: "cylinder", p: geometry.pvec, r: major }
        : { ...native, type: "torus", c: geometry.centre, R: major, r: geometry.minor_radius };
      // Display IDs may repeat in different solids in the same partition.
      const key = identity(body, face.node_id);
      supports.set(key, supports.has(key) ? null : { surface, sameSense: face.sense === geometry.sense });
    }
  } catch (error) {
    if (error instanceof InvalidNativeRecord) return null;
    throw error;
  }
  return supports.size ? supports : null;
}

function ends({ curve, t0, t1 }) {
  return [curvePoint(curve, t0), curvePoint(curve, t1)];
}

function midpoint({ curve, t0, t1 }) {
  return curvePoint(curve, (t0 + t1) / 2);
}

function sweepsAngle(edge, expected) {
  return Math.abs(Math.abs(edge.t1 - edge.t0) - expected) <= ANGLE_EPSILON;
}

function containsBoundedSide(face, surface, boundary, heights, latitudes) {
  const origin = surface.c ?? surface.p;
  const y = cross(surface.a, surface.x);
  const around = (value, center) => center + Math.atan2(Math.sin(value - center), Math.cos(value - center));
  const vCenter = surface.type === "torus"
    ? Math.atan2(heights[0] + heights[1], latitudes[0].curve.r + latitudes[1].curve.r - 2 * surface.R)
    : 0;

  // These latitude and meridian arcs form straight sides in the unwrapped
  // native chart. The ordered corners identify the material side of the loop.
  const polygon = face.loops[0].coedges.map(({ sense }, i) => {
    const edge = boundary[i];
    const delta = sub(curvePoint(edge.curve, sense ? edge.t0 : edge.t1), origin);
    const radial = dot(delta, surface.x);
    const lateral = dot(delta, y);
    const height = dot(delta, surface.a);
    const u = around(Math.atan2(lateral, radial), Math.PI);
    const v = surface.type === "torus"
      ? around(Math.atan2(height, Math.hypot(radial, lateral) - surface.R), vCenter) : height;
    return [u, v];
  });
  const signedArea = polygon.reduce((sum, [u, v], i) => {
    const [nextU, nextV] = polygon[(i + 1) % polygon.length];
    return sum + u * nextV - v * nextU;
  }, 0);
  return (face.sameSense ? signedArea : -signedArea) > 0;
}

function boundedNegativeHalf(face, surface, boundary) {
  if (boundary.length !== 4 || boundary.some((edge) => !edge?.v || !edge.curve ||
      edge.v[0] === edge.v[1] || edge.pcurves?.length || !Number.isFinite(edge.t0) || !Number.isFinite(edge.t1))) {
    return false;
  }
  const orderedUses = face.loops[0].coedges;
  if (!orderedUses.every(({ sense }, i) => {
    const next = (i + 1) % orderedUses.length;
    const end = boundary[i].v[sense ? 1 : 0];
    const start = boundary[next].v[orderedUses[next].sense ? 0 : 1];
    return end === start;
  })) return false;
  const { a, x, r } = surface;
  const origin = surface.c ?? surface.p;
  const y = cross(a, x);
  const radial = (p) => dot(sub(p, origin), x);
  const lateral = (p) => dot(sub(p, origin), y);
  const height = (p) => dot(sub(p, origin), a);
  const latitudes = boundary.filter((edge) => edge.curve.type === "circle" && parallel(edge.curve.n, a));
  if (latitudes.length !== 2) return false;
  const heights = [];
  for (const edge of latitudes) {
    const h = height(edge.curve.c);
    if (!sweepsAngle(edge, Math.PI) || !ends(edge).every((p) => close(radial(p), 0)) ||
        !(radial(midpoint(edge)) < -POSITION_EPSILON_METRES) || !near(edge.curve.c, add(origin, mul(a, h)))) {
      return false;
    }
    const radiusMatches = surface.type === "cylinder" ? close(edge.curve.r, r)
      : close(Math.hypot(edge.curve.r - surface.R, h), r);
    if (!radiusMatches) return false;
    heights.push(h);
  }

  const meridians = boundary.filter((edge) => !latitudes.includes(edge));
  const sides = new Set();
  if (surface.type === "cylinder") {
    if (close(heights[0], heights[1])) return false;
    for (const edge of meridians) {
      if (edge.curve.type !== "line" || !parallel(edge.curve.d, a)) return false;
      const points = ends(edge);
      const side = Math.sign(lateral(points[0]));
      if (!points.every((p) => close(radial(p), 0) && close(lateral(p), side * r)) ||
          !heights.every((h) => points.some((p) => close(height(p), h)))) return false;
      sides.add(side);
    }
  } else {
    const outerHeight = heights.find((h) => close(Math.abs(h), r));
    if (!heights.some((h) => close(h, 0)) || outerHeight === undefined) return false;
    for (const edge of meridians) {
      const circle = edge.curve;
      if (circle.type !== "circle" || !parallel(circle.n, x) || !close(circle.r, r) ||
          !sweepsAngle(edge, Math.PI / 2)) return false;
      const side = Math.sign(lateral(circle.c));
      if (!near(circle.c, add(origin, mul(y, side * surface.R))) ||
          !(height(midpoint(edge)) * outerHeight > 0)) return false;
      const points = ends(edge);
      if (!heights.every((h) => points.some((p) => close(height(p), h)))) return false;
      sides.add(side);
    }
  }
  return sides.has(-1) && sides.has(1) && containsBoundedSide(face, surface, boundary, heights, latitudes);
}

function supportAgrees(face, record) {
  const a = face.surface;
  const b = record.surface;
  return a.type === b.type && a.node === b.node && a.sense === b.sense && face.sameSense === record.sameSense &&
    near(a.p ?? a.c, b.p ?? b.c) && near(a.a, b.a) && near(a.x, b.x) &&
    close(a.r, b.r) && (a.type === "cylinder" || close(a.R, b.R));
}

function withBoundedPatches(model, supports) {
  const resolved = resolve(model);
  const { fittedCurves, fittedSurfaces, pcurveEdges, tolerantEdges, maxError, maxEdgeGap } = resolved.report;
  if (fittedCurves || fittedSurfaces || pcurveEdges || tolerantEdges || maxError || maxEdgeGap) return null;
  const nativeFaces = new Map(model.faces.map((face) => [face.id, face]));
  const kept = new Map();
  const faces = resolved.faces.map((face) => {
    const original = nativeFaces.get(face.id);
    const record = original && supports.get(identity(original.body, original.displayId));
    if (!record || face.loops.length !== 1 || !supportAgrees(face, record) ||
        !boundedNegativeHalf(face, record.surface, face.loops[0].coedges.map(({ edge }) => resolved.edges.get(edge)))) {
      return face;
    }
    kept.set(face.id, record.surface);
    return { ...face, surface: { type: "bounded-native-patch" } };
  });
  if (!kept.size) return null;
  const output = split({ ...resolved, faces });
  for (const face of output.faces) {
    if (kept.has(face.id)) face.surface = kept.get(face.id);
  }
  return { model: output, count: kept.size };
}

module.exports = { readBoundedSupports, withBoundedPatches };
