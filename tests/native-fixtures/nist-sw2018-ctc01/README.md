# NIST CTC-01, revision D

The National Institute of Standards and Technology (NIST) published this SolidWorks MBD 2018 part through the MBE PMI Validation and Conformance Testing Project. NIST permits use of its test models without restrictions and requests credit. [NIST test models and usage notice](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0)

The native file is an unmodified copy of `NIST-FTC-CTC-PMI-CAD-models/SolidWorks MBD 2018/nist_ctc_01_asme1_rd_sw1802.SLDPRT`. Its SHA-256 is `0557f86aefe6796180416871426dddca83d7ca32bd400770999441aa2705212a`. [Download the NIST native archive](https://www.nist.gov/document/nist-ftc-ctc-pmi-cad-models)

Native inspection finds one body with 139 faces, 370 edges and 230 vertices. Of those faces, 80 are planar, 57 are cylindrical and two are conical.

NIST also publishes `AP203 geometry only/nist_ctc_01_asme1_rd.stp` with SHA-256 `e081d518484d5c708c6729353237f94a7d97da2b74a10d60d4c0d146d67a5855`. Its header dates it to May 27, 2015. It contains both a B-rep and a wireframe representation. The single-solid verifier exits with status 2 because the imported shape contains one solid alongside 78 detached edges and 22 detached vertices. STEP equivalence for this part remains unverified. [Download the NIST STEP archive](https://www.nist.gov/document/nist-pmi-step-files)
