const { test } = require("node:test");
const assert = require("node:assert/strict");
const { cubicEllipseArc } = require("../ellipse-arc");

test("rational controls trace the translated ellipse in its own plane", () => {
  const ellipse = {
    type: "ellipse", c: [7, -11, 3], n: [0, 1, 0], x: [0, 0, 1], r1: 4, r2: 1.5,
  };
  const start = -0.3;
  const end = 0.9;
  const curve = cubicEllipseArc(ellipse, start, end);
  for (const [i, angle] of [[0, start], [3, end]]) {
    assert.ok(Math.abs(curve.ctrl[i][0] - (7 + 1.5 * Math.sin(angle))) < 1e-12);
    assert.ok(Math.abs(curve.ctrl[i][2] - (3 + 4 * Math.cos(angle))) < 1e-12);
  }
  for (const t of [0, 0.1, 0.3, 0.5, 0.8, 1]) {
    const basis = [(1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3];
    const weights = basis.map((b, i) => b * curve.weights[i]);
    const sum = weights.reduce((a, b) => a + b);
    const [x, y, z] = [0, 1, 2].map((axis) =>
      weights.reduce((v, w, i) => v + curve.ctrl[i][axis] * w, 0) / sum);
    assert.ok(Math.abs(y + 11) < 1e-12);
    assert.ok(Math.abs(((x - 7) / 1.5)**2 + ((z - 3) / 4)**2 - 1) < 1e-12);
  }
});

test("arcs outside the supported sweep are left to the analytic writer", () => {
  for (const sweep of [0, -1, Math.PI, Math.PI * 2]) {
    assert.equal(cubicEllipseArc({}, 0, sweep), null);
  }
});
