const { toSTEP } = require("sldprt");

/** Convert native SLDPRT bytes to an ISO 10303-21 STEP document. */
function exportStep(part) {
  if (!(part instanceof Uint8Array)) {
    throw new TypeError("Expected SLDPRT bytes as a Buffer or Uint8Array");
  }
  return toSTEP(part, { mode: "exact" }).text;
}

module.exports = { exportStep };
