#!/usr/bin/env node
const { readFileSync, writeFileSync } = require("node:fs");
const { exportStep } = require("..");

const args = process.argv.slice(2);
const preserveTrimmedCylinders = args[0] === "--preserve-trimmed-cylinders";
if (preserveTrimmedCylinders) args.shift();
const [input] = args;
if (args.length !== 1) {
  console.error("Usage: open-sldprt [--preserve-trimmed-cylinders] <input.SLDPRT|->");
  process.exitCode = 2;
} else {
  try {
    const bytes = readFileSync(input === "-" ? 0 : input);
    writeFileSync(1, exportStep(bytes, { preserveTrimmedCylinders }));
  } catch (error) {
    console.error("open-sldprt: " + error.message);
    process.exitCode = 1;
  }
}
