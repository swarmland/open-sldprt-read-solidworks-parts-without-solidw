const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { readFaceBoundaries } = require("../..");

function cube(folder) {
  return readFaceBoundaries(readFileSync(join(process.env.MIGRATION_ROOT, folder, "model.SLDPRT")));
}

test("the C22 cube resave preserves boundary entities and changes its body ID", () => {
  const original = cube("SW2011/C22_cube_sw2011_native");
  const resaved = cube("SW2022/C23_cube_sw2011_to_2022");
  const rebuilt = cube("SW2022/C24_cube_sw2022_native");

  assert.equal(original.bodies.length, 1);
  assert.equal(resaved.bodies.length, 1);
  assert.equal(original.bodies[0].bodyId, 152);
  assert.equal(resaved.bodies[0].bodyId, 166);
  assert.equal(original.bodies[0].type, "solid");
  assert.equal(resaved.bodies[0].type, "solid");
  assert.deepEqual(resaved.bodies[0].regions, original.bodies[0].regions);
  for (const [key, length, id] of [["faces", 6, "faceId"], ["edges", 12, "edgeId"],
                                  ["vertices", 8, "vertexId"]]) {
    assert.equal(original[key].length, length);
    const byId = (left, right) => left[id] - right[id];
    assert.deepEqual([...resaved[key]].sort(byId), [...original[key]].sort(byId));
  }
  const ids = (graph) => new Set(graph.faces.map((face) => face.faceId));
  assert.notDeepEqual(ids(rebuilt), ids(resaved));
});
