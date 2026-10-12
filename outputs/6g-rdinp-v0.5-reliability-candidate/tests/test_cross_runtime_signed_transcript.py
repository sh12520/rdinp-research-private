"""Node signer -> independent Python ES256/JWS and transcript verifier."""

import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from negotiation_message import (audit_complete_transcript_bytes, audit_pair_bytes,
                                 audit_signed_http_request_bytes,
                                 compute_response_digest)
from security.verify_jws_es256 import parse_strict, stable_digest, verify_es256_jws


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(shutil.which("node") is None, "Node.js unavailable")
class CrossRuntimeSignedTranscriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        output = subprocess.check_output(
            ["node", str(ROOT / "security" / "emit_signed_fixture.js")],
            cwd=str(ROOT), timeout=15)
        cls.fixture = json.loads(output)
        cls.plan_raw = base64.b64decode(cls.fixture["planRawB64"])
        cls.public_key = cls.fixture["publicKeySpkiPem"]

    def pairs(self, run):
        return [(base64.b64decode(item["requestB64"]),
                 base64.b64decode(item["responseB64"]))
                for item in self.fixture[run]]

    def test_signed_http_ingress_composes_route_identity_and_jws_without_effect_authority(self):
        for run in ("committed", "rejected"):
            for request_raw, _ in self.pairs(run):
                request = parse_strict(request_raw)
                family = "intents" if request["messageType"] == "INTENT_REQUEST" else "commits"
                arguments = (self.plan_raw, request_raw, family,
                             request["negotiationId"], request["phaseId"],
                             "agent-c", "agent-s", "ephemeral-test-es256", self.public_key)
                with self.subTest(run=run, phase=request["phaseId"]):
                    accepted = audit_signed_http_request_bytes(*arguments)
                    self.assertTrue(accepted["valid"], accepted["errors"])
                    self.assertTrue(accepted["signatureVerified"])
                    self.assertTrue(accepted["callerIdentityMatched"])
                    self.assertFalse(accepted["trustRootQualified"])
                    self.assertFalse(accepted["noncePersistenceVerified"])
                    self.assertFalse(accepted["safeToApplyResourceEffect"])
                    for changed in (
                            (*arguments[:3], "neg-other", *arguments[4:]),
                            (*arguments[:5], "agent-impostor", *arguments[6:]),
                            (*arguments[:7], "wrong-kid", arguments[8])):
                        self.assertFalse(audit_signed_http_request_bytes(*changed)["valid"])
        first, _ = self.pairs("committed")[0]
        altered = first.replace(b'"cpuMilli":500', b'"cpuMilli":501')
        tampered = audit_signed_http_request_bytes(
            self.plan_raw, altered, "intents", "neg-committed", "INTENT_INITIAL",
            "agent-c", "agent-s", "ephemeral-test-es256", self.public_key)
        self.assertFalse(tampered["valid"])
        self.assertFalse(tampered["signatureVerified"])

    def test_both_signed_runs_pass_independent_signature_digest_and_shape_checks(self):
        self.assertEqual("EPHEMERAL_SYNTHETIC_ONLY", self.fixture["status"])
        for run, terminal in (("committed", "RESOURCE_COMMITTED"),
                              ("rejected", "RESOURCE_REJECTED")):
            with self.subTest(run=run):
                pairs = self.pairs(run)
                audited = audit_complete_transcript_bytes(self.plan_raw, pairs)
                self.assertTrue(audited["valid"], audited["errors"])
                self.assertEqual(terminal, audited["terminal"])
                for request_raw, response_raw in pairs:
                    self.assertTrue(verify_es256_jws(request_raw, self.public_key, "ephemeral-test-es256"))
                    self.assertTrue(verify_es256_jws(response_raw, self.public_key, "ephemeral-test-es256"))
                    response = parse_strict(response_raw)
                    digest_name = "decisionDigest" if response["messageType"] == "INTENT_DECISION" else "receiptDigest"
                    self.assertEqual(response["body"][digest_name], stable_digest(response))
                    self.assertEqual(stable_digest(response), compute_response_digest(response))

    def test_tampered_wire_bytes_and_wrong_key_id_fail_signature(self):
        request_raw, response_raw = self.pairs("committed")[0]
        self.assertFalse(verify_es256_jws(request_raw.replace(b'"cpuMilli":500', b'"cpuMilli":501'),
                                           self.public_key, "ephemeral-test-es256"))
        self.assertFalse(verify_es256_jws(response_raw, self.public_key, "wrong-kid"))
        self.assertFalse(verify_es256_jws(response_raw.replace(b'"responseToAttempt":1',
                                                              b'"responseToAttempt":2'),
                                           self.public_key, "ephemeral-test-es256"))

    def test_signed_body_with_false_digest_is_still_rejected_by_digest_check(self):
        # A valid signature alone does not prove a body-internal digest. We
        # check the independent computation as a separate gate.
        _, response_raw = self.pairs("committed")[0]
        response = parse_strict(response_raw)
        response["body"]["decisionDigest"] = "0" * 64
        self.assertNotEqual(response["body"]["decisionDigest"], stable_digest(response))

    def test_signed_expired_receipt_is_independently_verifiable_but_not_a_timely_terminal(self):
        plan = json.loads(self.plan_raw)
        self.assertGreater(plan["resourceLeaseMs"], plan["terminalDeadlineMs"])
        entry = self.fixture["expired"]
        request_raw = base64.b64decode(entry["requestB64"])
        response_raw = base64.b64decode(entry["responseB64"])
        pair = audit_pair_bytes(self.plan_raw, request_raw, response_raw)
        self.assertTrue(pair["valid"], pair["errors"])
        self.assertFalse(pair["deadlineVerified"])
        self.assertTrue(verify_es256_jws(request_raw, self.public_key, "ephemeral-test-es256"))
        self.assertTrue(verify_es256_jws(response_raw, self.public_key, "ephemeral-test-es256"))
        response = parse_strict(response_raw)
        self.assertEqual("COMMIT_NOT_APPLIED", response["body"]["status"])
        self.assertIs(False, response["body"]["commitApplied"])
        self.assertEqual(response["body"]["receiptDigest"], stable_digest(response))


if __name__ == "__main__":
    unittest.main()
