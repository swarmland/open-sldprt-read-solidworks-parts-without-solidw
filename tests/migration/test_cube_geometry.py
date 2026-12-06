"""Cross-check the resave against its original and an independently built cube."""
import os
from pathlib import Path
import unittest

from scripts.verify_pair import compare


class CubeMigrationTest(unittest.TestCase):
    def test_cross_version_geometry(self):
        root = Path(os.environ["MIGRATION_ROOT"])
        original = root / "SW2011/C22_cube_sw2011_native"
        resaved = root / "SW2022/C23_cube_sw2011_to_2022"
        rebuilt = root / "SW2022/C24_cube_sw2022_native"
        for source, reference in ((original, resaved), (resaved, original), (resaved, rebuilt)):
            with self.subTest(source=source.name, reference=reference.name):
                result = compare(source / "model.SLDPRT", reference / "model.step")
                self.assertTrue(result["passed"], result)
                self.assertEqual(result["export"]["counts"], {"solids": 1, "faces": 6, "edges": 12})
