#!/usr/bin/env node
const { readFileSync, writeFileSync } = require("node:fs");
const { exportStep, inspectPart } = require("..");

const args = process.argv.slice(2);
const preserveTrimmedCylinders = args[0] === "--preserve-trimmed-cylinders";
const inspect = args[0] === "--inspect";
if (inspect || preserveTrimmedCylinders) args.shift();
const [input] = args;
if (args.length !== 1 || ((inspect || preserveTrimmedCylinders) && ["--inspect", "--preserve-trimmed-cylinders"].includes(input))) {
  console.error("Usage: open-sldprt [--inspect | --preserve-trimmed-cylinders] <input.SLDPRT|->");
  process.exitCode = 2;
} else {
  try {
    const bytes = readFileSync(input === "-" ? 0 : input);
    const output = inspect ? JSON.stringify(inspectPart(bytes)) + "\n" : exportStep(bytes, { preserveTrimmedCylinders });
    writeFileSync(1, output);
  } catch (error) {
    console.error("open-sldprt: " + error.message);
    process.exitCode = 1;
  }
}
