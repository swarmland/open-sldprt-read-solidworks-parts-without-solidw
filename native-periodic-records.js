const { dot, norm, unit } = require("sldprt/src/geom/eval");
const { InvalidNativeRecord, nativeReader, recordLayouts } = require("./native-record-reader");

const FACE = 14;
const LOOP = 15;
const EDGE = 16;
const FIN = 17;
const CIRCLE = 31;
const CYLINDER = 51;
const CONE = 52;
const SCHEMA = "SCH_3301255_33103_13006";
const LAYOUTS = recordLayouts({
  [FACE]: "node_id:d attributes_groups:p tolerance:f next:p previous:p loop:p shell:p surface:p sense:c next_on_surface:p previous_on_surface:p next_front:p previous_front:p front_shell:p",
  [LOOP]: "node_id:d attributes_groups:p fin:p face:p next:p",
  [EDGE]: "node_id:d attributes_groups:p tolerance:f fin:p previous:p next:p curve:p next_on_curve:p previous_on_curve:p owner:p",
  [FIN]: "attributes_groups:p loop:p forward:p backward:p vertex:p other:p edge:p curve:p next_at_vx:p sense:c",
  [CIRCLE]: "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c centre:v normal:v x_axis:v radius:f",
  [CYLINDER]: "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c pvec:v axis:v radius:f x_axis:v",
  [CONE]: "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c pvec:v axis:v radius:f sin_half_angle:f cos_half_angle:f x_axis:v",
});

function isSense(value) {
  return value === "+" || value === "-";
}

function validFrame(axis, x) {
  return Math.abs(norm(axis) - 1) < 1e-10 && Math.abs(norm(x) - 1) < 1e-10 &&
    Math.abs(dot(axis, x)) < 1e-10;
}

function readRing(read, loopIndex, loop) {
  const fin = read(loop.fin, FIN);
  if (!fin || fin.loop !== loopIndex || fin.forward !== loop.fin || fin.backward !== loop.fin ||
      fin.vertex || fin.curve || !isSense(fin.sense)) return null;
  const other = read(fin.other, FIN);
  const edge = read(fin.edge, EDGE);
  const forward = fin.sense === "+";
  if (!edge || !other || other.vertex || other.edge !== fin.edge || other.other !== loop.fin ||
      other.sense !== (forward ? "-" : "+") || edge.fin !== (forward ? loop.fin : fin.other)) return null;
  const circle = read(edge.curve, CIRCLE);
  if (!circle || circle.owner !== fin.edge || !isSense(circle.sense) || circle.radius <= 0 ||
      !validFrame(circle.normal, circle.x_axis)) return null;
  return {
    id: edge.node_id,
    sense: forward,
    curveForward: circle.sense === "+",
    curve: { type: "circle", c: circle.centre, n: unit(circle.normal), x: unit(circle.x_axis),
      r: circle.radius, node: circle.node_id },
  };
}

function ownsSupport(read, index, face, support) {
  if (support.owner === index) return true;
  // In a two-face support cycle both links name the same neighbor.
  // Verify both directions before accepting the non-owner face.
  if (face.next_on_surface !== support.owner || face.previous_on_surface !== support.owner) return false;
  const owner = read(support.owner, FACE);
  return owner?.surface === face.surface && owner.next_on_surface === index && owner.previous_on_surface === index;
}

function readPeriodicRings(part, brep) {
  const reader = nativeReader(part, brep, SCHEMA, LAYOUTS);
  if (!reader) return null;
  const { read, nodes } = reader;
  const candidates = new Map();
  try {
    for (const { index, type } of nodes) {
      if (type !== FACE) continue;
      const face = read(index, FACE);
      const cylinder = read(face.surface, CYLINDER);
      const cone = !cylinder && read(face.surface, CONE);
      const support = cylinder || cone;
      if (!support || !ownsSupport(read, index, face, support) || !isSense(face.sense) || !isSense(support.sense) ||
          support.radius <= 0 || !validFrame(support.axis, support.x_axis)) continue;
      const first = read(face.loop, LOOP);
      const second = first && read(first.next, LOOP);
      if (!second || first.face !== index || second.face !== index || second.next) continue;
      const a = readRing(read, face.loop, first);
      const b = readRing(read, first.next, second);
      if (!a || !b || a.id === b.id) continue;
      const surface = { type: cone ? "cone" : "cylinder", p: support.pvec, a: unit(support.axis),
        x: unit(support.x_axis), r: support.radius, node: support.node_id, sense: support.sense === "+" ? 1 : -1 };
      if (cone) {
        if (Math.abs(Math.hypot(cone.sin_half_angle, cone.cos_half_angle) - 1) > 1e-10 ||
            cone.sin_half_angle <= 0 || cone.cos_half_angle <= 0) continue;
        surface.angle = Math.atan2(cone.sin_half_angle, cone.cos_half_angle);
      }
      if (candidates.has(face.node_id)) return null;
      candidates.set(face.node_id, { surface, rings: [a, b], sameSense: face.sense === support.sense });
    }
  } catch (error) {
    if (error instanceof InvalidNativeRecord) return null;
    throw error;
  }
  return candidates.size ? candidates : null;
}

module.exports = { readPeriodicRings };
