import copy
import hashlib
import json
import unittest
from pathlib import Path

from audit_schedule_registry_v2 import audit_bytes


ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "registered-claim-registry-v2-candidate.schema.json"


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def fixtures():
    schedule = {
        "recordVersion": "rdinp-v3b0-statistical-claim-schedule-v1",
        "strata": [{"stratumId": "S1", "runtimeStratumId": "WINDOWS-LINUX",
                    "faultStratumId": "B2-REQUEST-RESPONSE"}],
        "claims": [{"claimId": "C1", "operationClassId": "probe",
                    "stratumId": "S1", "metric": "JOINT_D_RMAX"}],
    }
    schedule_raw = encode(schedule)
    claim = {
        "claimId": "C1", "operationClassId": "probe",
        "runtimeStratumId": "WINDOWS-LINUX", "faultStratumId": "B2-REQUEST-RESPONSE",
        "claimMetric": "JOINT_D_AND_RMAX", "initiator": "CLIENT",
        "rtoNs": "80000000", "maxRetryDispatchLagNs": "100000",
        "maxSuccessfulResponseLatencyNs": "70000000", "strictA9MarginNs": "9200000",
        "minimumRetryTransitions": 8,
        "allowedTerminalSemantics": ["RESPONSE_ACCEPTED"],
        "independentBlockIds": ["BLOCK-1"],
    }
    registry = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "registryVersion": "rdinp-v3b0-registered-claim-registry-v2-candidate",
        "registryStatus": "CANDIDATE", "protocolVersion": "v3b0q-qualification-v3",
        "sourcePreregistrationSha256": "0" * 64,
        "sourceD7ScheduleSha256": hashlib.sha256(schedule_raw).hexdigest(),
        "claims": [claim], "approved": False, "formalHostRunAllowed": False,
    }
    return schedule_raw, registry


class D7RegistryCandidateTests(unittest.TestCase):
    def test_exact_stratum_and_metric_mapping(self):
        schedule_raw, registry = fixtures()
        result = audit_bytes(schedule_raw, encode(registry))
        self.assertTrue(result["structurallyCompatible"])
        self.assertFalse(result["freezeReady"])
        self.assertFalse(result["hostQualified"])

    def test_fault_stratum_substitution_fails(self):
        schedule_raw, registry = fixtures()
        registry["claims"][0]["faultStratumId"] = "B0-NO-LOSS"
        self.assertIn("claim C1 faultStratumId mismatch",
                      audit_bytes(schedule_raw, encode(registry))["errors"])

    def test_every_schedule_registry_identity_projection_is_fail_closed(self):
        mutations = {
            "claimId": ("C2", "schedule and registry claimId multisets differ"),
            "operationClassId": ("candidate_received", "claim C1 operationClassId mismatch"),
            "runtimeStratumId": ("WINDOWS-LINUX-ALT", "claim C1 runtimeStratumId mismatch"),
            "faultStratumId": ("B0-NO-LOSS", "claim C1 faultStratumId mismatch"),
            "claimMetric": ("RETRY_DISPATCH_LAG", "claim C1 claimMetric mismatch"),
        }
        schedule_raw, registry = fixtures()
        for field, (replacement, expected_error) in mutations.items():
            with self.subTest(field=field):
                changed = copy.deepcopy(registry)
                changed["claims"][0][field] = replacement
                result = audit_bytes(schedule_raw, encode(changed))
                self.assertFalse(result["structurallyCompatible"])
                self.assertIn(expected_error, result["errors"])

    def test_schedule_byte_change_breaks_source_pin(self):
        schedule_raw, registry = fixtures()
        altered = schedule_raw + b" "
        self.assertIn("registry sourceD7ScheduleSha256 does not bind exact schedule bytes",
                      audit_bytes(altered, encode(registry))["errors"])

    def test_registry_cannot_claim_approval(self):
        schedule_raw, registry = fixtures()
        registry["approved"] = True
        self.assertFalse(audit_bytes(schedule_raw, encode(registry))["structurallyCompatible"])

    def test_duplicate_claim_id_is_not_hidden_by_set(self):
        schedule_raw, registry = fixtures()
        registry["claims"].append(copy.deepcopy(registry["claims"][0]))
        self.assertIn("duplicate registry claimId: C1",
                      audit_bytes(schedule_raw, encode(registry))["errors"])

    def test_distinct_source_stratum_ids_cannot_alias_one_runtime_fault_pair(self):
        schedule_raw, registry = fixtures()
        schedule = json.loads(schedule_raw)
        second_stratum = copy.deepcopy(schedule["strata"][0])
        second_stratum["stratumId"] = "S2"
        schedule["strata"].append(second_stratum)
        second_claim = copy.deepcopy(schedule["claims"][0])
        second_claim["claimId"] = "C2"
        second_claim["stratumId"] = "S2"
        schedule["claims"].append(second_claim)
        second_registry_claim = copy.deepcopy(registry["claims"][0])
        second_registry_claim["claimId"] = "C2"
        registry["claims"].append(second_registry_claim)
        schedule_raw = encode(schedule)
        registry["sourceD7ScheduleSha256"] = hashlib.sha256(schedule_raw).hexdigest()
        result = audit_bytes(schedule_raw, encode(registry))
        self.assertFalse(result["structurallyCompatible"])
        self.assertIn("duplicate runtime/fault stratum identity: WINDOWS-LINUX/B2-REQUEST-RESPONSE",
                      result["errors"])

    def test_current_open_schedule_is_not_compatible(self):
        schedule = ROOT.parent / "rdinp-v3b0-statistical-claim-schedule-v1-20260924.json"
        schedule_raw = schedule.read_bytes()
        _, registry = fixtures()
        registry["sourceD7ScheduleSha256"] = hashlib.sha256(schedule_raw).hexdigest()
        self.assertFalse(audit_bytes(schedule_raw, encode(registry))["structurallyCompatible"])

    def test_draft_2020_12_schema_positive_and_negative(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)
        _, registry = fixtures()
        self.assertEqual([], list(validator.iter_errors(registry)))
        for mutation in (lambda r: r["claims"][0].pop("faultStratumId"),
                         lambda r: r["claims"][0].update({"extra": True}),
                         lambda r: r.update({"registryStatus": "FROZEN"}),
                         lambda r: r.update({"approved": True})):
            altered = copy.deepcopy(registry)
            mutation(altered)
            self.assertTrue(list(validator.iter_errors(altered)))


if __name__ == "__main__":
    unittest.main()
