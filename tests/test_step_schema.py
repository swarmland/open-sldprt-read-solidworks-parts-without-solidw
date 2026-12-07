import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.step_schema import AP214_SCHEMA, validate_export_envelope, validate_export_model
from scripts.verify_pair import compare, read_step_model


ROOT = Path(__file__).resolve().parents[1]
CUBE = ROOT / "tests/fixtures/sw2022-cube/model.SLDPRT"
REFERENCE = CUBE.with_suffix(".step")


class StepSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = subprocess.check_output(["node", ROOT / "bin/open-sldprt.js", CUBE], text=True)

    def check_export(self, source):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "export.step"
            file.write_text(source)
            validate_export_envelope(file)
            return validate_export_model(read_step_model(file))

    def test_generated_ap214_and_archived_ap203_keep_separate_roles(self):
        normal = compare(CUBE, REFERENCE)
        checked = compare(CUBE, REFERENCE, check_export_schema=True)
        self.assertTrue(checked["passed"])
        evidence = checked.pop("export_schema")
        self.assertEqual(evidence["schema"], AP214_SCHEMA)
        self.assertEqual(evidence["implementation_level"], "2;1")
        self.assertGreater(evidence["entities_checked"], 0)
        self.assertEqual(evidence["warning_count"], 0)
        self.assertEqual(checked, normal)

    def test_model_failures_reject_bad_entity_structure(self):
        valid_vector = "VECTOR('',#2,1.)"
        self.assertIn(valid_vector, self.source)
        for replacement in ("VECTOR('',#999999,1.)", "VECTOR('',#1,1.)", "VECTOR('',#2)"):
            with self.subTest(vector=replacement):
                with self.assertRaisesRegex(ValueError, "Generated STEP model check failed"):
                    self.check_export(self.source.replace(valid_vector, replacement, 1))

    def test_out_of_scope_levels_and_header_types_are_rejected(self):
        schema = f"FILE_SCHEMA(('{AP214_SCHEMA}'));"
        self.assertIn(schema, self.source)
        for replacement in ("", schema + "\n" + schema, "FILE_SCHEMA(('UNSUPPORTED'));"):
            with self.subTest(replacement=replacement):
                with self.assertRaisesRegex(ValueError, "FILE_SCHEMA"):
                    self.check_export(self.source.replace(schema, replacement, 1))
        with self.assertRaisesRegex(ValueError, "implementation level"):
            self.check_export(self.source.replace("'2;1'", "'99'", 1))

    def test_unreferenced_undefined_entity_is_rejected(self):
        extended = self.source.replace("ENDSEC;\nEND-ISO", "#999999=UNKNOWN_ENTITY('x');\nENDSEC;\nEND-ISO")
        self.assertNotEqual(extended, self.source)
        with self.assertRaisesRegex(ValueError, "undefined entity type UNKNOWN_ENTITY"):
            self.check_export(extended)

    def test_requires_the_part21_envelope_around_the_payload(self):
        for altered in ("NOT_A_STEP_FILE;\n" + self.source,
                        self.source + "NOT_A_STEP_FILE;\n",
                        self.source + "NOT_A_STEP_FILE;\nEND-ISO-10303-21;\n",
                        self.source.rstrip() + " NOT_A_STEP_FILE;\nEND-ISO-10303-21;\n",
                        self.source.rstrip()[:-len("END-ISO-10303-21;")] + "end-iso-10303-21;\nEND-ISO-10303-21;\n",
                        self.source.replace("END-ISO-10303-21;", "")):
            with self.subTest(altered=altered[-45:]):
                with self.assertRaisesRegex(ValueError, "END-ISO-10303-21"):
                    self.check_export(altered)
        self.assertEqual(self.check_export("\n" + self.source + "\n ")["schema"], AP214_SCHEMA)

    def test_validation_failure_prevents_shape_transfer(self):
        with patch("scripts.verify_pair.validate_export_model", side_effect=ValueError("schema check failed")):
            with patch("scripts.verify_pair.transfer_step_root") as transfer:
                with self.assertRaisesRegex(ValueError, "schema check failed"):
                    compare(CUBE, REFERENCE, check_export_schema=True)
                transfer.assert_not_called()
