const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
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

test("inspects the distributed NIST CTC-01 SolidWorks 2018 model", () => {
  const part = readFileSync(join(__dirname, "native-fixtures", "nist-sw2018-ctc01", "model.SLDPRT"));
  assert.equal(createHash("sha256").update(part).digest("hex"),
    "0557f86aefe6796180416871426dddca83d7ca32bd400770999441aa2705212a");
  assert.deepEqual(inspectPart(part), {
    bodies: 1, faces: 139, edges: 370, vertices: 230,
    facesBySurface: { plane: 80, cylinder: 57, cone: 2 },
  });
});
