const { test } = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { cpSync, copyFileSync, mkdirSync, mkdtempSync, readdirSync, statSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");

const script = join(__dirname, "../scripts/benchmark.js");
const fixture = join(__dirname, "fixtures/sw2022-cube");

test("reports the largest paired input and three fresh conversion samples", (t) => {
  const root = mkdtempSync(join(tmpdir(), "sldprt-benchmark-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  for (const name of ["sw2022-translated", "sw2022-cube"]) {
    cpSync(join(__dirname, "fixtures", name), join(root, name), { recursive: true });
  }
  const run = spawnSync(process.execPath, [script, root], { encoding: "utf8" });
  assert.equal(run.status, 0, run.stderr);
  const report = JSON.parse(run.stdout);
  assert.equal(report.fixture, join("sw2022-cube", "model.SLDPRT"));
  assert.equal(report.inputBytes, 48958);
  assert.equal(report.sha256, "894f71955d59a990456467ec8abcaed5188025542e9660760b93f2236c0bae5e");
  assert.equal(report.samples.length, 3);
  assert.equal(new Set(report.samples.map((sample) => sample.pid)).size, 3);
  for (const sample of report.samples) {
    assert.ok(sample.stepBytes > 0 && sample.conversionMs > 0 && sample.peakRssKiB > 0);
  }
});

test("a missing reference or failed conversion produces no success report", (t) => {
  const root = mkdtempSync(join(tmpdir(), "sldprt-benchmark-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const part = join(root, "case");
  mkdirSync(part);
  writeFileSync(join(part, "model.SLDPRT"), Buffer.alloc(32));
  for (const withReference of [false, true]) {
    if (withReference) copyFileSync(join(fixture, "model.step"), join(part, "model.step"));
    const run = spawnSync(process.execPath, [script, root], { encoding: "utf8" });
    assert.notEqual(run.status, 0);
    assert.equal(run.stdout, "");
  }
});

test("default input is the largest native part across the repository fixtures", () => {
  const candidates = readdirSync(__dirname, { recursive: true })
    .filter((name) => name.endsWith("model.SLDPRT"))
    .map((name) => ({ path: join("tests", name), bytes: statSync(join(__dirname, name)).size }))
    .sort((a, b) => b.bytes - a.bytes || a.path.localeCompare(b.path));
  const run = spawnSync(process.execPath, [script], { cwd: tmpdir(), encoding: "utf8" });
  assert.equal(run.status, 0, run.stderr);
  const report = JSON.parse(run.stdout);
  assert.equal(report.fixture, candidates[0].path);
  assert.equal(report.inputBytes, candidates[0].bytes);
  assert.equal(report.samples.length, 3);
});
