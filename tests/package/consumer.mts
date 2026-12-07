import {
  exportStep, inspectPart, readCylindricalFaces, readFaceBoundaries, readPlanarFaces, readVertices,
  type XYZ,
} from "open-sldprt";

export function measure(bytes: Uint8Array) {
  const part = inspectPart(bytes);
  const cylinderCount = part.facesBySurface.cylinder ?? 0;
  const graph = readFaceBoundaries(bytes);
  const vertices = new Map(readVertices(bytes).map((v) => [v.vertexId, v.pointMm]));
  const startPoints: XYZ[] = [];
  for (const edge of graph.edges) {
    if (edge.vertexIds !== null) {
      const point = vertices.get(edge.vertexIds[0]);
      if (point) startPoints.push(point);
    }
  }
  return {
    solids: part.bodies,
    planes: readPlanarFaces(bytes).length,
    cylinders: readCylindricalFaces(bytes).length,
    histogramCylinders: cylinderCount,
    vertices: vertices.size,
    edgesWithStart: startPoints.length,
    step: exportStep(bytes, { preserveTrimmedCylinders: false }).startsWith("ISO-10303-21;"),
  };
}
