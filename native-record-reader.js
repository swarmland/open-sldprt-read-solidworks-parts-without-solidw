const { parasolid } = require("sldprt");
const { decodePrimarySection } = require("./native-primary-section");

const MAX_RECORD_VALUES = 100000;
const MIN_BYTES = { p: 2, d: 4, n: 2, u: 1, c: 1, l: 1, f: 8, v: 24 };

function recordLayouts(definitions) {
  return new Map(Object.entries(definitions).map(([type, fields]) => [
    Number(type),
    fields.split(" ").map((field) => {
      const [name, kind, count = "1"] = field.split(":");
      return [name, kind, count === "*" ? count : Number(count)];
    }),
  ]));
}

class InvalidNativeRecord extends Error {}

function nativeReader(part, { parsed, kind, source, configuration }, schema, layouts) {
  const { header, nodes, edits, binary, terminated, error, total } = parsed;
  if (kind !== "partition" || source !== configuration?.name || !/(?:^|\/)Config-\d+-Partition$/.test(source) ||
      header?.schema !== schema || header.littleEndian || !binary || !terminated || error) return null;
  // The dependency selects the named stream and supplies record spans.
  // Read the selected frame and supported record payloads without using node.values.
  const { partition } = parasolid;
  const stream = partition.streams(part)[source];
  const raw = decodePrimarySection(stream, total);
  if (!raw) return null;
  const locations = new Map(nodes.map((node) => [node.index, node]));
  if (locations.size !== nodes.length) return null;
  for (const { type, fields } of edits) {
    const expected = layouts.get(type);
    if (expected && (fields.length !== expected.length || !expected.every(([name, kind, count], i) =>
      fields[i].name === name && fields[i].kind === kind && fields[i].count === count))) return null;
  }
  const inlineEdits = new Map(edits.map(({ start, end }) => [start, end]));
  const decoded = new Map();

  function read(index, type) {
    const location = locations.get(index);
    if (!location || location.type !== type) return null;
    const layout = layouts.get(type);
    if (!layout) return null;
    if (decoded.has(index)) return decoded.get(index);
    const { start, end } = location;
    if (start < 0 || end > raw.length || start + 2 > end || raw.readUInt16BE(start) !== type) {
      throw new InvalidNativeRecord();
    }
    let position = inlineEdits.get(start + 2) ?? start + 2;
    if (position < start + 2 || position >= end) throw new InvalidNativeRecord();

    function take(size, readValue) {
      if (position + size > end) throw new InvalidNativeRecord();
      const value = readValue.call(raw, position);
      position += size;
      return value;
    }

    // Positive short pointers are one-based. A negative prefix adds another base-32767 digit.
    function pointer() {
      const high = take(2, raw.readInt16BE);
      if (high > 0) return high - 1;
      const low = take(2, raw.readInt16BE);
      if (high >= 0 || low <= 0) throw new InvalidNativeRecord();
      return low * 32767 - high - 1;
    }

    function scalar() {
      const value = take(8, raw.readDoubleBE);
      if (!Number.isFinite(value)) throw new InvalidNativeRecord();
      return value;
    }

    const integer = () => take(4, raw.readInt32BE);
    const byte = () => take(1, raw.readUInt8);
    const readers = {
      p: pointer,
      d: integer,
      n: () => take(2, raw.readInt16BE),
      u: byte,
      c: () => String.fromCharCode(byte()),
      l: () => {
        const value = byte();
        if (value > 1) throw new InvalidNativeRecord();
        return Boolean(value);
      },
      f: scalar,
      v: () => [scalar(), scalar(), scalar()],
    };
    // Variable-length records carry their array length before the record index.
    const variable = layout.find(([, , count]) => count === "*");
    const length = variable ? integer() : 0;
    if (length < 0 || length > MAX_RECORD_VALUES || pointer() !== index) throw new InvalidNativeRecord();
    const record = {};
    for (const [name, encoding, count] of layout) {
      const readValue = readers[encoding];
      if (count === 1) {
        record[name] = readValue();
      } else {
        const entries = count === "*" ? length : count;
        if (entries > (end - position) / MIN_BYTES[encoding]) throw new InvalidNativeRecord();
        record[name] = Array.from({ length: entries }, readValue);
      }
    }
    if (position !== end) throw new InvalidNativeRecord();
    decoded.set(index, record);
    return record;
  }

  return { read, nodes };
}

module.exports = { InvalidNativeRecord, nativeReader, recordLayouts };
