const { readBrep, brep } = require("sldprt");
const { writeStep } = require("./write-step");
const { readPeriodicRings } = require("./native-periodic-records");
const { readIntersectionRings } = require("./native-intersection-rings");
const { readRuledSweeps } = require("./native-ruled-sweep");
const { readBoundedSupports } = require("./native-bounded-patches");
const { nativeTrimReader } = require("./native-trim-records");
const { readAnalyticModel } = require("./native-analytic-model");

function readNativeBrep(part) {
  if (!(part instanceof Uint8Array)) {
    throw new TypeError("Expected SLDPRT bytes as a Buffer or Uint8Array");
  }
  return readBrep(part);
}

function readNativeModel(part) {
  return brep.model(readNativeBrep(part).parsed);
}

/** Convert native SLDPRT bytes to an ISO 10303-21 STEP document. */
function exportStep(part, options) {
  const native = readNativeBrep(part);
  const candidates = options?.nativeModel || options?.nativePeriodicRings ? {
    periodicRings: readPeriodicRings(part, native),
    intersectionRings: readIntersectionRings(part, native),
    ruledSweeps: readRuledSweeps(part, native),
    boundedPatches: readBoundedSupports(part, native),
    trimCharts: nativeTrimReader(part, native),
  } : {};
  const model = options?.nativeModel ? readAnalyticModel(part, native) : brep.model(native.parsed);
  return writeStep(model, options, candidates);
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
  return vertexRecords(readNativeModel(part));
}

function vertexRecords(model) {
  return Array.from(model.vertices.values(), ({ id, p }) => ({
    vertexId: id, pointMm: p.map((metres) => metres * 1000),
  }));
}

/** Return the native boundary incidence graph, including ring edges and point loops. */
function readFaceBoundaries(part) {
  const model = readNativeModel(part);
  return {
    bodies: model.bodies.map((body) => ({
      bodyId: body.id,
      type: body.type,
      regions: body.regions.map((region) => ({
        type: region.type,
        shells: region.shells.map((shell) => ({
          faceUses: [
            ...shell.faces.map((faceId) => ({ faceId, reversed: false })),
            ...shell.reversed.map((faceId) => ({ faceId, reversed: true })),
          ],
        })),
      })),
    })),
    vertices: vertexRecords(model),
    edges: Array.from(model.edges.values(), ({ id, v }) => ({
      edgeId: id, vertexIds: v ? [...v] : null,
    })),
    faces: model.faces.map(({ id, loops }) => ({
      faceId: id,
      loops: loops.map(({ coedges, vertex }) => ({
        vertexId: vertex ?? null,
        edgeUses: coedges.map(({ edge, sense }) => ({ edgeId: edge, forward: sense })),
      })),
    })),
  };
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

/** Face-oriented plane equations in model-space millimetres. */
function readPlanarFaces(part) {
  const { faces } = readNativeModel(part);
  return faces.filter(({ surface }) => surface.type === "plane").map(({ id, surface, sameSense }) => {
    const normal = surface.n.map((component) => sameSense ? component : -component);
    const offsetMm = normal.reduce((sum, component, i) => sum + component * surface.p[i] * 1000, 0);
    return { faceId: id, normal, offsetMm };
  });
}

module.exports = { exportStep, inspectPart, readCylindricalFaces, readVertices, readFaceBoundaries, readPlanarFaces };
