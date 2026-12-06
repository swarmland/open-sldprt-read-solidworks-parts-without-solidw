const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { readPlanarFaces, readFaceBoundaries } = require("..");

function part(name) {
  return readFileSync(join(__dirname, "fixtures", name, "model.SLDPRT"));
}

function verifyBoundaryPoints(bytes, planes) {
  const graph = readFaceBoundaries(bytes);
  const vertices = new Map(graph.vertices.map((v) => [v.vertexId, v.pointMm]));
  const edges = new Map(graph.edges.map((e) => [e.edgeId, e.vertexIds]));
  const faces = new Map(graph.faces.map((f) => [f.faceId, f]));
  for (const { faceId, normal, offsetMm } of planes) {
    assert.ok(Math.abs(Math.hypot(...normal) - 1) < 1e-12);
    for (const loop of faces.get(faceId).loops) {
      for (const { edgeId } of loop.edgeUses) {
        for (const id of edges.get(edgeId)) {
          const xyz = vertices.get(id);
          const projection = normal.reduce((sum, value, i) => sum + value * xyz[i], 0);
          assert.ok(Math.abs(projection - offsetMm) < 1e-9);
        }
      }
    }
  }
}

test("the translated prism has six face-oriented plane equations", () => {
  const bytes = part("sw2022-translated");
  const planes = readPlanarFaces(bytes);
  assert.equal(planes.length, 6);
  assert.deepEqual(new Set(planes.map((p) => [...p.normal, p.offsetMm].join(","))), new Set([
    "-1,0,0,-50", "1,0,0,60", "0,-1,0,-50", "0,1,0,60", "0,0,-1,0", "0,0,1,10",
  ]));
  verifyBoundaryPoints(bytes, planes);
});

test("inclined and coplanar faces retain their original IDs", () => {
  const bytes = part("sw2022-chamfer");
  const planes = readPlanarFaces(bytes);
  assert.equal(planes.length, 7);
  assert.ok(planes.some((p) => p.normal.filter((v) => Math.abs(v) > 1e-9).length === 2));
  verifyBoundaryPoints(bytes, planes);
  const split = readPlanarFaces(part("sw2022-split-face"));
  const top = split.filter((p) => p.normal[2] === 1 && Math.abs(p.offsetMm - 10) < 1e-9);
  assert.equal(new Set(top.map((p) => p.faceId)).size, 2);
  assert.deepEqual(readPlanarFaces(part("sw2022-sphere")), []);
});
