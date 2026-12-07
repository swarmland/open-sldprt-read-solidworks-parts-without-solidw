const { readBrep, brep } = require("sldprt");
const { writeStep } = require("./write-step");

function readNativeModel(part) {
  if (!(part instanceof Uint8Array)) {
    throw new TypeError("Expected SLDPRT bytes as a Buffer or Uint8Array");
  }
  return brep.model(readBrep(part).parsed);
}

/** Convert native SLDPRT bytes to an ISO 10303-21 STEP document. */
function exportStep(part, options) {
  return writeStep(readNativeModel(part), options);
}

/** Inspect the geometry stored in the native boundary representation. */
function inspectPart(part) {
  const model = readNativeModel(part);
  const facesBySurface = {};
  for (const { surface } of model.faces) {
    const kind = surface.type;
    facesBySurface[kind] = (facesBySurface[kind] || 0) + 1;
  }
  return {
    bodies: model.bodies.length,
    faces: model.faces.length,
    edges: model.edges.size,
    vertices: model.vertices.size,
    facesBySurface,
  };
}

/** Return original boundary vertices in model-space millimetres. */
function readVertices(part) {
  return Array.from(readNativeModel(part).vertices.values(), ({ id, p }) => ({
    vertexId: id, pointMm: p.map((metres) => metres * 1000),
  }));
}

/** Return native cylindrical supporting surfaces in model-space millimetres. */
function readCylindricalFaces(part) {
  const { faces } = readNativeModel(part);
  return faces.filter(({ surface }) => surface.type === "cylinder").map(({ id, surface }) => ({
    faceId: id,
    axisPointMm: surface.p.map((metres) => metres * 1000),
    axisDirection: [...surface.a],
    radiusMm: surface.r * 1000,
  }));
}

module.exports = { exportStep, inspectPart, readCylindricalFaces, readVertices };
