# SolidWorks 2022 reference cube

The 20 mm cube and its adjacent STEP AP203 export are the author's C01 controlled model. The native file contains one geometry configuration (Config-0, Default). The STEP header identifies SwSTEP 2.0 and SolidWorks 2022. Both files are unmodified from the MIT-licensed revision linked below. The accompanying LICENSE is from that revision. [Source files](https://github.com/blussyya/sldprt-research-dump/tree/2ffa1943ee860ac62010624523811fef06c4d0b5/test%20files%20new/SW2022/C01_cube_20mm)

The expected bounding box is (0, 0, 0) to (20, 20, 20) mm, with 1e-6 mm absolute tolerance per coordinate. The expected volume is 8000 mm³, with 1e-6 mm³ absolute tolerance. Both files describe one solid with exactly six faces and twelve unique edges.

From the repository root, install the verification dependency in a Python 3.12 virtual environment and run the tests.

```sh
python -m pip install cadquery-ocp-novtk==7.9.3.1.1
python -m unittest discover -s tests -v
```

The test measures the reference STEP using Open CASCADE. It also verifies the SHA-256 digest of each fixture. The Open CASCADE dependency is for verification.
