# From the partition payload to the first Parasolid node

The [2011 compound-file example](sw2011-partition-record.md) and [2022 geometry stream record](sw2022-partition-record.md) locate the saved partition stream. This note starts inside its first inflated section. Byte 0 is the first byte of the neutral binary transmit payload. The offsets below are identical in these three measured files because their description and schema strings have equal lengths.

| Offset | Bytes | Meaning in these payloads |
| ---: | ---: | --- |
| 0 | 4 | Neutral binary marker, hex `50 53 00 00`. |
| 4 | 2 | Big-endian description length, 63 bytes. |
| 6 | 63 | ASCII description beginning with `: TRANSMIT FILE (partition) created by modeller version ` and ending with the seven-digit modeller identifier. |
| 69 | 4 | Big-endian schema name length, 23 bytes. |
| 73 | 23 | ASCII schema name. |
| 96 | 2 | Big-endian maximum node type count. |
| 98 | 4 | Big-endian user-field size, zero in each example. |
| 102 | 2 | First node type, 101. The node stream starts here. |

Use each string length to find the following field. Neither string includes a terminating NUL in its declared length. The first node's schema edit follows its type, so the node index occurs later in the stream. The inner payload integers here are big-endian even though the surrounding partition chunk lengths are little-endian.

| Fixture directory under tests | Schema name | Maximum node types |
| --- | --- | ---: |
| fixtures/sw2011-through-hole | SCH_2201236_20000_13006 | 186 |
| native-fixtures/nist-sw2018-ftc09 | SCH_3000269_30000_13006 | 205 |
| fixtures/sw2022-through-hole | SCH_3301247_33103_13006 | 230 |

Run `node --test tests/transmit-header.test.js` from the checkout. The test extracts the native partition bytes and reads the fields with big-endian integer operations before comparing them with the table. The measured layout applies to these neutral binary examples. The pinned reader also supports other header forms. [Parasolid XT reader](https://github.com/blussyya/solidworks-converters/blob/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16/src/parasolid/xt.js)

The [worked cylinder record](parasolid-cylinder-record.md) follows a bore face to its surface and decodes the axis and radius from the inflated payload.
