import re
import struct
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StreamFormatTest(unittest.TestCase):
    def test_published_records(self):
        note = (ROOT / "docs/sw2022-partition-record.md").read_text()
        rows = re.findall(
            r"^\| (sw2022-[\w-]+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| ([\da-f]{8}) \|$",
            note, re.MULTILINE,
        )
        self.assertCountEqual([r[0] for r in rows], [
            "sw2022-cube", "sw2022-translated", "sw2022-through-hole",
        ])
        for fixture, record, payload, compressed, inflated, crc in rows:
            with self.subTest(fixture=fixture):
                part = (ROOT / "tests/fixtures" / fixture / "model.SLDPRT").read_bytes()
                header = int(record)
                self.assertEqual(struct.unpack_from("<HHH", part, header + 4), (20, 6, 8))
                fields = struct.unpack_from("<IIIHH", part, header + 14)
                self.assertEqual(fields, (int(crc, 16), int(compressed), int(inflated), 27, 0))
                end = header + 30 + fields[3]
                shift = part[7] & 7
                name = bytes(((v << shift) | (v >> (8 - shift))) & 255
                             for v in part[header + 30:end])
                self.assertEqual(name, b"Contents/Config-0-Partition")
                self.assertEqual(end, int(payload))
                stream = zlib.decompress(part[end:end + int(compressed)], -15)
                self.assertEqual(len(stream), int(inflated))
                self.assertEqual(zlib.crc32(stream), int(crc, 16))
