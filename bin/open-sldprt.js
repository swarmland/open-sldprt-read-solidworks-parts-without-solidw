#!/usr/bin/env node
const { readFileSync, writeFileSync } = require("node:fs");
const { exportStep, inspectPart } = require("..");

const args = process.argv.slice(2);
const modes = ["--inspect", "--preserve-trimmed-cylinders", "--native-periodic-rings", "--native-model"];
const mode = modes.includes(args[0]) ? args.shift() : null;
const [input] = args;
if (args.length !== 1 || (mode && modes.includes(input))) {
  console.error("Usage: open-sldprt [--inspect | --preserve-trimmed-cylinders | --native-periodic-rings | --native-model] <input.SLDPRT|->");
  process.exitCode = 2;
} else {
  try {
    const bytes = readFileSync(input === "-" ? 0 : input);
    const output = mode === "--inspect" ? JSON.stringify(inspectPart(bytes)) + "\n" : exportStep(bytes, {
      preserveTrimmedCylinders: mode === "--preserve-trimmed-cylinders",
      nativePeriodicRings: mode === "--native-periodic-rings",
      nativeModel: mode === "--native-model",
    });
    writeFileSync(1, output);
  } catch (error) {
    console.error("open-sldprt: " + error.message);
    process.exitCode = 1;
  }
}
