# Locating geometry in the SolidWorks 2011 through-hole fixture

The [2011 bored prism](../tests/fixtures/sw2011-through-hole/README.md) stores its geometry in an OLE compound file. All offsets below use bytes and all container integers use little-endian order. The measurements describe this file.

## From file header to named stream

The first eight bytes are `d0 cf 11 e0 a1 b1 1a e1`. The major version at offset 26 is 3. The sector shift at offset 30 is 9, giving 512-byte regular sectors. Regular sector *n* starts at file offset `(n + 1) * 512`.

1. The FAT sector count at offset 44 is 2. The first two entries in the header DIFAT at offset 76 identify sectors 3 and 126. Concatenate their 32-bit entries to obtain the FAT.
2. The directory begins at sector 2, as recorded at offset 48. Following the FAT gives sectors 2, 4, 5, 6, 7, 95, 96, 97, 102 and 103. The directory entry for `Config-0-Partition` starts at file offset 50176. Its UTF-16LE name is followed by a name-length field at entry offset 64 and a stream type of 2 at offset 66.
3. The entry gives start sector 112 at offset 116 and a logical length of 4782 bytes at offset 120. The size exceeds the 4096-byte mini-stream cutoff, so follow the regular FAT. Sectors 112 through 121 contain the stream, beginning at file offset 57856. Trim the final sector to the declared length. The stream SHA-256 is `e18d5a291186ddd77db3dc11321536abf6adde14fcb60027eec7e3c2b73dd54b`.

## Inside the stream

Each section starts with a four-byte length that excludes the length field itself. Next comes the 16-byte marker `231dd571da8148a2a85898b21b89ef99`. In each of these two sections, offsets 20 and 24 contain the inflated and compressed lengths of a single chunk. The zlib data starts at offset 28 and eight zero bytes follow it. The inflated transmit descriptions identify the sections and both carry the schema `SCH_2201236_20000_13006`.

| Section | Stream offset | Section length field | Compressed bytes | Inflated bytes | Inflated SHA-256 |
| --- | ---: | ---: | ---: | ---: | --- |
| partition | 0 | 2998 | 2966 | 6603 | 08b56ddd680366b0515bc4dd5abdda972771d0204bf617cd0c77961dfcb92ea8 |
| deltas | 3002 | 1776 | 1744 | 3697 | a1ba0ea5dcbba574c2f7d3a6401aab4794f938d2841c5078d29dcd363d004325 |

Run `python -m unittest discover -s tests -p test_legacy_stream_format.py` to traverse the directory and FAT and verify the table against the original bytes. The implementation also handles other layouts. [Container reader](https://github.com/blussyya/solidworks-converters/blob/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16/src/container/ole.js) · [Partition reader](https://github.com/blussyya/solidworks-converters/blob/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16/src/parasolid/partition.js)
