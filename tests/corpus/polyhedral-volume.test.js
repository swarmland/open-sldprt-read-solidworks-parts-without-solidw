const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { basename, join } = require("node:path");
const { readFaceBoundaries } = require("../..");

const sharedCases = [
  "C00_cube_10mm", "C01_cube_20mm", "C02_cube_translated", "C09_cube_chamfer_1mm",
  "C10_cube_shell_1mm", "C18_cube_split_line",
];

function signedPolyhedralVolume(graph) {
  const origin = graph.vertices[0].pointMm;
  const vertices = new Map(graph.vertices.map(({ vertexId, pointMm }) =>
    [vertexId, pointMm.map((v, i) => v - origin[i])]));
  const edges = new Map(graph.edges.map((edge) => [edge.edgeId, edge.vertexIds]));
  const faces = new Map(graph.faces.map((face) => [face.faceId, face]));
  let sixTimesVolume = 0;
  for (const body of graph.bodies) {
    for (const region of body.regions.filter((r) => r.type === "solid")) {
      for (const shell of region.shells) {
        for (const { faceId, reversed } of shell.faceUses) {
          for (const loop of faces.get(faceId).loops) {
            const points = loop.edgeUses.map(({ edgeId, forward }) =>
              vertices.get(edges.get(edgeId)[forward ? 0 : 1]));
            assert.ok(points.length >= 3);
            const a = points[0];
            for (let i = 1; i + 1 < points.length; i++) {
              const b = points[i], c = points[i + 1];
              const det = a[0] * (b[1] * c[2] - b[2] * c[1])
                        + a[1] * (b[2] * c[0] - b[0] * c[2])
                        + a[2] * (b[0] * c[1] - b[1] * c[0]);
              sixTimesVolume += reversed ? -det : det;
            }
          }
        }
      }
    }
  }
  return sixTimesVolume / 6;
}

test("signed volume of known straight-edged parts agrees with original CAD measurements", async (t) => {
  const root = process.env.CORPUS_ROOT;
  const build = JSON.parse(readFileSync(process.env.BUILD_RECORD, "utf8"));
  const additionalCases = {
    SW2011: ["C22_cube_sw2011_native"],
    SW2022: ["C23_cube_sw2011_to_2022", "C24_cube_sw2022_native"],
  };
  for (const name of [...sharedCases, ...additionalCases[basename(root)]]) {
    await t.test(name, () => {
      const record = build.results[name];
      assert.ok(record.face_types.every((type) => type === "plane"));
      const graph = readFaceBoundaries(readFileSync(join(root, name, "model.SLDPRT")));
      const volume = signedPolyhedralVolume(graph);
      assert.ok(Math.abs(volume - record.volume_mm3) <= 1e-6, `${volume} vs ${record.volume_mm3} mm³`);
    });
  }
});

test("reversed shell uses compensate for reversed face loops", () => {
  const file = join(process.env.CORPUS_ROOT, "C02_cube_translated", "model.SLDPRT");
  const graph = readFaceBoundaries(readFileSync(file));
  for (const face of graph.faces) {
    for (const loop of face.loops) {
      loop.edgeUses.reverse();
      for (const use of loop.edgeUses) use.forward = !use.forward;
    }
  }
  assert.ok(Math.abs(signedPolyhedralVolume(graph) + 1000) <= 1e-6);
  for (const body of graph.bodies) {
    for (const region of body.regions) {
      for (const shell of region.shells) {
        for (const use of shell.faceUses) use.reversed = !use.reversed;
      }
    }
  }
  assert.ok(Math.abs(signedPolyhedralVolume(graph) - 1000) <= 1e-6);
});
