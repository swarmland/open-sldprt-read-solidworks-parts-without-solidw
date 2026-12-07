const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { readCylindricalFaces } = require("..");

function cylinders(name) {
  return readCylindricalFaces(readFileSync(join(__dirname, "fixtures", name, "model.SLDPRT")));
}

test("reads the native bore axis and radius before STEP seams on both releases", () => {
  for (const [name, id] of [["sw2011-through-hole", 151], ["sw2022-through-hole", 180]]) {
    const faces = cylinders(name);
    assert.equal(faces.length, 1);
    assert.equal(faces[0].faceId, id);
    assert.deepEqual(faces[0].axisPointMm, [5, 5, 10]);
    assert.deepEqual(faces[0].axisDirection, [0, 0, -1]);
    assert.ok(Math.abs(faces[0].radiusMm - 2.5) < 1e-9);
  }
});

test("returns the exterior cylindrical fillet and an empty array for the plain cube", () => {
  const faces = cylinders("sw2022-fillet");
  assert.equal(faces.length, 1);
  const [fillet] = faces;
  assert.equal(fillet.radiusMm, 1);
  assert.deepEqual(fillet.axisDirection, [0, 0, -1]);
  for (const [i, expected] of [9, 9, 10].entries()) {
    assert.ok(Math.abs(fillet.axisPointMm[i] - expected) < 1e-9);
  }
  assert.deepEqual(cylinders("sw2022-cube"), []);
});
