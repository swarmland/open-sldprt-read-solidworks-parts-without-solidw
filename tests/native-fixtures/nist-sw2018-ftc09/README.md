# NIST FTC-09 plate, revision D

The National Institute of Standards and Technology published these models through the MBE PMI Validation and Conformance Testing Project. NIST permits use of the test models without restrictions and requests credit. [NIST test models and usage notice](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0)

| Local file | Archive member | SHA-256 |
| --- | --- | --- |
| model.SLDPRT | NIST-FTC-CTC-PMI-CAD-models/SolidWorks MBD 2018/nist_ftc_09_asme1_rd_sw1802.SLDPRT | 17a4ad8ba0a4ac5955b2b5b8e19e90f89be2547680af738de12821ebe1e21f7a |
| nominal.step | NIST-PMI-STEP-Files/AP203 geometry only/nist_ftc_09_asme1_rd.stp | e29c09bd2d454601ff1a0d77c4c4ffaf2ed78eee71031ce49f7b7bb5a6d1d4e8 |

The SolidWorks MBD 2018 archive and the AP203 file dated May 27, 2015 supply separate representations of revision D. The reference has one solid and three detached wires. [Native archive](https://www.nist.gov/document/nist-ftc-ctc-pmi-cad-models) · [STEP archive](https://www.nist.gov/document/nist-pmi-step-files)

The nominal solid spans −95.25 to +95.25 mm in X, 0 to 3.03784 mm in Y and −139.7 to +139.7 mm in Z. Comparing the native export with that solid measured a signed volume difference of −0.0000006112 mm³ and zero material in either directional Boolean difference. The initial export had 168 faces and 484 edges, versus 158 faces and 454 edges in the reference. The strict topology comparison therefore reported a mismatch. Run the comparison from the checkout with the two filenames above and `scripts/verify_pair.py --allow-reference-wireframe`.

Four countersunk through-holes lie on Y-directed axes at X = ±82.55 mm and Z = ±107.95 mm. Their shanks have a 2.9718 mm radius from Y = 0 to 2.27584 mm. The 45° conical half-angle gives a mouth radius of 3.7338 mm at Y = 3.03784 mm. At a radial offset of 3.1 mm, the regression finds solid material at Y = 0.5 mm and void at Y = 2.9 mm in both the native export and the original nominal solid.
