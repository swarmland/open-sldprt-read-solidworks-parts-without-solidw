const { inflateSync } = require("node:zlib");

const PARTITION_GUID = Buffer.from("231dd571da8148a2a85898b21b89ef99", "hex");
const MAX_PRIMARY_BYTES = 128 * 1024 * 1024;
const SECTION_HEADER_BYTES = 20;
const CHUNK_HEADER_BYTES = 8;
const SECTION_TRAILER_BYTES = 8;

function decodePrimarySection(stream, expectedBytes) {
  if (!(stream instanceof Uint8Array) || stream.length < SECTION_HEADER_BYTES + SECTION_TRAILER_BYTES ||
      !Number.isSafeInteger(expectedBytes) || expectedBytes < 1 || expectedBytes > MAX_PRIMARY_BYTES) return null;
  const bytes = Buffer.from(stream.buffer, stream.byteOffset, stream.byteLength);
  const sectionEnd = 4 + bytes.readUInt32LE(0);
  const trailer = sectionEnd - SECTION_TRAILER_BYTES;
  if (sectionEnd > bytes.length || trailer < SECTION_HEADER_BYTES ||
      !bytes.subarray(4, SECTION_HEADER_BYTES).equals(PARTITION_GUID) ||
      bytes.readBigUInt64LE(trailer) !== 0n) return null;

  const primary = Buffer.alloc(expectedBytes);
  let written = 0;
  for (let offset = SECTION_HEADER_BYTES; offset < trailer;) {
    if (trailer - offset < CHUNK_HEADER_BYTES) return null;
    const expandedBytes = bytes.readUInt32LE(offset);
    const compressedBytes = bytes.readUInt32LE(offset + 4);
    const start = offset + CHUNK_HEADER_BYTES;
    const end = start + compressedBytes;
    if (!compressedBytes || end > trailer || !expandedBytes || expandedBytes > expectedBytes - written) return null;
    let result;
    try {
      result = inflateSync(bytes.subarray(start, end), { maxOutputLength: expandedBytes, info: true });
    } catch {
      return null;
    }
    if (result.buffer.length !== expandedBytes || result.engine.bytesWritten !== compressedBytes) return null;
    result.buffer.copy(primary, written);
    written += expandedBytes;
    offset = end;
  }
  return written === expectedBytes ? primary : null;
}

module.exports = { decodePrimarySection };
