# open-sldprt-read-solidworks-parts-without-solidw
Open .SLDPRT: read SolidWorks parts without SolidWorks: A standalone open-source library that decodes SolidWorks .SLDPRT geometry, tested against paired STEP exports.

## Install in a downstream Node project

Run `npm pack` in the source checkout to create `open-sldprt-0.1.0.tgz`. In the downstream project, run `npm install /path/to/open-sldprt-0.1.0.tgz`. Import the library with `require("open-sldprt")` or run `npx --no-install open-sldprt part.SLDPRT > part.step`. ES modules and TypeScript consumers can use named imports such as `import { readFaceBoundaries } from "open-sldprt"`. The tarball includes declarations for byte inputs, millimetre coordinates and nullable boundary records. Installation fetches the pinned reader dependency. Conversion runs locally. The fixture suite and Python verification commands below run from the source checkout.

## Export a part to STEP

Use Node.js 18 or newer and run `npm ci`. The library accepts native part bytes and returns STEP text. Conversion runs locally. Unsupported geometry or unreadable input can raise an error.

From the checkout, convert a file to STEP with:

```sh
node bin/open-sldprt.js part.SLDPRT > part.step
```

Use `-` to read native bytes from standard input. The command writes diagnostics to standard error and returns a nonzero exit code on failure. The library API is also available:

```js
const fs = require("node:fs");
const { exportStep } = require("./");
const part = fs.readFileSync("model.SLDPRT");
fs.writeFileSync("model.step", exportStep(part));
```

