# NIST FTC-11 ring, revision B

The National Institute of Standards and Technology (NIST) distributed these unmodified test files through the MBE PMI Validation and Conformance Testing Project. NIST permits use of the test models without restrictions and requests credit. [NIST test models and usage notice](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0)

| Local file | Archive member | SHA-256 |
| --- | --- | --- |
| model.SLDPRT | NIST-FTC-CTC-PMI-CAD-models/SolidWorks MBD 2018/nist_ftc_11_asme1_rb_sw1802.SLDPRT | 07f8b1f55d6adba7c76901bc1655f2d04e14509ffc2d82426c3ce28af67f7db5 |
| nominal.step | NIST-PMI-STEP-Files/AP203 geometry only/nist_ftc_11_asme1_rb.stp | a5abfea460499dc31bc812aca68917948a117565fea4f5a080e36eb32f39650d |

The native model comes from the SolidWorks MBD 2018 set. The AP203 reference header gives May 27, 2015. Both base names identify revision B. [Native archive](https://www.nist.gov/document/nist-ftc-ctc-pmi-cad-models) · [STEP archive](https://www.nist.gov/document/nist-pmi-step-files)

| Horizontal plane | Native Z (mm) | Export Z (mm) | Nominal Z (mm) | Native minus nominal (mm) |
| --- | ---: | ---: | ---: | ---: |
| Lower | -1.499997 | -1.499997 | -1.500000 | +0.000003 |
| Upper | 0.425003 | 0.425003 | 0.425000 | +0.000003 |

The native positions come from the decoded planar surfaces. The regression imports both STEP files independently with Open CASCADE and measures each plane along the model Z axis. Both source offsets survive the conversion. These offsets exceed the strict paired length tolerance of 0.000001 mm. The comparison also found different topology counts. This fixture checks the two plane positions. Whole-part STEP equivalence remains unverified.
