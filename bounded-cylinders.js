const { split } = require("sldprt/src/brep/split");
const { dot } = require("sldprt/src/geom/eval");

function isBoundedCylinder(face, edges) {
  if (face.surface.type !== "cylinder" || face.loops.length !== 1) return false;
  const uses = face.loops[0].coedges;
  if (uses.length !== 4) return false;
  const boundary = uses.map(({ edge }) => edges.get(edge));
  if (boundary.some((edge) => !edge.v || edge.v[0] === edge.v[1] || edge.pcurves?.length)) return false;
  const parallel = (axis) => Math.abs(dot(axis, face.surface.a)) > 1 - 1e-10;
  const arcs = boundary.filter(({ curve, t0, t1 }) =>
    curve.type === "circle" && parallel(curve.n) && Math.abs(t1 - t0) < 2 * Math.PI - 1e-8);
  const sides = boundary.filter(({ curve }) => curve.type === "line" && parallel(curve.d));
  return arcs.length === 2 && sides.length === 2;
}

function splitKeepingBoundedCylinders(model) {
  const keep = model.faces.filter((face) => isBoundedCylinder(face, model.edges));
  if (!keep.length) return null;
  const ids = new Set(keep.map((face) => face.id));
  const firstId = keep.reduce((next, face) => Math.max(next, face.id + 1), 1);
  const remaining = model.faces.filter((face) => !ids.has(face.id));
  const result = split({ ...model, faces: remaining, bodies: [] }, { firstId });

  // The splitter emits each source edge's pieces consecutively in traversal order.
  // A neighbouring periodic face can divide a boundary of a face we kept.
  const edgePieces = new Map();
  for (const edge of result.edges.values()) {
    if (!edgePieces.has(edge.source)) edgePieces.set(edge.source, []);
    edgePieces.get(edge.source).push(edge.id);
  }
  for (const face of keep) {
    const coedges = face.loops[0].coedges.flatMap(({ edge, sense }) => {
      const pieces = edgePieces.get(edge);
      return (sense ? pieces : pieces.slice().reverse()).map((id) => ({ edge: id, sense }));
    });
    result.faces.push({ ...face, source: face.id, loops: [{ coedges }] });
  }
  const facePieces = new Map();
  for (const face of result.faces) {
    if (!facePieces.has(face.source)) facePieces.set(face.source, []);
    facePieces.get(face.source).push(face.id);
  }
  const expand = (faces) => faces.flatMap((id) => facePieces.get(id));
  result.bodies = model.bodies.map((body) => ({
    ...body,
    regions: body.regions.map((region) => ({
      ...region,
      shells: region.shells.map((shell) => ({
        ...shell, faces: expand(shell.faces), reversed: expand(shell.reversed),
      })),
    })),
  }));
  return result;
}

module.exports = { isBoundedCylinder, splitKeepingBoundedCylinders };
