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
