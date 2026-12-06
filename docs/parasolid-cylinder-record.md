# Reading the through-hole cylinder from its native face

The 2011 and 2022 through-hole fixtures describe a 5 mm diameter bore along the negative Z axis. Each face points to a supporting cylinder. The cylinder points back to its owning face. The two links use node indices within the transmit stream. The separate four-byte node ID on the face is the identifier returned by the library as `faceId`.

All offsets in this example start at byte zero of the first inflated neutral binary partition. Follow the [transmit header example](parasolid-transmit-header.md) to extract that payload. The following positions were measured in the two repository fixtures.

| Release | FACE start | FACE.surface offset | Face index | Face ID | CYLINDER start | Cylinder index | Cylinder ID |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SW2011 | 5207 | 5233 | 120 | 151 | 4295 | 128 | 164 |
| SW2022 | 5524 | 5550 | 117 | 180 | 5717 | 129 | 193 |

Read each positive two-byte reference code here as a big-endian integer and subtract one. In SW2022 the face surface code is hex `0082`, which yields cylinder index 129. The cylinder owner code is hex `0076`, which yields face index 117. The SW2011 cylinder precedes its face in the stream. A reader needs to resolve references in either direction.

| Offset from CYLINDER start | Size in bytes | Field in these two files |
| ---: | ---: | --- |
| 0 | 2 | Type 51 (CYLINDER). |
| 2 | 1 | First occurrence of this type uses schema edit byte FF. |
| 3 | 2 | Encoded cylinder index. |
| 5 | 4 | Cylinder node ID, big-endian integer. |
| 9 | 10 | Five short reference codes for attribute groups, owner, next, previous and geometric owner. Owner starts at offset 11. |
| 19 | 1 | Surface sense, ASCII minus. |
| 20 | 24 | Axis point in metres, (0.005, 0.005, 0.01). |
| 44 | 24 | Unit axis direction, (0, 0, −1). |
| 68 | 8 | Radius in metres, approximately 0.0025. |
| 76 | 24 | Transverse unit direction, (−1, 0, −0). |

Read each geometric component as a big-endian IEEE 754 binary64. Multiplying the point and radius by 1000 gives millimetres. The directions are unitless. These offsets describe first occurrences of type 51 with this schema edit and short references. Use the active schema and encoded field lengths when walking other records.

Run `node --test tests/cylinder-record.test.js` to check the raw fields and compare the decoded geometry with the public API.
