const { test } = require("node:test");
const assert = require("node:assert/strict");
const { join } = require("node:path");
const { brep, readBrep, step } = require("sldprt");
const { writeStep } = require("../write-step");

test("whole-sphere polar frame follows a rotated and translated native model", () => {
  const file = join(__dirname, "fixtures/sw2022-sphere/model.SLDPRT");
  const model = brep.model(readBrep(file).parsed);
  const axis = [Math.SQRT1_2, Math.SQRT1_2, 0];
  const x = [0, 0, 1];
  const center = [0.01, -0.02, 0.03];
  Object.assign(model.faces[0].surface, { a: axis, x, c: center, r: 0.009 });
  const exported = step.read(writeStep(model));
  assert.equal(exported.faces.length, 2);
  for (const { surface } of exported.faces) {
    assert.equal(surface.type, "sphere");
    assert.deepEqual(surface.c, center);
    assert.ok(Math.abs(surface.r - 0.009) < 1e-12);
    for (const [i, value] of [Math.SQRT1_2, -Math.SQRT1_2, 0].entries()) {
      assert.ok(Math.abs(surface.a[i] - value) < 1e-12);
    }
  }
});
