const { createHash } = require("node:crypto");
const { execFileSync } = require("node:child_process");
const { readdirSync, readFileSync, statSync } = require("node:fs");
const { release } = require("node:os");
const { join, relative, resolve } = require("node:path");

function measure() {
  const { exportStep } = require("..");
  const input = readFileSync(0);
  const start = performance.now();
  const step = exportStep(input);
  const conversionMs = performance.now() - start;
  return {
    pid: process.pid,
    conversionMs,
    peakRssKiB: process.resourceUsage().maxRSS,
    stepBytes: Buffer.byteLength(step),
  };
}

function benchmark(root) {
  const parts = readdirSync(root, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map(({ name }) => {
      const native = join(root, name, "model.SLDPRT");
      const reference = join(root, name, "model.step");
      if (!statSync(reference).isFile() || !statSync(native).isFile()) {
        throw new Error("Expected a native and STEP file in " + name);
      }
      return { native, size: statSync(native).size };
    })
    .sort((a, b) => b.size - a.size || a.native.localeCompare(b.native));
  if (!parts.length) throw new Error("No paired fixtures in " + root);
  const input = readFileSync(parts[0].native);
  const samples = [];
  for (let i = 0; i < 3; i++) {
    const stdout = execFileSync(process.execPath, [__filename, "--worker"], { input });
    samples.push(JSON.parse(stdout));
  }
  return {
    node: process.version,
    platform: process.platform,
    arch: process.arch,
    osRelease: release(),
    fixture: relative(root, parts[0].native),
    inputBytes: input.length,
    sha256: createHash("sha256").update(input).digest("hex"),
    samples,
  };
}

const result = process.argv[2] === "--worker"
  ? measure()
  : benchmark(resolve(process.argv[2] || join(__dirname, "../tests/fixtures")));
console.log(JSON.stringify(result, null, 2));
