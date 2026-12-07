const { add, dist, dot, mul, norm, sub, surfaceEval } = require("sldprt/src/geom/eval");
const { InvalidNativeRecord, nativeReader, recordLayouts } = require("./native-record-reader");

const SCHEMA = "SCH_3701250_37102_13006";
const EDGE = 16;
const INTERSECTION = 38;
const CYLINDER = 51;
const TORUS = 54;
const INTERSECTION_DATA = 204;
const GEOMETRY = "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c";
const LAYOUTS = recordLayouts({
  [EDGE]: "node_id:d attributes_groups:p tolerance:f fin:p previous:p next:p curve:p next_on_curve:p previous_on_curve:p owner:p",
  [INTERSECTION]: GEOMETRY + " surface:p:2 chart:p start:p end:p intersection_data:p",
  [CYLINDER]: GEOMETRY + " pvec:v axis:v radius:f x_axis:v",
  [TORUS]: GEOMETRY + " centre:v axis:v major_radius:f minor_radius:f x_axis:v",
  [INTERSECTION_DATA]: "uv_type:u values:f:*",
});
const TURN = 2 * Math.PI;
const AXIS_EPSILON = 1e-12;
const CHART_EPSILON_METRES = 1e-8;

function unitFrame(axis, x) {
  return Math.abs(norm(axis) - 1) < AXIS_EPSILON && Math.abs(norm(x) - 1) < AXIS_EPSILON &&
    Math.abs(dot(axis, x)) < AXIS_EPSILON;
}

function readSupports(c, t) {
  if (!c || !t || !unitFrame(c.axis, c.x_axis) || !unitFrame(t.axis, t.x_axis) ||
      c.radius <= 0 || t.minor_radius <= c.radius || t.major_radius <= t.minor_radius) return null;
  const toCylinder = sub(c.pvec, t.centre);
  if (Math.abs(dot(c.axis, t.axis)) > AXIS_EPSILON ||
      Math.abs(dot(c.x_axis, t.axis)) < 1 - AXIS_EPSILON ||
      Math.abs(dot(c.axis, t.x_axis)) < 1 - AXIS_EPSILON ||
      Math.abs(dot(toCylinder, t.axis)) > AXIS_EPSILON) return null;
  const alongCylinder = mul(c.axis, dot(toCylinder, c.axis));
  const lateral = norm(sub(toCylinder, alongCylinder));
  const farthestHeight = Math.abs(dot(toCylinder, t.axis)) + c.radius;
  if (!(lateral + c.radius < t.major_radius - t.minor_radius && farthestHeight < t.minor_radius)) return null;
  return {
    cylinder: { type: "cylinder", p: c.pvec, a: c.axis, x: c.x_axis, r: c.radius, node: c.node_id },
    torus: { type: "torus", c: t.centre, a: t.axis, x: t.x_axis, R: t.major_radius, r: t.minor_radius, node: t.node_id },
  };
}

function pointOnIntersection({ cylinder, torus, side }, parameter) {
  const point = surfaceEval(cylinder, parameter, 0).p;
  const delta = sub(point, torus.c);
  const height = dot(delta, torus.a);
  const alongCylinder = dot(delta, cylinder.a);
  const lateral = sub(sub(delta, mul(torus.a, height)), mul(cylinder.a, alongCylinder));
  const heightFraction = height / torus.r;
  const radial = torus.R - torus.r * Math.sqrt(1 - heightFraction ** 2);
  const lateralFraction = norm(lateral) / radial;
  const offset = side * radial * Math.sqrt(1 - lateralFraction ** 2) - alongCylinder;
  return add(point, mul(cylinder.a, offset));
}

function validateChart(supports, values) {
  if (!values || values.length < 20 || values.length % 4 !== 0) return null;
  const { cylinder, torus } = supports;
  let side;
  let firstPoint;
  let lastPoint;
  let previous;
  let direction;
  let winding = 0;
  for (let i = 0; i < values.length; i += 4) {
    const [u, v, torusU, torusV] = values.slice(i, i + 4);
    if (Math.abs(u) > 4 * TURN || Math.abs(torusU) > 4 * TURN || Math.abs(torusV) > 4 * TURN) return null;
    const point = surfaceEval(cylinder, u, v).p;
    const onTorus = surfaceEval(torus, torusU, torusV).p;
    const delta = sub(point, torus.c);
    const radial = norm(sub(delta, mul(torus.a, dot(delta, torus.a))));
    const branch = Math.sign(dot(delta, cylinder.a));
    side ??= branch;
    if (!side || branch !== side || !(radial < torus.R) || !(dist(point, onTorus) <= CHART_EPSILON_METRES) ||
        !(dist(point, pointOnIntersection({ cylinder, torus, side }, u)) <= CHART_EPSILON_METRES)) return null;
    if (previous !== undefined) {
      const angle = Math.atan2(Math.sin(u - previous), Math.cos(u - previous));
      direction ??= Math.sign(angle);
      if (!direction || direction !== Math.sign(angle) || Math.abs(angle) >= Math.PI / 2) return null;
      winding += angle;
    }
    previous = u;
    firstPoint ??= point;
    lastPoint = point;
  }
  if (!(dist(firstPoint, lastPoint) <= CHART_EPSILON_METRES && Math.abs(Math.abs(winding) - TURN) <= 1e-5)) return null;
  return { ...supports, side, direction };
}

function readIntersectionRings(part, brep) {
  const reader = nativeReader(part, brep, SCHEMA, LAYOUTS);
  if (!reader) return null;
  const { read, nodes } = reader;
  const rings = new Map();
  try {
    for (const node of nodes) {
      if (node.type !== EDGE) continue;
      const edge = read(node.index, EDGE);
      const intersection = read(edge.curve, INTERSECTION);
      if (!intersection || intersection.owner !== node.index || !intersection.start ||
          intersection.start !== intersection.end) continue;
      const [cylinder, torus] = intersection.surface;
      const supports = readSupports(read(cylinder, CYLINDER), read(torus, TORUS));
      const data = read(intersection.intersection_data, INTERSECTION_DATA);
      if (!supports || data?.uv_type !== 4) continue;
      const ring = validateChart(supports, data.values);
      if (!ring) continue;
      if (rings.has(edge.node_id)) return null;
      rings.set(edge.node_id, { ...ring, curveId: intersection.node_id });
    }
  } catch (error) {
    if (error instanceof InvalidNativeRecord) return null;
    throw error;
  }
  return rings.size ? rings : null;
}

module.exports = { pointOnIntersection, readIntersectionRings };
