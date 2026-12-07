import hashlib
import re
import struct
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LegacyStreamFormatTest(unittest.TestCase):
    def test_directory_and_sections(self):
        part = (ROOT / "tests/fixtures/sw2011-through-hole/model.SLDPRT").read_bytes()
        note = (ROOT / "docs/sw2011-partition-record.md").read_text()
        self.assertEqual(part[:8].hex(), "d0cf11e0a1b11ae1")
        self.assertEqual(struct.unpack_from("<HHH", part, 26), (3, 0xfffe, 9))
        self.assertEqual(struct.unpack_from("<I", part, 44)[0], 2)
        fat_sectors = struct.unpack_from("<II", part, 76)
        self.assertEqual(fat_sectors, (3, 126))
        fat = []
        for sector in fat_sectors:
            fat.extend(struct.unpack_from("<128I", part, (sector + 1) * 512))

        def chain(start):
            ids = []
            while start != 0xfffffffe:
                self.assertLess(start, len(fat))
                self.assertNotIn(start, ids)
                ids.append(start)
                start = fat[start]
            return ids

        directory = chain(struct.unpack_from("<I", part, 48)[0])
        self.assertEqual(directory, [2, 4, 5, 6, 7, 95, 96, 97, 102, 103])
        matches = []
        for sector in directory:
            for slot in range(4):
                offset = (sector + 1) * 512 + slot * 128
                length, kind = struct.unpack_from("<HB", part, offset + 64)
                if kind == 2 and part[offset:offset + length].decode("utf-16le") == "Config-0-Partition\0":
                    matches.append(offset)
        self.assertEqual(matches, [50176])
        first, size = struct.unpack_from("<II", part, matches[0] + 116)
        self.assertEqual((first, size), (112, 4782))
        blocks = chain(first)
        self.assertEqual(blocks, list(range(112, 122)))
        stream = b"".join(part[(i + 1)*512:(i + 2)*512] for i in blocks)[:size]
        self.assertIn(hashlib.sha256(stream).hexdigest(), note)

        rows = re.findall(r"^\| (partition|deltas) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| ([0-9a-f]{64}) \|$", note, re.M)
        self.assertEqual([row[0] for row in rows], ["partition", "deltas"])
        cursor = 0
        for kind, offset, size, compressed, inflated, checksum in rows:
            self.assertEqual(cursor, int(offset))
            length, marker, output_size, input_size = struct.unpack_from("<I16sII", stream, cursor)
            self.assertEqual((length, input_size, output_size), tuple(map(int, (size, compressed, inflated))))
            self.assertEqual(marker.hex(), "231dd571da8148a2a85898b21b89ef99")
            start = cursor + 28
            data = zlib.decompress(stream[start:start + input_size])
            cursor += 4 + length
            self.assertEqual(stream[start + input_size:cursor], bytes(8))
            self.assertEqual(len(data), output_size)
            self.assertEqual(hashlib.sha256(data).hexdigest(), checksum)
            self.assertIn(f"TRANSMIT FILE ({kind})".encode(), data)
            self.assertIn(b"SCH_2201236_20000_13006", data)
        self.assertEqual(cursor, len(stream))
