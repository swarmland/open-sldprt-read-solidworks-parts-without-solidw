const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { inspectPart } = require("..");

function fixture(name) {
  return readFileSync(join(__dirname, "fixtures", name, "model.SLDPRT"));
}

test("reports the native cube and the unsplit sphere", () => {
  assert.deepEqual(inspectPart(fixture("sw2022-cube")), {
    bodies: 1, faces: 6, edges: 12, vertices: 8, facesBySurface: { plane: 6 },
  });
  const sphere = fixture("sw2022-sphere");
  const padded = new Uint8Array(sphere.length + 10);
  padded.set(sphere, 4);
  assert.deepEqual(inspectPart(padded.subarray(4, 4 + sphere.length)), {
    bodies: 1, faces: 1, edges: 0, vertices: 0, facesBySurface: { sphere: 1 },
  });
});

test("counts a legacy bore and modern B-spline loft by native surface type", () => {
  assert.deepEqual(inspectPart(fixture("sw2011-through-hole")).facesBySurface, {
    plane: 6, cylinder: 1,
  });
  assert.deepEqual(inspectPart(fixture("sw2022-loft")).facesBySurface, {
    bspline: 4, plane: 2,
  });
});

test("requires native bytes and rejects a truncated part", () => {
  assert.throws(() => inspectPart("model.SLDPRT"), TypeError);
  assert.throws(() => inspectPart(fixture("sw2022-cube").subarray(0, 32)));
});
