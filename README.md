# open-sldprt-read-solidworks-parts-without-solidw
Open .SLDPRT: read SolidWorks parts without SolidWorks: A standalone open-source library that decodes SolidWorks .SLDPRT geometry, tested against paired STEP exports.

## Export a part to STEP

Use Node.js 18 or newer and run `npm ci`. The library accepts native part bytes and returns STEP text. Conversion runs locally. Unsupported geometry or unreadable input can raise an error.

```js
const fs = require("node:fs");
const { exportStep } = require("./");
const part = fs.readFileSync("model.SLDPRT");
fs.writeFileSync("model.step", exportStep(part));
```

The native geometry reader and STEP writer come from the pinned Apache-2.0 dependency [solidworks-converters](https://github.com/blussyya/solidworks-converters/tree/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16). Its LICENSE and NOTICE accompany the package. The paired regression currently covers four SolidWorks 2022 parts, including a translated cube, a block with a cylindrical through-hole, and an open shell.

Run `npm test` for the byte-input API and follow the [fixture instructions](tests/fixtures/sw2022-cube/README.md) to verify the exported solid against the SolidWorks STEP reference.

Run `npm run --silent benchmark` after `npm ci` to benchmark the largest paired native fixture. The JSON report identifies the input by size and SHA-256. Each of three fresh Node processes times only the conversion and reports its whole-process peak resident memory in KiB. Use the reported Node version and operating system when comparing runs. This command needs only the converter's runtime dependencies.

## Compare a native part with its STEP reference

With the Node dependencies and the [Python verification dependency](tests/fixtures/sw2022-cube/README.md) installed, run:

```sh
python scripts/verify_pair.py part.SLDPRT reference.step
```

This command compares one solid in model coordinates. Its JSON report gives six signed bounding-box deltas in mm, signed volume delta in mm³, unique topology counts, and the volumes of material missing from or added to the export. Length tolerance is 1e-6 mm, volume tolerance is 1e-6 mm³, and counts must match exactly. Exit codes are 0 for a match, 1 for a geometric mismatch, and 2 for an input or processing error.

For byte offsets, field meanings, and examples from the fixtures, see the [SolidWorks 2022 geometry stream record](docs/sw2022-partition-record.md).
