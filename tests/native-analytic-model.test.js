const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { spawnSync } = require("node:child_process");
const { exportStep } = require("..");

const legacy = join(__dirname, "fixtures", "sw2011-through-hole", "model.SLDPRT");

test("the strict model route rejects an unverified schema while ordinary export works", () => {
  const part = readFileSync(legacy);
  assert.throws(() => exportStep(part, { nativeModel: true }), /Native analytic model: unsupported partition/);
  assert.match(exportStep(part), /^ISO-10303-21;/);
});

test("the strict CLI reports unsupported inputs without writing STEP", () => {
  const cli = join(__dirname, "..", "bin", "open-sldprt.js");
  const result = spawnSync(process.execPath, [cli, "--native-model", "-"], { input: readFileSync(legacy) });
  assert.equal(result.status, 1);
  assert.equal(result.stdout.length, 0);
  assert.match(result.stderr.toString(), /Native analytic model: unsupported partition/);
});
