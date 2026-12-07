const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { readVertices } = require("..");

function part(name) {
  return readFileSync(join(__dirname, "fixtures", name, "model.SLDPRT"));
}

function corners(xs, ys, zs) {
  return xs.flatMap((x) => ys.flatMap((y) => zs.map((z) => [x, y, z])));
}

function checkVertices(vertices, expected) {
  assert.equal(vertices.length, expected.length);
  assert.equal(new Set(vertices.map((vertex) => vertex.vertexId)).size, expected.length);
  assert.ok(vertices.every((vertex) => Number.isInteger(vertex.vertexId)));
  assert.deepEqual(new Set(vertices.map((v) => v.pointMm.join(","))), new Set(expected.map((p) => p.join(","))));
}

test("returns all eight translated corners from a byte-array slice", () => {
  const raw = part("sw2022-translated");
  const padded = new Uint8Array(raw.length + 16);
  padded.set(raw, 7);
  checkVertices(readVertices(padded.subarray(7, 7 + raw.length)), corners([50, 60], [50, 60], [0, 10]));
});

test("retains native planar split points and leaves the whole sphere vertex-free", () => {
  const box = corners([0, 10], [0, 10], [0, 10]);
  checkVertices(readVertices(part("sw2022-split-face")), [...box, [0, 5, 10], [10, 5, 10]]);
  assert.deepEqual(readVertices(part("sw2022-sphere")), []);
});
