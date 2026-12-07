const { step } = require("sldprt");
const { resolve } = require("sldprt/src/brep/procedural");
const { split } = require("sldprt/src/brep/split");
const { cross } = require("sldprt/src/geom/eval");
const { fromNative } = require("sldprt/src/step/export");

const { cubicEllipseArc } = require("./ellipse-arc");

const { splitKeepingBoundedCylinders } = require("./bounded-cylinders");

const { withPeriodicRings } = require("./periodic-ring-export");
const { withIntersectionRings } = require("./torus-intersection-export");
const { withRuledSweeps } = require("./native-ruled-sweep");
const { withBoundedPatches } = require("./native-bounded-patches");
const { withAnalyticTrimCharts } = require("./analytic-trim-charts");

function adaptEllipseArcs(model) {
  for (const edge of model.edges.values()) {
    if (edge.curve.type !== "ellipse" || edge.pcurves?.length) continue;
    // The writer uses sameSense for traversal. Keep the curve parameter increasing.
    const arc = cubicEllipseArc(edge.curve, Math.min(edge.t0, edge.t1), Math.max(edge.t0, edge.t1));
    if (arc) edge.curve = arc;
  }
}

function writeStep(model, { preserveTrimmedCylinders = false } = {}, { periodicRings, intersectionRings, ruledSweeps, boundedPatches, trimCharts } = {}) {
  if (intersectionRings) {
    const repaired = withIntersectionRings(model, intersectionRings);
    if (repaired) {
      adaptEllipseArcs(repaired);
      return step.write(repaired, {
        description: `Open SLDPRT decoded ${intersectionRings.size} native torus-cylinder intersection rings`,
      });
    }
  }
  if (periodicRings) {
    const periodic = withPeriodicRings(model, periodicRings);
    if (periodic) {
      adaptEllipseArcs(periodic);
      return step.write(periodic, { description: `Open SLDPRT decoded ${periodicRings.size} native periodic faces` });
    }
  }
  const ruled = ruledSweeps && withRuledSweeps(model, ruledSweeps);
  if (boundedPatches) {
    const repaired = withBoundedPatches(model, boundedPatches);
    if (repaired) {
      adaptEllipseArcs(repaired.model);
      return step.write(repaired.model, {
        description: `Open SLDPRT retained ${repaired.count} native bounded patches`,
      });
    }
  }
  if (trimCharts) {
    const repaired = withAnalyticTrimCharts(ruled?.model ?? model, trimCharts);
    if (repaired) {
      const changes = [];
      if (repaired.count) changes.push(`retained ${repaired.count} native analytic trim charts`);
      if (ruled) changes.push(`decoded ${ruled.count} native ruled sweeps`);
      if (repaired.reframed) changes.push(`reframed ${repaired.reframed} native spherical trims`);
      const description = "Open SLDPRT " + changes.join(" and ");
      return step.write(repaired.model, { description, uncertainty: repaired.uncertainty });
    }
  }
  if (ruled) {
    return fromNative(ruled.model, {
      description: `Open SLDPRT decoded ${ruled.count} native ruled sweeps`,
    }).text;
  }
  const [face] = model.faces;
  const wholeSphere = model.faces.length === 1 && face.surface?.type === "sphere" &&
    face.loops.length === 0 && model.edges.size === 0 && model.vertices.size === 0 &&
    model.bodies.length === 1 && model.bodies[0].type === "solid";
  if (!wholeSphere) {
    const hasEllipse = Array.from(model.edges.values()).some((edge) => edge.curve?.type === "ellipse");
    if (!hasEllipse && !preserveTrimmedCylinders) return fromNative(model).text;

    const resolved = resolve(model);
    const { fittedCurves, fittedSurfaces, pcurveEdges, tolerantEdges, maxError, maxEdgeGap } = resolved.report;
    if (fittedCurves || fittedSurfaces || pcurveEdges || tolerantEdges || maxError || maxEdgeGap) {
      return fromNative(model).text;
    }
    const kept = preserveTrimmedCylinders && splitKeepingBoundedCylinders(resolved);
    if (!kept && !hasEllipse) return fromNative(model).text;
    const bounded = kept || split(resolved);
    adaptEllipseArcs(bounded);
    return step.write(bounded);
  }

  // The splitter places the hemispheres' common circle in the native (axis, X) plane.
  // Put the STEP poles on its normal, leaving both 3D trimming curves unchanged.
  // This untrimmed analytic input has no pcurves or fitted geometry to reparameterize.
  const hemispheres = split(resolve(model));
  const pole = cross(face.surface.a, face.surface.x);
  for (const hemisphere of hemispheres.faces) {
    hemisphere.surface = { ...hemisphere.surface, a: pole };
  }
  return step.write(hemispheres);
}

module.exports = { writeStep };
