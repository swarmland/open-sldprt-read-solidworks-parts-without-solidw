const { InvalidNativeRecord, nativeReader, recordLayouts } = require("./native-record-reader");

// These schema identifiers were checked against the corresponding saved parts.
const SCHEMA_YEARS = new Map([
  ["SCH_3201255_32001_13006", 2021],
  ["SCH_3301255_33103_13006", 2022],
  ["SCH_3401254_34101_13006", 2023],
  ["SCH_3701250_37102_13006", 2024],
]);

const BODY = 12;
const SHELL = 13;
const FACE = 14;
const LOOP = 15;
const EDGE = 16;
const FIN = 17;
const VERTEX = 18;
const REGION = 19;
const POINT = 29;
const LINE = 30;
const CIRCLE = 31;
const ELLIPSE = 32;
const PLANE = 50;
const CYLINDER = 51;
const CONE = 52;
const SPHERE = 53;
const TORUS = 54;
const UNSPECIFIED_TOLERANCE = -3.14158e13;

const GEOMETRY = "node_id:d attributes_groups:p owner:p next:p previous:p geometric_owner:p sense:c";

function layouts(year) {
  const lattice = year >= 2022 ? " lattice:p" : "";
  const boundaryLattice = year >= 2023 ? " boundary_lattice:p" : "";
  const frame = year >= 2023 ? " frame:p" : "";
  return recordLayouts({
    [BODY]: "highest_node_id:d attributes_groups:p attribute_chains:p" + lattice + " surface:p curve:p point:p mesh:p polyline:p key:p res_size:f res_linear:f ref_instance:p next:p previous:p state:u owner:p body_type:u nom_geom_state:u shell:p" + boundaryLattice + " boundary_surface:p boundary_curve:p boundary_point:p boundary_mesh:p boundary_polyline:p region:p edge:p vertex:p index_map_offset:d index_map:p node_id_index_map:p schema_embedding_map:p child:p lowest_node_id:d mesh_offset_data:p",
    [SHELL]: "node_id:d attributes_groups:p body:p next:p face:p edge:p vertex:p region:p front_face:p",
    [FACE]: "node_id:d attributes_groups:p tolerance:f next:p previous:p loop:p shell:p surface:p sense:c next_on_surface:p previous_on_surface:p next_front:p previous_front:p front_shell:p",
    [LOOP]: "node_id:d attributes_groups:p fin:p face:p next:p",
    [EDGE]: "node_id:d attributes_groups:p tolerance:f fin:p previous:p next:p curve:p next_on_curve:p previous_on_curve:p owner:p",
    [FIN]: "attributes_groups:p loop:p forward:p backward:p vertex:p other:p edge:p curve:p next_at_vx:p sense:c",
    [VERTEX]: "node_id:d attributes_groups:p fin:p previous:p next:p point:p tolerance:f owner:p",
    [REGION]: "node_id:d attributes_groups:p body:p next:p previous:p shell:p" + frame + " type:c owner:p",
    [POINT]: "node_id:d attributes_groups:p owner:p next:p previous:p pvec:v",
    [LINE]: GEOMETRY + " pvec:v direction:v",
    [CIRCLE]: GEOMETRY + " centre:v normal:v x_axis:v radius:f",
    [ELLIPSE]: GEOMETRY + " centre:v normal:v x_axis:v major_radius:f minor_radius:f",
    [PLANE]: GEOMETRY + " pvec:v normal:v x_axis:v",
    [CYLINDER]: GEOMETRY + " pvec:v axis:v radius:f x_axis:v",
    [CONE]: GEOMETRY + " pvec:v axis:v radius:f sin_half_angle:f cos_half_angle:f x_axis:v",
    [SPHERE]: GEOMETRY + " centre:v radius:f axis:v x_axis:v",
    [TORUS]: GEOMETRY + " centre:v axis:v major_radius:f minor_radius:f x_axis:v",
  });
}

function must(condition, label) {
  if (!condition) throw new Error("Native analytic model: " + label);
}

function sign(sense) {
  must(sense === "+" || sense === "-", "unrecognized orientation");
  return sense === "+" ? 1 : -1;
}

function point(values) {
  must(values.every((value) => Number.isFinite(value * 1000) && value !== UNSPECIFIED_TOLERANCE), "invalid coordinate");
  return values;
}

function direction(values) {
  const length = Math.hypot(...point(values));
  const scale = 1 / length;
  must(Number.isFinite(scale) && scale > 0, "invalid direction length");
  return values.map((value) => value * scale);
}

