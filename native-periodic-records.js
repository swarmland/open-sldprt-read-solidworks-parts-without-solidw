const { parasolid } = require("sldprt");
const { dot, norm, unit } = require("sldprt/src/geom/eval");

const FACE = 14;
const LOOP = 15;
const EDGE = 16;
const FIN = 17;
const CIRCLE = 31;
const CYLINDER = 51;
const CONE = 52;
const SCHEMA = "SCH_3301255_33103_13006";
const LAYOUTS = new Map(Object.entries({
  [FACE]: "node_id:d attributes_groups:p tolerance:f next:p previous:p loop:p shell:p surface:p sense:c next_on_surface:p previous_on_surface:p next_front:p previous_front:p front_shell:p",
  [LOOP]: "node_id:d attributes_groups:p fin:p face:p next:p",
  [EDGE]: "node_id:d attributes_groups:p tolerance:f fin:p previous:p next:p curve:p next_on_curve:p previous_on_curve:p owner:p",
  [FIN]: "attributes_groups:p loop:p forward:p backward:p vertex:p other:p edge:p curve:p next_at_vx:p sense:c",
  [CIRCLE]: "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c centre:v normal:v x_axis:v radius:f",
  [CYLINDER]: "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c pvec:v axis:v radius:f x_axis:v",
  [CONE]: "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c pvec:v axis:v radius:f sin_half_angle:f cos_half_angle:f x_axis:v",
}).map(([type, fields]) => [Number(type), fields.split(" ").map((field) => field.split(":"))]));

class InvalidPeriodicRecord extends Error {}

function nativeReader(part, { parsed, kind, source, configuration }) {
  const { header, nodes, edits, binary, terminated, error, total } = parsed;
  if (kind !== "partition" || source !== configuration?.name || !/(?:^|\/)Config-\d+-Partition$/.test(source) ||
      header?.schema !== SCHEMA || header.littleEndian || !binary || !terminated || error) return null;
  // The dependency locates and inflates the partition and supplies record spans.
  // Read the supported record payloads ourselves, without using node.values.
  const { partition } = parasolid;
  const stream = partition.streams(part)[source];
  if (!stream) return null;
  const { inner: body } = partition.extractPrimary(part, { [source]: stream });
  if (body.length !== total) return null;
  const raw = Buffer.from(body.buffer, body.byteOffset, body.byteLength);
  const locations = new Map(nodes.map((node) => [node.index, node]));
  if (locations.size !== nodes.length) return null;
  for (const { type, fields } of edits) {
    const expected = LAYOUTS.get(type);
    if (expected && (fields.length !== expected.length || !expected.every(([name, kind], i) =>
      fields[i].name === name && fields[i].kind === kind && fields[i].count === 1))) return null;
  }
  const inlineEdits = new Map(edits.map(({ start, end }) => [start, end]));
  const decoded = new Map();

  function read(index, type) {
    const location = locations.get(index);
    if (!location || location.type !== type) return null;
    if (decoded.has(index)) return decoded.get(index);
    const { start, end } = location;
    if (start < 0 || end > raw.length || start + 2 > end || raw.readUInt16BE(start) !== type) {
      throw new InvalidPeriodicRecord();
    }
    let position = inlineEdits.get(start + 2) ?? start + 2;
    if (position < start + 2 || position >= end) throw new InvalidPeriodicRecord();

    function take(size, readValue) {
      if (position + size > end) throw new InvalidPeriodicRecord();
      const value = readValue.call(raw, position);
      position += size;
      return value;
    }

    // Positive short pointers are one-based. A negative prefix adds another base-32767 digit.
    function pointer() {
      const high = take(2, raw.readInt16BE);
      if (high > 0) return high - 1;
      const low = take(2, raw.readInt16BE);
      if (high >= 0 || low <= 0) throw new InvalidPeriodicRecord();
      return low * 32767 - high - 1;
    }

    function scalar() {
      const value = take(8, raw.readDoubleBE);
      if (!Number.isFinite(value)) throw new InvalidPeriodicRecord();
      return value;
    }

    const readers = {
      p: pointer,
      d: () => take(4, raw.readInt32BE),
      c: () => String.fromCharCode(take(1, raw.readUInt8)),
      f: scalar,
      v: () => [scalar(), scalar(), scalar()],
    };
    if (pointer() !== index) throw new InvalidPeriodicRecord();
    const record = Object.fromEntries(LAYOUTS.get(type).map(([name, encoding]) => [name, readers[encoding]()]));
    if (position !== end) throw new InvalidPeriodicRecord();
    decoded.set(index, record);
    return record;
  }

  return { read, nodes };
}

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
  if (!circle || circle.owner !== fin.edge || circle.sense !== "+" || circle.radius <= 0 ||
      !validFrame(circle.normal, circle.x_axis)) return null;
  return {
    id: edge.node_id,
    sense: forward,
    curve: { type: "circle", c: circle.centre, n: unit(circle.normal), x: unit(circle.x_axis),
      r: circle.radius, node: circle.node_id },
  };
}

function readPeriodicRings(part, brep) {
  const reader = nativeReader(part, brep);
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
      if (!support || support.owner !== index || !isSense(face.sense) || !isSense(support.sense) ||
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
    if (error instanceof InvalidPeriodicRecord) return null;
    throw error;
  }
  return candidates.size ? candidates : null;
}

module.exports = { readPeriodicRings };
