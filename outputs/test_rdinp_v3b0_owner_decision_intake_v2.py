import copy
import hashlib
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
FORM_PATH = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.json"
SCHEMA_PATH = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.schema.json"


def read_json(path):
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


class OwnerDecisionIntakeV2SchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.form = read_json(FORM_PATH)
        cls.schema = read_json(SCHEMA_PATH)
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def errors(self, instance):
        return list(self.validator.iter_errors(instance))

    def test_blank_form_is_valid_but_explicitly_open_and_unapproved(self):
        self.assertEqual(self.errors(self.form), [])
        self.assertEqual(self.form["recordStatus"], "OPEN_FOR_REVIEW")
        self.assertFalse(self.form["approved"])
        self.assertFalse(self.form["protocolDecisionFrozen"])
        self.assertFalse(self.form["formalHostRunAllowed"])

    def test_v2_captures_d7_recorder_and_utc_timestamp_fields(self):
        d7 = self.form["decisions"]["D7"]
        self.assertIn("recordedBy", d7)
        self.assertIn("recordedAtUtc", d7)
        probe = copy.deepcopy(self.form)
        probe["decisions"]["D7"].pop("recordedBy")
        self.assertTrue(self.errors(probe))

    def test_d11_requires_shared_recorder_timestamp_and_each_axis_evidence(self):
        d11 = self.form["decisions"]["D11"]
        self.assertIn("recordedBy", d11)
        self.assertIn("recordedAtUtc", d11)
        axes = [
            "attemptRetirement", "receiveProcessingAdmission", "terminalLinearization",
            "rtoRetirementEndpoint", "operationDeadlineEndpoint", "rmaxEndpoint",
            "serverStateConsistency", "finishReadLatchRelation",
        ]
        for axis in axes:
            with self.subTest(axis=axis):
                probe = copy.deepcopy(self.form)
                probe["decisions"]["D11"][axis].pop("evidenceRefs")
                self.assertTrue(self.errors(probe))

    def test_d11_receive_reserve_keeps_dedicated_evidence_reference(self):
        probe = copy.deepcopy(self.form)
        del probe["decisions"]["D11"]["receiveProcessingAdmission"]["reserveEvidenceRef"]
        self.assertTrue(self.errors(probe))

    def test_schema_rejects_attempt_to_mark_intake_as_approved(self):
        probe = copy.deepcopy(self.form)
        probe["approved"] = True
        self.assertTrue(self.errors(probe))

    def test_v2_source_register_pin_matches_current_register(self):
        ref = self.form["sourceDecisionRegister"]
        source = REPO_ROOT / ref["path"]
        actual = hashlib.sha256(source.read_bytes()).hexdigest()
        self.assertEqual(actual, ref["sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
