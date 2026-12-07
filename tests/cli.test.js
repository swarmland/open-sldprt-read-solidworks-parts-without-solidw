const { test } = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");

const cli = join(__dirname, "../bin/open-sldprt.js");
const fixture = join(__dirname, "fixtures/sw2022-cube/model.SLDPRT");

test("reads a filename or stdin and writes a complete STEP document", () => {
  for (const source of [fixture, "-"]) {
    const result = spawnSync(process.execPath, [cli, source], {
      input: source === "-" ? readFileSync(fixture) : undefined,
      encoding: "utf8",
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stderr, "");
    assert.match(result.stdout, /^ISO-10303-21;[\s\S]*END-ISO-10303-21;\s*$/);
  }
});

test("reports usage, unreadable files and truncated stdin on stderr", () => {
  for (const args of [[], [fixture, fixture], [fixture + ".missing"], ["-"]]) {
    const result = spawnSync(process.execPath, [cli, ...args], {
      input: Buffer.alloc(32), encoding: "utf8",
    });
    assert.notEqual(result.status, 0);
    assert.equal(result.stdout, "");
    assert.ok(result.stderr.trim());
  }
});

test("prints the native sphere topology as JSON from a file or stdin", () => {
  const sphere = join(__dirname, "fixtures/sw2022-sphere/model.SLDPRT");
  for (const source of [sphere, "-"]) {
    const result = spawnSync(process.execPath, [cli, "--inspect", source], {
      input: source === "-" ? readFileSync(sphere) : undefined, encoding: "utf8",
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stderr, "");
    assert.deepEqual(JSON.parse(result.stdout), {
      bodies: 1, faces: 1, edges: 0, vertices: 0, facesBySurface: { sphere: 1 },
    });
  }
});

test("inspection failures leave stdout empty", () => {
  for (const [args, status] of [
    [["--inspect"], 2], [["--inspect", "--preserve-trimmed-cylinders", fixture], 2],
    [["--inspect", "-"], 1], [["--inspect", fixture + ".missing"], 1],
  ]) {
    const result = spawnSync(process.execPath, [cli, ...args], { input: Buffer.alloc(32), encoding: "utf8" });
    assert.equal(result.status, status);
    assert.equal(result.stdout, "");
    assert.ok(result.stderr.trim());
  }
});

test("optional native ring decoding falls back for a cube in an unsupported layout", () => {
  const ordinary = spawnSync(process.execPath, [cli, fixture], { encoding: "utf8" });
  const periodic = spawnSync(process.execPath, [cli, "--native-periodic-rings", "-"], {
    input: readFileSync(fixture), encoding: "utf8",
  });
  assert.equal(periodic.status, 0, periodic.stderr);
  assert.doesNotMatch(periodic.stdout, /Open SLDPRT decoded/);
  // Ignore the STEP exporter timestamp, since the processes can straddle a second.
  const data = (text) => text.slice(text.indexOf("DATA;"));
  assert.equal(data(periodic.stdout), data(ordinary.stdout));
  const mixed = spawnSync(process.execPath, [cli, "--native-periodic-rings", "--inspect", fixture]);
  assert.equal(mixed.status, 2);
});
