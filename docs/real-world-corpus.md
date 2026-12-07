# Real-world CAD pilot

The first five candidates admitted to the pilot come from SPROUT, MIT Lincoln Laboratory's vine robot hardware. SPROUT publishes its own SolidWorks design files and corresponding STEP exports under the MIT license. Use the pinned [pilot manifest](../tests/real-world/pilot.json) to fetch the original byte pairs and verify their SHA-256 digests. Keep the source license and copyright notice with any redistributed copies. [Publisher CAD documentation](https://sprout-mitll.github.io/sprout/cad/) · [License at the pinned revision](https://github.com/SPROUT-MITLL/sprout/blob/d9400fdcc08cf8ea81f35502ba69d7c70e9cf2d0/LICENSE)

The two paths for each part have matching design names and were last updated together in the publisher's STEP export commit. The current manifest pins that published geometry via the repository revision and the SHA-256 of each file. The native save streams identify code `17000`, which maps to SolidWorks 2024. The STEP headers identify SolidWorks 2026 as the exporter. These five cases count as one saved-native release. [Paired asset commit](https://github.com/SPROUT-MITLL/sprout/commit/411213421c89c6009417857dafe6c1f749811a48) · [SolidWorks version codes](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IModelDoc2~VersionHistory.html)

| Part | Design features used for admission |
| --- | --- |
| `BearingPlateLarge` | Circular bearing mounting plate with a centre opening and patterned mounting bores |
| `MotorPlateLarge` | Motor mounting plate with a centre opening and several patterns of mounting bores |
| `SpoolBig` | Stepped reel with cylindrical surfaces, conical sections and a rounded transition |
| `SpoolGuideLarge` | Guide plate with an opening and several cylindrical fixing holes |
| `plate_corner_holder` | Interior mounting bracket with planar, cylindrical, conical and curved surfaces |

