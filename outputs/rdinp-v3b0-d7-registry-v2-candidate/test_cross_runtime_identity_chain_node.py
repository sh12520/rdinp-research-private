"""Node/Python cross-runtime checks for the isolated D7 identity-chain candidate."""

import base64
import copy
import hashlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from build_candidate_identity_chain_v2 import build_identity_chain
from audit_fault_identity_chain_v2 import audit_chain
from test_audit_schedule_registry_v2 import encode, fixtures


ROOT = Path(__file__).resolve().parent
NODE = shutil.which("node")
SCRIPT = ROOT / "verify_identity_chain_node.js"


@unittest.skipUnless(NODE, "Node.js is not installed")
class CrossRuntimeIdentityChainTests(unittest.TestCase):
    def run_node(self, schedule_raw, registry_raw, plan_raw, evaluation_raw,
                 preregistration_raw=None):
        payload = {
            "scheduleBase64": base64.b64encode(schedule_raw).decode("ascii"),
            "registryBase64": base64.b64encode(registry_raw).decode("ascii"),
            "planBase64": base64.b64encode(plan_raw).decode("ascii"),
            "evaluationBase64": base64.b64encode(evaluation_raw).decode("ascii"),
        }
        if preregistration_raw is not None:
            payload["preregistrationBase64"] = base64.b64encode(
                preregistration_raw).decode("ascii")
        completed = subprocess.run(
            [NODE, str(SCRIPT)], cwd=str(ROOT),
            input=json.dumps(payload, separators=(",", ":")).encode("ascii"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10, check=False)
        try:
            result = json.loads(completed.stdout.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            self.fail("Node checker did not emit JSON: %s; stderr=%r" %
                      (exc, completed.stderr))
        return completed, result

    def test_valid_chain_and_exact_preregistration_pin_match_python(self):
        schedule_raw, registry = fixtures()
        preregistration_raw = b"synthetic preregistration bytes\n"
        registry["sourcePreregistrationSha256"] = hashlib.sha256(
            preregistration_raw).hexdigest()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw,
                                     preregistration_raw=preregistration_raw)
        completed, result = self.run_node(
            schedule_raw, registry_raw, chain["planRaw"], chain["evaluationRaw"],
            preregistration_raw)
        self.assertEqual(0, completed.returncode, result["errors"])
        self.assertTrue(result["identityCompatible"])
        self.assertTrue(result["sourceBytesCompatible"])
        self.assertEqual((1, 1, 1), (result["expectedKeys"], result["plannedKeys"],
                                     result["observedKeys"]))
        self.assertFalse(result["freezeReady"])
        self.assertFalse(result["hostQualified"])

    def test_rehashed_fault_identity_substitution_is_rejected(self):
        schedule_raw, registry = fixtures()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        plan = json.loads(chain["planRaw"])
        evaluation = json.loads(chain["evaluationRaw"])
        plan["keys"][0]["faultStratumId"] = "B0-NO-LOSS"
        plan_raw = encode(plan)
        evaluation["sourcePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
        evaluation_raw = encode(evaluation)

        completed, result = self.run_node(schedule_raw, registry_raw, plan_raw,
                                          evaluation_raw)
        self.assertEqual(1, completed.returncode)
        self.assertFalse(result["identityCompatible"])
        self.assertIn("registry-to-plan full identity multiset mismatch",
                      result["errors"])

    def test_distinct_stratum_alias_is_rejected_by_both_runtimes(self):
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
        registry_raw = encode(registry)
        keys = []
        for claim in registry["claims"]:
            keys.append({field: claim[field] for field in
                         ("claimId", "operationClassId", "runtimeStratumId",
                          "faultStratumId", "claimMetric")})
            keys[-1]["independentBlockId"] = claim["independentBlockIds"][0]
        plan = {"planVersion": "rdinp-v3b0-d7-fault-identity-plan-v2-candidate",
                "planStatus": "CANDIDATE", "approved": False,
                "sourceRegistrySha256": hashlib.sha256(registry_raw).hexdigest(),
                "keys": keys}
        plan_raw = encode(plan)
        evaluation = {
            "evaluationVersion": "rdinp-v3b0-d7-fault-identity-evaluation-v2-candidate",
            "evaluationStatus": "SYNTHETIC_ONLY", "qualified": False,
            "sourcePlanSha256": hashlib.sha256(plan_raw).hexdigest(),
            "entries": [dict(key, result="MISSING_EVIDENCE") for key in keys],
        }
        evaluation_raw = encode(evaluation)
        python_result = audit_chain(schedule_raw, registry_raw, plan_raw, evaluation_raw)
        completed, node_result = self.run_node(schedule_raw, registry_raw, plan_raw,
                                               evaluation_raw)
        self.assertFalse(python_result["identityCompatible"])
        self.assertEqual(1, completed.returncode)
        expected_error = "duplicate runtime/fault stratum identity"
        self.assertIn(expected_error, " ".join(python_result["errors"]))
        self.assertIn(expected_error, " ".join(node_result["errors"]))

    def test_duplicate_keys_in_any_pinned_document_fail_closed(self):
        schedule_raw, registry = fixtures()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)
        duplicate_registry = registry_raw.replace(
            b'"registryVersion":',
            b'"registryVersion":"shadow","registryVersion":', 1)
        completed, result = self.run_node(schedule_raw, duplicate_registry,
                                          chain["planRaw"], chain["evaluationRaw"])
        self.assertEqual(1, completed.returncode)
        self.assertFalse(result["identityCompatible"])
        self.assertTrue(any("duplicate JSON key: registryVersion" in error
                            for error in result["errors"]))

    def test_missing_or_wrong_preregistration_bytes_never_claim_source_verification(self):
        schedule_raw, registry = fixtures()
        preregistration_raw = b"synthetic preregistration bytes\n"
        registry["sourcePreregistrationSha256"] = hashlib.sha256(
            preregistration_raw).hexdigest()
        registry_raw = encode(registry)
        chain = build_identity_chain(schedule_raw, registry_raw)

        missing, missing_result = self.run_node(
            schedule_raw, registry_raw, chain["planRaw"], chain["evaluationRaw"])
        self.assertEqual(0, missing.returncode)
        self.assertTrue(missing_result["identityCompatible"])
        self.assertFalse(missing_result["sourceBytesCompatible"])

        wrong, wrong_result = self.run_node(
            schedule_raw, registry_raw, chain["planRaw"], chain["evaluationRaw"],
            preregistration_raw + b" ")
        self.assertEqual(1, wrong.returncode)
        self.assertTrue(wrong_result["identityCompatible"])
        self.assertFalse(wrong_result["sourceBytesCompatible"])


if __name__ == "__main__":
    unittest.main()
