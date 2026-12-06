# Locating the geometry stream in a SolidWorks 2022 part

The three native fixtures listed below store a stream named `Contents/Config-0-Partition`. Its outer record identifies and compresses a payload that the pinned reader uses to recover the boundary representation. This note describes the envelope observed in these specific files. Other releases and configurations require separate evidence.

## Record layout

Offsets are bytes relative to the start of the record. Multibyte integers are unsigned and little-endian.

| Offset | Size | Observed content |
| --- | --- | --- |
| 0 | 4 | Record prefix. The six bytes immediately after it provide a search candidate. |
| 4 | 6 | Three 16-bit values, 20, 6 and 8. Their byte representation is `14 00 06 00 08 00`. |
| 10 | 4 | Uninterpreted here. |
| 14 | 4 | CRC-32 of the inflated payload. |
| 18 | 4 | Compressed payload size in bytes. |
| 22 | 4 | Inflated payload size in bytes. |
| 26 | 2 | Encoded name length, 27 for this stream. |
| 28 | 2 | Extra-field length, zero in these records. |
| 30 | 27 | Encoded name bytes. Rotate each byte left by the low three bits of file byte 7 to recover ASCII. |
| 57 | varies | Raw DEFLATE payload in these examples. |

For the origin cube, the six-byte pattern begins at byte 8446. Subtract four to get record offset 8442. The 30-byte header and 27-byte name place the first compressed byte at 8499. Inflating 3465 bytes yields 3460 bytes with CRC-32 `f725c9ba`. A pattern match alone does not identify a geometry record. Check the decoded name, boundaries, inflated length and checksum.

## Measured fixture records

| Fixture | Record offset | Payload offset | Compressed bytes | Inflated bytes | CRC-32 |
| --- | ---: | ---: | ---: | ---: | --- |
| sw2022-cube | 8442 | 8499 | 3465 | 3460 | f725c9ba |
| sw2022-translated | 8356 | 8413 | 3492 | 3487 | 337cccf1 |
| sw2022-through-hole | 9333 | 9390 | 5326 | 5321 | 113c21a5 |

The fixture test reads this table, extracts the named records at those offsets, inflates their bytes and checks each checksum. Run it with `python -m unittest discover -s tests -p test_stream_format.py -v`. It uses only the Python standard library.

The inflated bytes are input to the Parasolid body reader. A record checksum establishes byte integrity. The paired STEP tests independently check the exported geometry. The field interpretation follows the pinned Apache-2.0 implementation, with the table measured from this project's native fixtures. [Container reader](https://github.com/blussyya/solidworks-converters/blob/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16/src/container/modern.js) · [Partition reader](https://github.com/blussyya/solidworks-converters/blob/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16/src/parasolid/partition.js)
