const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { parasolid } = require("sldprt");
const { decodePrimarySection } = require("../native-primary-section");

const part = readFileSync(join(__dirname, "fixtures/sw2022-cube/model.SLDPRT"));
const primary = parasolid.partition.extractPrimary(part);

test("decodes the selected first frame of a published part from a byte-array view", () => {
  const padded = new Uint8Array(primary.stream.length + 16);
  padded.set(primary.stream, 8);
  const stream = padded.subarray(8, 8 + primary.stream.length);
  assert.deepEqual(decodePrimarySection(stream, primary.inner.length), Buffer.from(primary.inner));
});

test("declines inconsistent bounds, frame trailer and chunk lengths in a real frame", () => {
  const stream = Buffer.from(primary.stream);
  const frameEnd = 4 + stream.readUInt32LE(0);
  assert.equal(decodePrimarySection(stream.subarray(0, frameEnd - 1), primary.inner.length), null);
  assert.equal(decodePrimarySection(stream, primary.inner.length + 1), null);

  const trailer = Buffer.from(stream);
  trailer[frameEnd - 1] = 1;
  assert.equal(decodePrimarySection(trailer, primary.inner.length), null);

  const compressedLength = Buffer.from(stream);
  compressedLength.writeUInt32LE(frameEnd, 24);
  assert.equal(decodePrimarySection(compressedLength, primary.inner.length), null);

  const expandedLength = Buffer.from(stream);
  expandedLength.writeUInt32LE(expandedLength.readUInt32LE(20) - 1, 20);
  assert.equal(decodePrimarySection(expandedLength, primary.inner.length), null);
});
