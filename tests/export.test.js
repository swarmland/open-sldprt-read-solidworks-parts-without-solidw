const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { exportStep } = require("..");

const cube = readFileSync(join(__dirname, "fixtures/sw2022-cube/model.SLDPRT"));

test("exports a STEP document from a typed-array slice", () => {
  const padded = new Uint8Array(cube.length + 8);
  padded.set(cube, 8);
  assert.match(exportStep(padded.subarray(8)), /^ISO-10303-21;/);
});

test("rejects truncated native input", () => {
  assert.throws(() => exportStep(cube.subarray(0, 32)));
});

test("requires bytes", () => {
  assert.throws(() => exportStep("model.SLDPRT"), TypeError);
});
