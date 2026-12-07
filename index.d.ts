/** XYZ in model axes. Points and offsets use millimetres, directions are unit vectors. */
export type XYZ = [number, number, number];

export interface ExportOptions {
  /** Build a supported analytic model from native records and use the native trim repairs. */
  nativeModel?: boolean;
  /** Decode supported native periodic faces, intersection rings and swept surfaces. */
  nativePeriodicRings?: boolean;
  preserveTrimmedCylinders?: boolean;
}

export interface PartInspection {
  bodies: number;
  faces: number;
  edges: number;
  vertices: number;
  facesBySurface: Partial<Record<string, number>>;
}

export interface NativeVertex {
  vertexId: number;
  pointMm: XYZ;
}

export interface CylindricalFace {
  faceId: number;
  axisPointMm: XYZ;
  axisDirection: XYZ;
  radiusMm: number;
}

export interface PlanarFace {
  faceId: number;
  normal: XYZ;
  offsetMm: number;
}

export interface FaceBoundaries {
  bodies: Array<{
    bodyId: number;
    type: string;
    regions: Array<{
      type: string;
      shells: Array<{ faceUses: Array<{ faceId: number; reversed: boolean }> }>;
    }>;
  }>;
  vertices: NativeVertex[];
  edges: Array<{ edgeId: number; vertexIds: [number, number] | null }>;
  faces: Array<{
    faceId: number;
    loops: Array<{
      vertexId: number | null;
      edgeUses: Array<{ edgeId: number; forward: boolean }>;
    }>;
  }>;
}

export function exportStep(part: Uint8Array, options?: ExportOptions): string;
export function inspectPart(part: Uint8Array): PartInspection;
export function readCylindricalFaces(part: Uint8Array): CylindricalFace[];
export function readVertices(part: Uint8Array): NativeVertex[];
export function readFaceBoundaries(part: Uint8Array): FaceBoundaries;
export function readPlanarFaces(part: Uint8Array): PlanarFace[];
