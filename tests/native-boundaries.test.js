const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { readFaceBoundaries } = require("..");

function graph(name) {
  return readFaceBoundaries(readFileSync(join(__dirname, "fixtures", name, "model.SLDPRT")));
}

test("each translated prism loop closes and each edge has two opposite uses", () => {
  const { vertices, edges, faces } = graph("sw2022-translated");
  assert.deepEqual([vertices.length, edges.length, faces.length], [8, 12, 6]);
  const vertexIds = new Set(vertices.map((v) => v.vertexId));
  const byId = new Map(edges.map((e) => [e.edgeId, e.vertexIds]));
  const uses = new Map(edges.map((e) => [e.edgeId, []]));
  for (const face of faces) {
    assert.equal(face.loops.length, 1);
    const [loop] = face.loops;
    assert.equal(loop.vertexId, null);
    assert.equal(loop.edgeUses.length, 4);
    const walk = loop.edgeUses.map(({ edgeId, forward }) => {
      uses.get(edgeId).push(forward);
      const [start, end] = byId.get(edgeId);
      assert.ok(vertexIds.has(start) && vertexIds.has(end));
      return forward ? [start, end] : [end, start];
    });
    for (let i = 0; i < walk.length; i++) {
      assert.equal(walk[i][1], walk[(i + 1) % walk.length][0]);
    }
  }
  for (const directions of uses.values()) assert.deepEqual(directions.sort(), [false, true]);
});

test("ring edges, isolated apex vertices and faces without loops remain distinct", () => {
  const bore = graph("sw2022-through-hole");
  const rings = bore.edges.filter((e) => e.vertexIds === null);
  assert.equal(rings.length, 2);
  const loops = bore.faces.flatMap((f) => f.loops);
  for (const ring of rings) {
    assert.equal(loops.filter((l) => l.edgeUses.length === 1 && l.edgeUses[0].edgeId === ring.edgeId).length, 2);
  }
  const cone = graph("sw2022-cone");
  const points = cone.faces.flatMap((f) => f.loops).filter((l) => !l.edgeUses.length);
  assert.equal(points.length, 1);
  assert.ok(cone.vertices.some((v) => v.vertexId === points[0].vertexId));
  const sphere = graph("sw2022-sphere");
  assert.equal(sphere.faces.length, 1);
  assert.deepEqual(sphere.faces[0].loops, []);
});

test("material and surrounding void use the same native faces in opposite directions", () => {
  for (const [name, expectedCount] of [["sw2022-cube", 6], ["sw2022-open-shell", 11]]) {
    const { bodies, faces } = graph(name);
    assert.equal(bodies.length, 1);
    const [body] = bodies;
    assert.ok(Number.isInteger(body.bodyId));
    assert.equal(body.type, "solid");
    assert.deepEqual(body.regions.map((r) => r.type).sort(), ["solid", "void"]);
    const ids = new Set(faces.map((face) => face.faceId));
    assert.equal(ids.size, expectedCount);
    for (const region of body.regions) {
      assert.equal(region.shells.length, 1);
      const { faceUses } = region.shells[0];
      assert.equal(faceUses.length, expectedCount);
      assert.deepEqual(new Set(faceUses.map((use) => use.faceId)), ids);
      assert.ok(faceUses.every((use) => use.reversed === (region.type === "void")));
    }
  }
});