The local project CLI passed the usual strict bounds, volume, exact entity-count and directed-volume comparisons on the bearing plate, motor plate and spool guide. It produced 60 faces and 134 edges for `SpoolBig`, compared with 59 faces and 129 edges in the reference. `plate_corner_holder` matched the entity counts and differed in volume by about −0.80545 mm³. These are exploratory pilot results. The CI artifact `real-world-pilot` records both the upstream exact exporter and the project CLI on every pilot pair. [Base parts](https://sprout-mitll.github.io/sprout/cad/new-base-cad.html) · [Compute box parts](https://sprout-mitll.github.io/sprout/cad/new-compute-box.html)

Run `python scripts/verify_real_world.py /path/to/pinned-sprout-checkout --output real-world-pilot.json` with the repository's Node and Python verification dependencies installed. The runner checks the source hashes before scoring each part. Both engines independently read the native file and the same Open CASCADE verifier compares their output to the publisher's STEP. The report retains mismatches and processing errors. The separate controlled corpus remains a strict CI gate.

## Frozen evaluation cohort

The [frozen cohort](../tests/real-world/cohort.json) pins the five SPROUT pairs and [seven scientific sheet press pairs](../tests/real-world/sheet-press.json). Woods and colleagues published the press components as matching native and STEP files in Table 2, with GPL 3.0 terms for these CAD assets. Each entry pins the original OSF file version, its download URL and SHA-256. The files remain in their external archives with their own license terms. [Scientific sheet press design files](https://pmc.ncbi.nlm.nih.gov/articles/PMC11647965/#tbl2)

| Saved native release | Included press parts |
| --- | --- |
| SolidWorks 2021 | Sheet mold frame, with four bodies in the native file |
| SolidWorks 2022 | Mounting bracket, upper enclosure, right lower enclosure, lower plate support, upper steel platen and outer framing wall |

The press set spans mounting, an enclosure, a guide support, a mold, a platen and a structural wall. The six-face base plate and the second handed lower enclosure are outside the freeze. The freeze keeps designs chosen for their role and provenance, including parts the current reader fails to reproduce.

The `real-world-cohort` CI artifact records both converters' results for all 12 pairs. Its denominator includes export errors, comparison errors, mismatches and unavailable assets. For the four-body mold frame, the verifier checks every solid in model coordinates with the same geometry tolerances and retains the body matches. The mold frame can pass on both engines and therefore contributes no project-owned decoding recovery. The pass criterion uses the existing bounds, volume, directed material-difference and exact topology-count checks. The milestone requires 10 passes and independent project-owned native decoding that recovers at least two cases where the pinned upstream exporter fails.

To run the cohort, use the pinned SPROUT checkout as the source directory and add `--manifest tests/real-world/cohort.json --fetch-osf` to the pilot command. The runner verifies the two source manifests before use and downloads the versioned OSF assets into the source directory.

## Admission and scoring

Record the source project, redistribution terms, immutable asset version, file hashes, last saved native release, and evidence that the independent STEP came from the same part and revision. Keep each distinct multi-feature part once. Check the redistributable project-authored designs separately from supplier models. Preserve compile, conversion and geometric failures when scoring the frozen cohort.

NIST's manufacturing test cases have clear reuse permission. The 2018 native files and separately published nominal STEP geometry stay outside this manifest until their same-part export provenance is established. SPROUT's `base_bottom_insert_simplified` is a separate multi-solid candidate outside the current single-solid pilot. [NIST model and STEP archive](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0)

## Native decoding recoveries

The frozen run enables `--native-periodic-rings` only on the project CLI. The pinned upstream run calls the dependency's ordinary exporter independently. The project reads supported big-endian Parasolid FACE, LOOP, FIN, EDGE, CIRCLE, CYLINDER and CONE records directly from the inflated partition. It validates two reciprocal closed ring boundaries and uses the saved axes, radii, orientation and incidence to construct one periodic face with a shared STEP seam. If the ring and surface start directions differ, adjoining faces share the resulting ring segments.

The Apache-2.0 [solidworks-converters](https://github.com/blussyya/solidworks-converters) dependency still handles container decoding, configuration selection, record locations, all other records, and STEP serialization. The project inflates the selected native primary frame before reading the ring records. The optional project decoder checks the binary layout for schema `SCH_3301255_33103_13006`. Unsupported layouts and incompatible surrounding geometry use the ordinary export path. The STEP reference is read only by the independent verifier.

The score counts a decoding recovery only when the upstream output fails the original criterion, the project output passes, and the generated STEP header records a positive native decode count. With the independent four-body comparison in place, upstream matches 6/12 and the project matches 10/12. The recovered cases are `Mounting_Bracket`, `Right_Lower_Enclosure`, `Upper_Steel_Platen`, and `Outer_Framing_Wall`. `SpoolBig` and `plate_corner_holder` remain mismatches. CI requires the fixed 10/12 and two-recovery targets and retains the full report.

Run the cohort with `--require-target` to reproduce the CI gate. Each project result includes the decoded face count and each single-solid comparison retains the bounds, topology, volume and directed material differences.

| Recovered pair | Faces decoded from native records | STEP faces | STEP edges |
| --- | ---: | ---: | ---: |
| Mounting_Bracket | 1 | 16 | 42 |
| Right_Lower_Enclosure | 1 | 29 | 66 |
| Upper_Steel_Platen | 24 | 30 | 72 |
| Outer_Framing_Wall | 2 | 30 | 84 |

## Exact topology and sampled distance baseline

The separate `real-world-extended` CI artifact measures exact STEP boundary incidence and sampled symmetric boundary distance on the same twelve published pairs. It records both exporters and retains errors and mismatches. The distance limit is 0.05% of the reference bounding-box diagonal. Both directed distances are measured against exact STEP faces from sampled boundary points. For the mold frame, each matched body uses its own reference bounds, and missing bodies retain their explicit unmatched entries.

Run the cohort with `--check-extended` and a separate output path to reproduce this report. The original milestone continues to run with `--require-target`.

## Primary partition frame

The project-owned primary-frame reader checks the little-endian section length, the 16-byte partition identifier, and the eight zero bytes at the end of the section. Each zlib chunk records its expanded and compressed lengths. The reader checks the input extent, caps inflation at the declared length, and requires the exact reported number of input and output bytes for each chunk. It returns only the primary section and requires the resulting size to agree with the located record spans. The optional decoder uses the ordinary export path for unsupported frames.

## Closed torus–cylinder intersection rings

The optional mode also reads supported closed intersections from the native `SCH_3701250_37102_13006` layout. It verifies the EDGE, INTERSECTION, CYLINDER, TORUS and INTERSECTION_DATA spans. Paired chart samples must describe a single complete winding, agree in model coordinates, and select one inner branch of the analytic intersection. The output fits four bounded spline arcs from that branch and shares them with the two adjacent faces. A bounded cylindrical patch lying clear of the selected seam can retain its original face. All these conditions use the native part's own geometry.

`SpoolBig` then matches the published STEP's 59 faces, 129 edges and 84 vertices and exact directed incidence. Its largest sampled boundary deviation is approximately 0.000697 mm under the 0.081619 mm limit. Directed material differences are both zero. The older absolute-volume comparison still reports a mismatch. Independent integration of the saved revolved cone, torus and cylinder dimensions, less the blind holes, centre drilling, double-D cavity and transverse bore, gives 496012.519703985 mm³. Adaptive STEP integration gives approximately 496012.519704 mm³ for the reconstructed solid and 496012.502823 mm³ for the published peer. The legacy score retains the original absolute-volume criterion.

The extended CI report separately counts exact incidence, closed shells and sampled distance. It enforces those criteria for the repaired reel with `--require-extended-case SpoolBig`.

## Bounded ruled sweep

For a supported native swept face, the optional decoder reads the saved section, poles, rational weights, knot multiplicities and sweep direction. It checks that two native boundary rails reproduce the section at different heights and that both side segments are parallel to the sweep. The STEP export writes the same finite surface as a ruled tensor-product spline, using the two translated sets of control points. Open SLDPRT leaves the writer's computed uncertainty intact.

The recovered `plate_corner_holder` matches the published STEP with 18 faces, 45 edges, 29 vertices and exact geometry-typed incidence. Its two directed material differences are zero and its sampled maximum is approximately 0.00005574 mm against the 0.021678 mm limit. The ordinary absolute-volume test still reports a mismatch. With the same OCCT import precision of 0.00001 mm and adaptive integration applied to both inputs, the volumes are approximately 5762.488946 mm³ for the export and 5762.487747 mm³ for the peer. The remaining difference motivates further work on neighboring spline trims. CI checks the paired surface and curve classes along with the incidence and distance criteria.

## Expanded 24-pair corpus

The [24-pair manifest](../tests/real-world/cohort-24.json) keeps the original twelve rows and adds twelve independently published pairs across the missing saved-native releases and two existing releases. Neither exporter decides admission. The denominator contains five SolidWorks 2020 cases, four 2021 cases, nine 2022 cases, one 2023 case, and five 2024 cases.

- Five English-named Amazing Hand Reforged components cover SolidWorks 2020. The redesign is MIT licensed and credits Pollen Robotics for the original mechanical design under CC BY 4.0. The translated directory repeats these components and contributes no additional rows. [Pinned redesign source and license](https://github.com/MX-LZX/Amazing-Hand-Reforged/tree/6354c5f87da7406669ee004734cb88bf3ae054eb) · [Original mechanical license](https://github.com/pollen-robotics/AmazingHand#readme)
- Michael Liao’s SolidWorks 2023 print-validation design is a single authored native part with five solids. The corresponding five-solid STEP is the neutral export published alongside the design under GPL 3.0. [Pinned robotic arm source](https://github.com/michaelliao/robotic-arm/tree/d6319f920ee8f5be3fa0c125329d30c9a4fd2c7c)
- Six additional multi-feature sheet-press parts use SolidWorks 2021 and 2022. Both formats come from the authors' Table 2 under GPL 3.0. The six pairs pin the archive versions and hashes for their original publication. [Scientific sheet press design files](https://pmc.ncbi.nlm.nih.gov/articles/PMC11647965/#tbl2)

The `real-world-24-baseline` artifact reports every case and its independent exporter outcomes. The expanded gate requires every one of the 24 published pairs to pass exact topology, closed shell and the 0.05% sampled distance limit. Any missing or failing case fails the gate while the artifact retains all measured results. Run the extended command with `--manifest tests/real-world/cohort-24.json --fetch-public --require-extended-target 24`. All source CAD assets retain their original licenses in their external archives.

### Bounded 2023 cylinder and torus patches

The optional decoder handles opposing bounded analytic patches in the SolidWorks 2023 native layout. Raw shell body pointers distinguish faces whose display IDs repeat across different solids. The decoder verifies the cylinder and torus frames, the opposing trim arcs and their oriented chart bounds. It retains the bounded negative-radial side as one face while the other analytic patches use the normal splitter.

The resulting print-validation model matches across all five published solids. The affected body now matches 38 faces, 92 edges and 56 vertices. Its independently measured volume and both directed material differences satisfy the original strict tolerances. The 24-pair baseline enforces this geometry recovery as well as the repaired SPROUT cases.

### Shared periodic supports and reversed rings

Two native faces can use the same analytic support record. The decoder accepts the second face only when both face records refer to the same support and the native forward and backward support links form a reciprocal pair. It verifies signed circle traversal before inserting the shared STEP seam. Reversed rings keep their decreasing parameter ranges when partitioned at the seam.

The published `Electrical_Enclosure_Support_Leg` now retains all six decoded boundary faces and matches 24 faces, 70 edges and 48 vertices. Both directional material differences and the legacy volume difference are zero in the local verification. CI requires its exact topology and sampled distance alongside the other repaired cases.

### Bounded analytic trim charts from SolidWorks 2020

The optional SolidWorks 2020 path reads the native directed face loop, analytic support axes and edge intervals. It retains a bounded face when its directed trims have exactly two interior crossings of the negative ray, avoid the positive-ray cut, and enclose the intended chart region. Circle-plane crossings use the analytic roots. A fitted trim can rule out a crossing only when its support hull, padded by the recorded fit error, lies on one side of the cut. Torus patches also need a single axial half.

The published Finger link matches 116 faces, 298 edges and 186 vertices. Fingertip matches 58 faces, 152 edges and 94 vertices. Both meet exact geometry-typed incidence, closed shell and both sampled distance criteria, with zero directed Boolean differences. Their absolute-volume differences remain in the baseline report.

The optional SolidWorks 2020 route also decodes the Rotary joint's two native swept sections. The same rail and axial checks apply to this layout. The ruled supports are prepared before validating the bounded analytic trim charts elsewhere in the part. This recovers exact geometry types and incidence at 65 faces, 163 edges and 108 vertices. The maximum sampled distance is approximately 0.000738297 mm against 0.012661457 mm, with zero directed material differences. The separate absolute-volume result remains visible.

### Spherical triangles whose poles meet a trim

A saved spherical chart can put a pole at an otherwise regular trim vertex. The decoder reads the native sphere and its three directed, minor great-circle trims. It selects the transverse chart axis only when the loop describes the bounded material-side triangle and each candidate pole is outside that triangle. This rotates the sphere's STEP parameter frame while preserving its center, radius and the stored trimming curves.

The published Actuation arm recovers two such trims. Its STEP matches 105 faces, 253 edges and 148 vertices, exact geometry-typed incidence, a closed shell and both material differences at zero. Its largest sampled deviation is approximately 0.000508 mm against the 0.030187 mm limit. The original absolute-volume discrepancy remains in the report.

## Supplemental SolidWorks 2017 production parts

The [OpenAMRobot manifest](../tests/real-world/openamrobot-2017.json) selects the four smallest native files among the 16 same-stem native/STEP pairs in the pinned production directory. The native save histories report code `10000` for SolidWorks 2017, and the paired AP203 headers identify SwSTEP 2.0 and SolidWorks 2017. All eight files share their latest source commit. The publisher applies CERN-OHL-P-2.0 to its original CAD. The verifier downloads the original assets from the pinned revision and checks both SHA-256 hashes for every pair. [Production CAD](https://github.com/openAMRobot/openamr-platform-hw/tree/54ebd606e50236dd448776f159b2a7448c95406f/mechanical/cad/production_files) · [Pairing commit](https://github.com/openAMRobot/openamr-platform-hw/commit/4b9cfc86711b8daac160087d610530d2842de551) · [CAD licensing](https://github.com/openAMRobot/openamr-platform-hw/blob/54ebd606e50236dd448776f159b2a7448c95406f/LICENSING.md)

CI publishes `openamrobot-2017` with the project and upstream measurements for all four rows. The adapter and cover match the legacy and extended checks. The camera upper body has two extra faces and six extra edges with a volume difference below the legacy tolerance. The drive shaft has three extra faces and six extra edges and exceeds the legacy volume tolerance. These comparisons are supplemental to the frozen cohort.

```sh
python scripts/verify_real_world.py ./openamrobot-2017-assets \
  --manifest tests/real-world/openamrobot-2017.json --fetch-public --check-extended \
  --output openamrobot-2017.json
```