The native geometry reader and STEP writer come from the pinned Apache-2.0 dependency [solidworks-converters](https://github.com/blussyya/solidworks-converters/tree/78cfd940ba053f0b80a72e3d2d9ac92e14a0fc16). Its LICENSE and NOTICE accompany the package. The paired regression currently covers twelve SolidWorks 2022 parts, including a translated cube, a block with a cylindrical through-hole, an open shell, a cone, a spline loft, a cube with a split face, a torus, a sphere, crossed cylinders, and blocks with rounded and chamfered edges.

Run `npm test` for the byte-input API and follow the [fixture instructions](tests/fixtures/sw2022-cube/README.md) to verify the exported solid against the SolidWorks STEP reference.

Run `npm run --silent benchmark` after `npm ci` to benchmark the largest checked-in native part across both fixture collections. The default path is relative to the repository. Pass a paired corpus directory to measure its largest input and report its path relative to that corpus. The JSON report identifies the input by size and SHA-256. Each of three fresh Node processes times only the conversion and reports its whole-process peak resident memory in KiB. Use the reported Node version and operating system when comparing runs. This command needs only the converter's runtime dependencies. The hosted build retains the default report as `benchmark-repository` before installing the Python CAD dependency. Each hosted release job runs the same benchmark over its complete pinned corpus. Download the workflow artifacts named `benchmark-SW2011` and `benchmark-SW2022` for the input identity and all three timing and memory samples.

The [real-world CAD cohort](docs/real-world-corpus.md) tracks licensed, same-part STEP comparisons for published multi-feature hardware.

## Compare a native part with its STEP reference

With the Node dependencies and the [Python verification dependency](tests/fixtures/sw2022-cube/README.md) installed, run:

```sh
python scripts/verify_pair.py part.SLDPRT reference.step
```

This command compares one solid in model coordinates. Its JSON report gives six signed bounding-box deltas in mm, signed volume delta in mm³, unique topology counts, and the volumes of material missing from or added to the export. Length tolerance is 1e-6 mm, volume tolerance is 1e-6 mm³, and counts must match exactly. Exit codes are 0 for a match, 1 for a geometric mismatch, and 2 for an input or processing error.

For each substantial Boolean difference component, the verifier checks its centre of mass for retained material. If that point lies sufficiently far inside both the component and the subtracted solid to establish an overlap above the volume tolerance, the verifier returns processing status 2. Its diagnostic records the point, shell clearances and raw cut volume. A centre in a cavity provides no such evidence.

Pass `--check-surface-area` to also compare the imported solid surface areas in mm² using the analytic and spline surfaces. The report gives the signed area delta in mm² and as a percentage of the reference area. The pair must match within 0.5% along with the existing tolerances. The same option is available for the corpus command.

Pass `--check-vertices` in either comparison command to require the same number of unique topological vertices after STEP import. The resulting counts can include vertices introduced during STEP export, for example at surface seams.

Pass `--check-surface-distance` in either comparison command to measure sampled symmetric Hausdorff distance. The report gives the maximum nearest-boundary distance in each direction and the larger of the two as a percentage of the reference bounding-box diagonal. The default opt-in limit is 0.1%. Pass `--surface-distance-limit-percent 0.01` to enable the tighter check used in hosted CI. The verifier samples mesh nodes and triangle interiors with a requested linear deflection of one quarter of the selected limit and an angular deflection of 0.2 radians. It measures against the exact trimmed faces, including cavity walls. The finite set of samples estimates the distance and can miss maxima between samples.

Pass `--check-shells` in either comparison command to check closure and orientation after STEP import. It compares the two solids' shell inventories and requires closed wires and connected faces in each shell. Each ordinary edge must occur twice in opposite directions, including seams where both occurrences belong to one face. Pole edges marked degenerate by Open CASCADE are counted separately. Incident edges at an ordinary vertex must form one connected cycle, and different shells cannot share a topological vertex.

Pass `--check-export-schema` in either comparison command to check the generated STEP before shape transfer. The verifier checks the ISO 10303-21 file markers, header records and AP214 declaration, rejects malformed attributes or references flagged by Open CASCADE and rejects unknown entity types. This is a structural and model-diagnostic check. EXPRESS WHERE, UNIQUE and global rule coverage is outside its scope. Archived STEP references keep their original schema and import path. [Open CASCADE model checks](https://dev.opencascade.org/doc/occt-7.9.0/refman/html/class_i_f_select___work_session.html) · [NIST structural validation scope](https://nvlpubs.nist.gov/nistpubs/ams/NIST.AMS.200-12.pdf#page=78)

Pass `--check-topology` in either comparison command to require an exact match between the typed STEP boundary graphs. The check preserves solid, shell and face membership, outer and inner wires, shared edges, endpoint and face-internal vertex occurrences, and oriented cyclic order in each wire. It compares structure independently of entity numbering or a wire's starting edge. Geometry measurements still use the independent STEP surface and solid checks.

Pass `--check-units` in either comparison command to require the same effective STEP length, plane-angle and solid-angle scales. The report includes both declared unit names and conversion factors obtained from the original shape contexts. Length is expressed relative to millimetres, plane angle to radians and solid angle to steradians.

Pass `--check-geometry-types` in either comparison command to require the same imported surface and curve types at corresponding boundary graph nodes. The report gives both sides' type histograms with collapsed edges grouped as `degenerate`. The check classifies physical STEP boundaries after import, so parameter-space helper curves do not add boundary edges.

Pass `--probe-mm X Y Z` once per model-space coordinate to classify that point in both solids. The report preserves probe order and records `in`, `out`, `on` or `unknown`. For a point inside both solids it also reports the distance in millimetres to the closest shell on each side, including cavity walls. These measurements supplement the full comparison.

Some STEP references include detached construction geometry alongside a single solid. For a comparison scoped to that solid, run `python scripts/verify_pair.py --allow-reference-wireframe part.SLDPRT reference.step`. The report identifies the scope and counts omitted reference edges, wires and vertices. It still checks the entire native export. Multiple reference solids, face or shell siblings, and multiple transfer roots produce an input error. The default command and batch corpus verifier require a single solid without sibling geometry.

The [Parasolid transmit header](docs/parasolid-transmit-header.md) shows how to read the schema identifier from the first inflated partition on three releases. For outer-container offsets, see the [SolidWorks 2022 geometry stream record](docs/sw2022-partition-record.md) and the [worked SolidWorks 2011 compound-file example](docs/sw2011-partition-record.md).

To review an entire local corpus, run `python scripts/verify_corpus.py tests/fixtures`. Each immediate subdirectory is one case and must contain `model.SLDPRT` and `model.step`. The report retains every pair's deltas and distinguishes mismatches (exit 1) from processing errors (exit 2). It continues after either and exits 0 when every pair passes.

For the broader survey, point the command at `test files new/SW2022` in a local checkout of the [controlled corpus at revision 2ffa194](https://github.com/blussyya/sldprt-research-dump/tree/2ffa1943ee860ac62010624523811fef06c4d0b5/test%20files%20new/SW2022). On Darwin arm64 with the pinned verification dependency, all 24 SW2022 pairs and all 25 SW2011 pairs passed. The whole spheres have seven imported edges in each release. The crossed-cylinder exports use exact rational cubic arcs for the short ellipse trims, which reproduce the reference volume within the original 1e-6 mm³ tolerance.

When imported face counts differ, each solid’s `face_types` field counts its unique faces by Open CASCADE surface type. For a unique-edge-count mismatch, each solid's `edge_types` field gives its edge counts by Open CASCADE curve type. The `degenerate` category includes collapsed edges at surface poles. Each count describes the topology after STEP import.

The [2011 through-hole fixture](tests/fixtures/sw2011-through-hole/README.md) exercises an OLE compound part through the same byte API. CI compares its export with both the original 2011 STEP and the 2022 reference for the same controlled geometry.

The verifier converts STEP length units to millimetres before comparison. An inch-encoded reference for the 20 mm cube passes at the same tolerances. A one-inch cube has a side length of 25.4 mm and fails the comparison against that part.

The **Verify geometry** workflow also checks both complete pinned corpora on Ubuntu. Each release job verifies the exact fixture list and summarizes coverage, worst bounding-box, volume and relative surface-area deltas, and exact face, edge and vertex count agreement. Both jobs enable the 0.5% area check and the 0.01% sampled surface-distance check. The run's `paired-step-SW2011` and `paired-step-SW2022` artifacts contain the individual bounds, volume, topology and Boolean difference measurements. Inspect the report for a failed comparison to identify the fixture and its measured deltas.

### SolidWorks 2026 cube resaves

The SW2022 CI job also checks two original 2011 cubes that Kevin Rahhal resaved in SolidWorks 2026. The 10 mm and 20 mm resaves come from the separately pinned CC BY-SA 4.0 corpus revision `16dea40` and the original SolidWorks 2011 STEP references come from revision `2ffa194`. Both native files and their attribution records are read from the external corpus. [Credited 2026 resaves](https://github.com/blussyya/sldprt-research-dump/tree/16dea407193322b88056ffb5b6f3a434a77f311f/test%20files%20new/re-exports) · [Corpus license](https://github.com/blussyya/sldprt-research-dump/blob/16dea407193322b88056ffb5b6f3a434a77f311f/LICENSE) · [Original 2011 references](https://github.com/blussyya/sldprt-research-dump/tree/2ffa1943ee860ac62010624523811fef06c4d0b5/test%20files%20new/SW2011)

Download `sw2026-resave-comparisons` for the two cross-version reports. They use the same geometry, topology, units and sampled surface-distance checks as the paired corpus.

### Cylindrical face boundaries

The default writer follows the seam convention of the controlled SolidWorks STEP exports. Some independent STEP references keep a cylindrical patch as one face when its boundary already consists of two axial lines and two circular arcs. To request that representation, call `exportStep(bytes, { preserveTrimmedCylinders: true })` or pass `--preserve-trimmed-cylinders` before the CLI input. Fully wrapped cylinders still receive seams. Models that require fitted curves, fitted surfaces or tolerant-edge handling use the standard writer.

For compatible two-ring cylindrical and conical faces, pass `--native-periodic-rings` or call `exportStep(bytes, { nativePeriodicRings: true })`. The project reads the ring topology and analytic coefficients from the native partition and exports one periodic face with a shared seam. Other inputs use the standard export path. See the [frozen real-world results](docs/real-world-corpus.md#native-decoding-recoveries) for tested parts, supported layout and dependency attribution.

Use `--native-model` or `exportStep(bytes, { nativeModel: true })` to build a solid model from the project's analytic Parasolid record decoder and apply the same native trim repairs. The strict route reports an error for unsupported schemas, curves, surfaces, or topology. It was verified on 16 published parts saved in SolidWorks 2021–2024, including parts with four and five solids. The Apache-2.0 `blussyya/solidworks-converters` library still supplies stream and configuration selection, record locations, and STEP writing support.

For the NIST FTC-09 plate, the alternate representation matches the nominal solid with 158 faces and 454 edges. Reproduce the comparison from the checkout:

```sh
python scripts/verify_pair.py --allow-reference-wireframe --preserve-trimmed-cylinders \
  tests/native-fixtures/nist-sw2018-ftc09/model.SLDPRT \
  tests/native-fixtures/nist-sw2018-ftc09/nominal.step
```

## Inspect native geometry

Run `node bin/open-sldprt.js --inspect part.SLDPRT` to print the native topology as one JSON document. Use `--inspect -` to read a part from standard input. The JSON fields are identical to those returned by the library.

`inspectPart(partBytes)` accepts the same Buffer or Uint8Array as `exportStep`. It returns counts of native bodies, faces, edges and vertices, plus a count of faces by surface type.

```js
const { inspectPart } = require("./");
const { readFileSync } = require("node:fs");
const part = readFileSync("tests/fixtures/sw2022-sphere/model.SLDPRT");
console.log(inspectPart(part));
// { bodies: 1, faces: 1, edges: 0, vertices: 0, facesBySurface: { sphere: 1 } }
```

These counts describe the decoded native boundary before STEP export. For example, the sphere's single native face becomes two hemispheres in STEP.

The two release jobs also compare native body counts, face counts and surface-type counts against the original SolidWorks build records for every controlled part. The loft's four faces labeled `B-surface/parametric` in each release map to `bspline` in the native reader. [SolidWorks 2011 records](https://github.com/blussyya/sldprt-research-dump/blob/2ffa1943ee860ac62010624523811fef06c4d0b5/test%20files%20new/build_results_2011.json) · [SolidWorks 2022 records](https://github.com/blussyya/sldprt-research-dump/blob/2ffa1943ee860ac62010624523811fef06c4d0b5/test%20files%20new/build_results.json)

### Measure native cylinders

Call `readCylindricalFaces(partBytes)` for one record per native cylindrical face. Each record contains a file-local `faceId`, an `axisPointMm` in model-space millimetres, a dimensionless unit vector `axisDirection`, and a `radiusMm`. A part with no cylindrical faces returns an empty array. The axis point locates the infinite supporting line. The face's trimming curves determine its physical length. A hole wall and a rounded exterior edge can both have cylindrical support.

For the 2022 through-hole fixture, the axis passes through (5, 5, 10) mm, points along negative Z and has radius 2.5 mm.

### Read native vertices

`readVertices(partBytes)` returns an array of `{ vertexId, pointMm }` records. Each point is an XYZ triple in model-space millimetres. IDs belong to the source file. For the translated prism the coordinates span (50, 50, 0) to (60, 60, 10) mm. A full sphere has an empty native vertex list even though STEP export introduces seam vertices. Curved surfaces can extend beyond their vertices, so these points alone cannot determine a general part's bounds.

### Traverse native face boundaries

`readFaceBoundaries(partBytes)` decodes the part once and returns arrays named `bodies`, `vertices`, `edges` and `faces`. Each vertex has the same file-local ID and model-space XYZ in millimetres as `readVertices`. Each edge carries an `edgeId` and either a `vertexIds` pair in start-to-end order or `null` for a closed ring without endpoints.

Each face has a `faceId` and a list of loops. Follow the entries in a loop’s `edgeUses` array in order. For each use, `forward: true` follows the edge's stored direction and `false` reverses it. Use the loop’s `vertexId` to identify an isolated point such as a cone apex. An ordinary edge loop has a null `vertexId`. A whole sphere can have no loops at all. The graph records connectivity, including curved boundaries whose shape cannot be reconstructed from endpoints alone.

### Read planar face equations

`readPlanarFaces(partBytes)` returns one `{ faceId, normal, offsetMm }` per planar face. For any point on the supporting plane, the dot product of the unit normal and the model-space XYZ coordinates in millimetres equals `offsetMm`. The normal follows the decoded face sense. Shells may reverse their use of a face. Coplanar faces retain distinct file-local IDs that can be joined to `readFaceBoundaries`.

For example, the translated prism’s lower X face has normal (−1, 0, 0) and offset −50 mm. Its upper X face has normal (1, 0, 0) and offset 60 mm.

Each boundary graph body has a file-local `bodyId`, a decoded `type` and an array of `regions`. Each region contains its type and its shells. Follow each shell’s `faceUses` to find the corresponding `faceId`. A use with `reversed: true` reverses the face orientation, including the normal returned by `readPlanarFaces`. Shell face uses are a membership list. The ordered boundary walk is stored on the face loops.

A void region can describe the space outside a solid. For example, the native cube’s six faces are shared by its material region and the surrounding void, with opposite orientations. A void region count alone does not tell you how many holes a part contains.

For the known straight-edged prisms, the release jobs also sum signed tetrahedron volumes from the public boundary graph in millimetres. They compare seven SW2011 parts and eight SW2022 parts to the original SolidWorks volume records at 0.000001 mm³. This exercises shell orientation, ordered edge uses, and the positions of vertices on chamfers, recessed walls and split faces.

### A cube resaved across releases

In the controlled corpus, C22 is the 2011 cube, C23 is its 2022 resave and C24 is an independently authored 2022 cube. Across the C22–C23 resave, the reader recovered the same six face IDs with their loops, twelve edge IDs with their endpoints, eight vertex IDs and positions, and oriented shell face uses. The body ID changed from 152 to 166. Each native part matched the other release's STEP solid. C23 also matched the independently authored C24 STEP geometry, although those two native models had different face ID sets. These ID observations apply to this fixture and save operation.
