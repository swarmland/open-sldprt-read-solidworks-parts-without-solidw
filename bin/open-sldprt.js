#!/usr/bin/env node
const { readFileSync, writeFileSync } = require("node:fs");
const { exportStep } = require("..");

const [input] = process.argv.slice(2);
if (process.argv.length !== 3) {
  console.error("Usage: open-sldprt <input.SLDPRT|->");
  process.exitCode = 2;
} else {
  try {
    const bytes = readFileSync(input === "-" ? 0 : input);
    writeFileSync(1, exportStep(bytes));
  } catch (error) {
    console.error("open-sldprt: " + error.message);
    process.exitCode = 1;
  }
}
