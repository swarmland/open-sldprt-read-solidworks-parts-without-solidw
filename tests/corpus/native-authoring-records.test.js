const assert = require("node:assert/strict");
const { readFileSync, readdirSync } = require("node:fs");
const { basename, join } = require("node:path");
const { test } = require("node:test");
const { inspectPart } = require("../..");

test("native topology agrees with SolidWorks authoring records", async (t) => {
  const root = process.env.CORPUS_ROOT;
  const release = basename(root);
  const build = JSON.parse(readFileSync(process.env.BUILD_RECORD, "utf8"));
  const expectedCases = { SW2011: 25, SW2022: 24 };
  assert.equal("SW" + build.solidworks_version, release);
  const names = Object.keys(build.results).sort();
  const folders = readdirSync(root, { withFileTypes: true })
    .filter((entry) => entry.isDirectory()).map((entry) => entry.name).sort();
  assert.equal(names.length, expectedCases[release]);
  assert.deepEqual(names, folders);
  for (const name of names) {
    await t.test(release + "/" + name, () => {
      const record = build.results[name];
      const actual = inspectPart(readFileSync(join(root, name, "model.SLDPRT")));
      const expectedSurfaces = {};
      for (const type of record.face_types) {
        const kind = type === "B-surface/parametric" ? "bspline" : type;
        expectedSurfaces[kind] = (expectedSurfaces[kind] || 0) + 1;
      }
      assert.equal(actual.bodies, record.solid_body_count);
      assert.equal(actual.faces, record.face_count);
      assert.deepEqual(actual.facesBySurface, expectedSurfaces);
    });
  }
});
