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

The native geometry reader and STEP writer come from the pinned Apache-2.0 dependency [solidworks-converters](https://github.com/blussyya/solidworks-converters/tree/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16). Its LICENSE and NOTICE accompany the package. The paired regression currently covers three SolidWorks 2022 parts, including a translated cube and a block with a cylindrical through-hole.

Run `npm test` for the byte-input API and follow the [fixture instructions](tests/fixtures/sw2022-cube/README.md) to verify the exported solid against the SolidWorks STEP reference.

Run `npm run --silent benchmark` after `npm ci` to benchmark the largest paired native fixture. The JSON report identifies the input by size and SHA-256. Each of three fresh Node processes times only the conversion and reports its whole-process peak resident memory in KiB. Use the reported Node version and operating system when comparing runs. This command needs only the converter's runtime dependencies.
