const { step } = require("sldprt");
const { resolve } = require("sldprt/src/brep/procedural");
const { split } = require("sldprt/src/brep/split");
const { cross } = require("sldprt/src/geom/eval");
const { fromNative } = require("sldprt/src/step/export");

function writeStep(model) {
  const [face] = model.faces;
  if (model.faces.length !== 1 || face.surface?.type !== "sphere" ||
      face.loops.length !== 0 || model.edges.size !== 0 || model.vertices.size !== 0 ||
      model.bodies.length !== 1 || model.bodies[0].type !== "solid") {
    return fromNative(model).text;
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
