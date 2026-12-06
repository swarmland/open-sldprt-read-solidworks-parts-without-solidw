# NIST CTC-01, revision D

The National Institute of Standards and Technology (NIST) published this SolidWorks MBD 2018 part through the MBE PMI Validation and Conformance Testing Project. NIST permits use of its test models without restrictions and requests credit. [NIST test models and usage notice](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0)

The native file is an unmodified copy of `NIST-FTC-CTC-PMI-CAD-models/SolidWorks MBD 2018/nist_ctc_01_asme1_rd_sw1802.SLDPRT`. Its SHA-256 is `0557f86aefe6796180416871426dddca83d7ca32bd400770999441aa2705212a`. [Download the NIST native archive](https://www.nist.gov/document/nist-ftc-ctc-pmi-cad-models)

Native inspection finds one body with 139 faces, 370 edges and 230 vertices. Of those faces, 80 are planar, 57 are cylindrical and two are conical.

NIST also publishes `AP203 geometry only/nist_ctc_01_asme1_rd.stp` with SHA-256 `e081d518484d5c708c6729353237f94a7d97da2b74a10d60d4c0d146d67a5855`. Its header dates it to May 27, 2015. It contains both a B-rep and a wireframe representation. The single-solid verifier exits with status 2 because the imported shape contains one solid alongside 78 detached edges and 22 detached vertices. STEP equivalence for this part remains unverified. [Download the NIST STEP archive](https://www.nist.gov/document/nist-pmi-step-files)

The regression for the two blind drilled holes uses the original AP203 bytes in `nominal.step`. It selects the sole solid explicitly for these feature measurements. The detached edges and vertices remain present in the file.

Both holes lie on Y-directed axes at X = ±30 mm and Z = −25 mm. The cylindrical walls have a 10 mm radius from Y = −125 to −80 mm. Each drill tip has a 59° half-angle. The nominal apex lies at Y = −73.991393794 mm and the exported apex lies at Y = −73.991393810 mm. Probes test the cylindrical and conical voids, material beside the conical wall, and material beyond the apex. Linear measurements use a 0.000001 mm tolerance and half-angles use 0.00000001 radians.
