const { curvePoint } = require("sldprt/src/geom/eval");

/** An exact cubic rational Bézier representation of a short, increasing ellipse arc. */
function cubicEllipseArc(ellipse, start, end) {
  const sweep = end - start;
  if (!(sweep > 0 && sweep <= Math.PI / 2 + 1e-12)) return null;

  // Construct in the ellipse's local frame to keep translation out of the weights.
  const local = { ...ellipse, c: [0, 0, 0] };
  const first = curvePoint(local, start);
  const last = curvePoint(local, end);
  const midpoint = curvePoint(local, (start + end) / 2);
  const weight = Math.cos(sweep / 2);

  // The homogeneous quadratic controls are (first,1), (midpoint,weight), (last,1).
  // Degree elevation blends each endpoint with twice the middle control.
  const inner = (endpoint) => endpoint.map((v, i) => (v + 2 * midpoint[i]) / (1 + 2 * weight));
  const ctrl = [first, inner(first), inner(last), last].map(
    (point) => point.map((v, i) => v + ellipse.c[i]),
  );
  const innerWeight = (1 + 2 * weight) / 3;
  return {
    type: "bspline", degree: 3, ctrl, weights: [1, innerWeight, innerWeight, 1],
    knots: [start, start, start, start, end, end, end, end],
  };
}

module.exports = { cubicEllipseArc };
