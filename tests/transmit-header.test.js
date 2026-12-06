const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { parasolid: { partition } } = require("sldprt");

test("published neutral binary headers agree with the inflated partition bytes", () => {
  const note = readFileSync(join(__dirname, "../docs/parasolid-transmit-header.md"), "utf8");
  const rows = [...note.matchAll(/^\| ((?:native-)?fixtures\/[\w-]+) \| (SCH_[\d_]+) \| (\d+) \|$/gm)];
  assert.deepEqual(rows.map((row) => row[1]), [
    "fixtures/sw2011-through-hole", "native-fixtures/nist-sw2018-ftc09", "fixtures/sw2022-through-hole",
  ]);
  for (const [, path, schema, maxTypes] of rows) {
    const file = readFileSync(join(__dirname, path, "model.SLDPRT"));
    const streams = partition.streams(file);
    const frame = streams["Contents/Config-0-Partition"] ?? streams["Config-0-Partition"];
    const bytes = Buffer.from(partition.sections(frame, 0).out[0].body);
    assert.equal(bytes.subarray(0, 4).toString("hex"), "50530000");
    const descriptionLength = bytes.readUInt16BE(4);
    assert.equal(descriptionLength, 63);
    const schemaLengthOffset = 6 + descriptionLength;
    assert.equal(bytes.toString("ascii", 6, schemaLengthOffset),
      ": TRANSMIT FILE (partition) created by modeller version " + schema.split("_")[1]);
    const schemaLength = bytes.readUInt32BE(schemaLengthOffset);
    assert.equal(schemaLength, 23);
    const schemaStart = schemaLengthOffset + 4;
    const schemaEnd = schemaStart + schemaLength;
    assert.equal(bytes.toString("ascii", schemaStart, schemaEnd), schema);
    assert.equal(bytes.readUInt16BE(schemaEnd), Number(maxTypes));
    assert.equal(bytes.readUInt32BE(schemaEnd + 2), 0);
    const firstNode = schemaEnd + 6;
    assert.equal(firstNode, 102);
    assert.equal(bytes.readUInt16BE(firstNode), 101);
  }
});
