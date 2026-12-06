const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { parasolid: { partition } } = require("sldprt");
const { readCylindricalFaces } = require("..");

test("worked bore examples link the face and cylinder in the inflated payload", () => {
  const note = readFileSync(join(__dirname, "../docs/parasolid-cylinder-record.md"), "utf8");
  const rows = [...note.matchAll(/^\| SW(\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$/gm)];
  assert.deepEqual(rows.map((row) => row[1]), ["2011", "2022"]);
  for (const row of rows) {
    const [year, face, surfacePtr, faceIndex, faceId, cyl, cylIndex, cylId] = row.slice(1).map(Number);
    const file = readFileSync(join(__dirname, "fixtures", `sw${year}-through-hole/model.SLDPRT`));
    const streams = partition.streams(file);
    const frame = streams["Contents/Config-0-Partition"] ?? streams["Config-0-Partition"];
    const bytes = Buffer.from(partition.sections(frame, 0).out[0].body);
    const indexAt = (pos) => bytes.readUInt16BE(pos) - 1;
    const vectorAt = (pos) => [0, 8, 16].map((n) => bytes.readDoubleBE(pos + n));
    assert.equal(bytes.readUInt16BE(face), 14);
    assert.equal(indexAt(face + 2), faceIndex);
    assert.equal(bytes.readInt32BE(face + 4), faceId);
    assert.equal(indexAt(surfacePtr), cylIndex);
    assert.equal(bytes.readUInt16BE(cyl), 51);
    assert.equal(bytes[cyl + 2], 0xff);
    assert.equal(indexAt(cyl + 3), cylIndex);
    assert.equal(bytes.readInt32BE(cyl + 5), cylId);
    assert.equal(indexAt(cyl + 11), faceIndex);
    assert.equal(bytes[cyl + 19], 45);
    const axisPointMm = vectorAt(cyl + 20).map((value) => value * 1000);
    const axisDirection = vectorAt(cyl + 44);
    const radiusMm = bytes.readDoubleBE(cyl + 68) * 1000;
    assert.deepEqual(axisPointMm, [5, 5, 10]);
    assert.deepEqual(axisDirection, [0, 0, -1]);
    assert.ok(Math.abs(radiusMm - 2.5) < 1e-12);
    assert.deepEqual(vectorAt(cyl + 76), [-1, 0, -0]);
    assert.deepEqual(readCylindricalFaces(file), [{ faceId, axisPointMm, axisDirection, radiusMm }]);
  }
});
