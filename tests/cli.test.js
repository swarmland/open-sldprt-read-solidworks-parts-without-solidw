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