function orthogonal(a, b) {
  const dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  must(Math.abs(dot) <= 1e-10, "non-orthogonal analytic frame");
}

function radius(value) {
  must(Number.isFinite(value * 1000) && value >= 0, "invalid radius");
  return value;
}

function tolerance(value) {
  if (value === UNSPECIFIED_TOLERANCE) return null;
  must(Number.isFinite(value * 1000) && value >= 0, "invalid tolerance");
  return value;
}

function buildAnalyticModel(part, brep) {
  const schema = brep.parsed.header?.schema;
  const year = SCHEMA_YEARS.get(schema);
  must(year && !brep.parsed.hidden?.length, "unsupported partition");
  const reader = nativeReader(part, brep, schema, layouts(year));
  must(reader, "unsupported record layout");
  const types = new Map();
  const byType = new Map();
  for (const { index, type } of reader.nodes) {
    types.set(index, type);
    if (!byType.has(type)) byType.set(type, []);
    byType.get(type).push(index);
  }
  const all = (type) => byType.get(type) ?? [];

  function get(index, type = types.get(index)) {
    const record = reader.read(index, type);
    must(record, "invalid or unsupported pointer " + index + " to " + type);
    return record;
  }

  function chain(first, type, next = "next", previous) {
    const indices = [], visited = new Set();
    let prior = 0;
    for (let index = first; index !== 0; index = get(index, type)[next]) {
      must(!visited.has(index), "cyclic list");
      visited.add(index);
      if (previous) must(get(index, type)[previous] === prior, "broken list backlink");
      indices.push(index);
      prior = index;
    }
    return indices;
  }

  function sameMembers(actual, expected, label) {
    const members = new Set(expected);
    must(actual.length === members.size && actual.every((index) => members.delete(index)), label);
  }

  const ownerGroups = new Map();
  function ownedBy(type, field, owner) {
    if (!ownerGroups.has(field)) ownerGroups.set(field, new Map());
    const byRecordType = ownerGroups.get(field);
    if (!byRecordType.has(type)) {
      const buckets = new Map();
      for (const index of all(type)) {
        const parent = get(index, type)[field];
        if (!buckets.has(parent)) buckets.set(parent, []);
        buckets.get(parent).push(index);
      }
      byRecordType.set(type, buckets);
    }
    return byRecordType.get(type).get(owner) ?? [];
  }

  const geometryUses = new Map();
  function checkGeometryUse(index, type, use, slot) {
    const support = use[slot];
    if (!geometryUses.has(support)) {
      const { owner } = get(support);
      const useCycle = new Set();
      const nextKey = "next_on_" + slot;
      const previousKey = "previous_on_" + slot;
      let active = owner;
      do {
        const record = get(active, type);
        must(record[slot] === support && !useCycle.has(active), "invalid analytic geometry owner or cycle");
        useCycle.add(active);
        const next = record[nextKey];
        if (active === owner && !next && !record[previousKey]) break;
        must(get(next, type)[previousKey] === active, "broken shared analytic geometry links");
        active = next;
      } while (active !== owner);
      geometryUses.set(support, useCycle);
    }
    must(geometryUses.get(support).has(index), "analytic geometry use disconnected from its owner");
  }

  const curves = new Map();
  function readCurve(index) {
    if (curves.has(index)) return curves.get(index);
    const record = get(index);
    const type = types.get(index);
    let curve;
    if (type === LINE) curve = { type: "line", p: point(record.pvec), d: direction(record.direction) };
    if (type === CIRCLE) curve = { type: "circle", c: point(record.centre), n: direction(record.normal), x: direction(record.x_axis), r: radius(record.radius) };
    if (type === ELLIPSE) curve = { type: "ellipse", c: point(record.centre), n: direction(record.normal), x: direction(record.x_axis),
      r1: radius(record.major_radius), r2: radius(record.minor_radius) };
    must(curve, "unsupported curve " + type);
    if (curve.type !== "line") {
      orthogonal(curve.n, curve.x);
      must(curve.type === "circle" ? curve.r > 0 : curve.r2 > 0 && curve.r1 >= curve.r2, "invalid circle or ellipse radii");
    }
    curve.node = record.node_id;
    curves.set(index, curve);
    return curve;
  }

  const surfaces = new Map();
  function readSurface(index) {
    if (surfaces.has(index)) return surfaces.get(index);
    const record = get(index);
    const type = types.get(index);
    let surface;
    if (type === PLANE) surface = { type: "plane", p: point(record.pvec), n: direction(record.normal), x: direction(record.x_axis) };
    if (type === CYLINDER) surface = { type: "cylinder", p: point(record.pvec), a: direction(record.axis), x: direction(record.x_axis), r: radius(record.radius) };
    if (type === CONE) {
      must(Math.abs(Math.hypot(record.sin_half_angle, record.cos_half_angle) - 1) < 1e-10 &&
        record.sin_half_angle !== 0 && record.cos_half_angle > 0, "invalid cone angle");
      surface = { type: "cone", p: point(record.pvec), a: direction(record.axis), x: direction(record.x_axis), r: radius(record.radius),
        angle: Math.atan2(record.sin_half_angle, record.cos_half_angle) };
    }
    if (type === SPHERE) surface = { type: "sphere", c: point(record.centre), a: direction(record.axis), x: direction(record.x_axis), r: radius(record.radius) };
    if (type === TORUS) surface = { type: "torus", c: point(record.centre), a: direction(record.axis), x: direction(record.x_axis),
      R: radius(record.major_radius), r: radius(record.minor_radius) };
    must(surface, "unsupported surface " + type);
    orthogonal(surface.a ?? surface.n, surface.x);
    if (surface.type === "cylinder" || surface.type === "sphere") must(surface.r > 0, "zero radius");
    if (surface.type === "torus") must(surface.r > 0 && surface.R > 0, "zero torus radius");
    surface.node = record.node_id;
    surface.sense = sign(record.sense);
    surfaces.set(index, surface);
    return surface;
  }

  // Preserve source IDs for display, assigning globally unique IDs only on body collisions.
  const idOf = new Map();
  const highestId = all(BODY).reduce((max, index) => Math.max(max, get(index, BODY).highest_node_id), 0);
  let nextId = highestId + 1;
  for (const type of [FACE, EDGE, VERTEX]) {
    const ids = new Set(), bodyIds = new Set();
    for (const index of [...all(type)].sort((a, b) => a - b)) {
      const record = get(index, type);
      const localId = record.node_id;
      const owner = type === FACE ? get(record.shell, SHELL).body : record.owner;
      const bodyId = owner + ":" + localId;
      must(Number.isSafeInteger(localId) && localId >= 0 && localId <= get(owner, BODY).highest_node_id && !bodyIds.has(bodyId),
        "invalid or duplicate local identifier " + type);
      bodyIds.add(bodyId);
      idOf.set(index, ids.has(localId) ? nextId++ : localId);
      ids.add(localId);
    }
  }

  const bodies = [], bodyIndices = new Set(), shellIndices = new Set(), regionIndices = new Set();
  for (const index of all(BODY)) {
    const raw = get(index, BODY);
    must(raw.body_type === 1 && raw.region > 0, "non-solid body");
    bodyIndices.add(index);
    sameMembers(chain(raw.shell, SHELL), ownedBy(SHELL, "body", index), "body shell list");
    sameMembers(chain(raw.edge, EDGE, "next", "previous"), ownedBy(EDGE, "owner", index), "body edge list");
    sameMembers(chain(raw.vertex, VERTEX, "next", "previous"), ownedBy(VERTEX, "owner", index), "body vertex list");
    const regions = [];
    for (const regionIndex of chain(raw.region, REGION, "next", "previous")) {
      const region = get(regionIndex, REGION);
      must(region.body === index && !regionIndices.has(regionIndex) && (region.type === "S" || region.type === "V"), "invalid region");
      regionIndices.add(regionIndex);
      const shells = [];
      for (const shellIndex of chain(region.shell, SHELL)) {
        const shell = get(shellIndex, SHELL);
        must((shell.body === index || (shell.body === 0 && region.type === "V")) && shell.region === regionIndex && !shellIndices.has(shellIndex), "invalid shell");
        shellIndices.add(shellIndex);
        sameMembers(chain(shell.face, FACE, "next", "previous"), ownedBy(FACE, "shell", shellIndex), "shell back face list");
        sameMembers(chain(shell.front_face, FACE, "next_front", "previous_front"), ownedBy(FACE, "front_shell", shellIndex), "shell front face list");
        must(shell.face || shell.front_face, "shell without faces");
        shells.push({ index: shellIndex, faces: [], reversed: [] });
      }
      must(shells.length, "empty region");
      regions.push({ type: region.type === "S" ? "solid" : "void", shells });
    }
    must(regions.some((region) => region.type === "solid"), "body without a solid region");
    bodies.push({ id: raw.highest_node_id, type: "solid", bodyType: raw.body_type, regions });
  }
  must(bodies.length && shellIndices.size === all(SHELL).length && regionIndices.size === all(REGION).length, "disconnected body graph");

  const vertices = new Map(), edges = new Map(), faces = [];
  const visitedFins = new Set(), visitedLoops = new Set();

  function vertex(index, owner) {
    if (index === 0) return null;
    const v = get(index, VERTEX);
    must(v.owner === owner, "vertex in a different body");
    const id = idOf.get(index);
    if (!vertices.has(id)) {
      const p = get(v.point, POINT);
      must(p.owner === index, "point with incorrect owner");
      vertices.set(id, { id, p: point(p.pvec), tolerance: tolerance(v.tolerance) });
    }
    return id;
  }

  for (const index of all(EDGE)) {
    const e = get(index, EDGE), a = get(e.fin, FIN), b = get(a.other, FIN);
    must(bodyIndices.has(e.owner), "edge missing body");
    must(a.sense === "+" && b.sense === "-" && a.edge === index && b.edge === index && b.other === e.fin, "invalid edge fins");
    must(e.curve && !a.curve && !b.curve, "unsupported tolerant edge or pcurve");
    const start = vertex(b.vertex, e.owner), end = vertex(a.vertex, e.owner);
    const curve = readCurve(e.curve), sameSense = sign(get(e.curve).sense) > 0;
    checkGeometryUse(index, EDGE, e, "curve");
    must((start === null) === (end === null) && (start !== null || curve.type === "circle" || curve.type === "ellipse"), "invalid ring");
    const id = idOf.get(index);
    edges.set(id, { id, displayId: e.node_id, v: start === null ? null : [start, end], curve, sameSense,
      tolerance: tolerance(e.tolerance), pcurves: [], tolerant: false });
  }

  const shells = new Map(bodies.flatMap((body) => body.regions.flatMap((region) => region.shells)).map((shell) => [shell.index, shell]));
  for (const index of all(FACE)) {
    const f = get(index, FACE);
    const shell = shells.get(f.shell), front = shells.get(f.front_shell);
    const body = get(f.shell, SHELL).body;
    must(shell && front && get(get(f.front_shell, SHELL).region, REGION).body === body, "inconsistent face shells");
    const loops = [];
    for (const loopIndex of chain(f.loop, LOOP)) {
      const loop = get(loopIndex, LOOP), coedges = [];
      must(loop.face === index && !visitedLoops.has(loopIndex), "invalid loop");
      visitedLoops.add(loopIndex);
      let finIndex = loop.fin;
      do {
        const fin = get(finIndex, FIN);
        must(fin.loop === loopIndex && !visitedFins.has(finIndex) && get(fin.forward, FIN).backward === finIndex, "invalid fin ring");
        visitedFins.add(finIndex);
        must(fin.edge, "unsupported isolated vertex loop");
        const edge = get(fin.edge, EDGE);
        must(edge.owner === body && (edge.fin === finIndex || get(edge.fin, FIN).other === finIndex), "fin in the wrong edge or body");
        coedges.push({ edge: idOf.get(fin.edge), sense: sign(fin.sense) > 0 });
        finIndex = fin.forward;
      } while (finIndex !== loop.fin);
      for (let i = 0; i < coedges.length; ++i) {
        const a = coedges[i], b = coedges[(i + 1) % coedges.length];
        const av = edges.get(a.edge).v, bv = edges.get(b.edge).v;
        must(av === null ? coedges.length === 1 : bv && av[a.sense ? 1 : 0] === bv[b.sense ? 0 : 1], "non-contiguous loop");
      }
      loops.push({ coedges });
    }
    const surface = readSurface(f.surface);
    checkGeometryUse(index, FACE, f, "surface");
    must(loops.length || surface.type === "sphere", "missing loops on a bounded face");
    const id = idOf.get(index);
    shell.faces.push(id);
    if (front !== shell) front.reversed.push(id);
    faces.push({ id, displayId: f.node_id, body, surface, sameSense: surface.sense * sign(f.sense) > 0, loops });
  }
  must(visitedLoops.size === all(LOOP).length && visitedFins.size === all(FIN).length, "disconnected loops or fins");
  for (const index of all(VERTEX)) {
    const v = get(index, VERTEX);
    must(bodyIndices.has(v.owner), "vertex missing body");
    vertex(index, v.owner);
  }

  return { source: "parasolid", unit: "m", vertices, edges, faces, bodies };
}

function readAnalyticModel(part, brep) {
  try {
    return buildAnalyticModel(part, brep);
  } catch (error) {
    if (error instanceof InvalidNativeRecord) {
      throw new Error("Native analytic model: invalid record layout or data", { cause: error });
    }
    throw error;
  }
}

module.exports = { readAnalyticModel };
