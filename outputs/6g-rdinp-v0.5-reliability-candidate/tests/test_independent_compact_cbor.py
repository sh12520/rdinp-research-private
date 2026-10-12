"""Independent Python decode of Node-encoded compact COSE-bearing messages."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from jcs_integer_profile import canonicalize
from negotiation_message import VALIDATOR, audit_complete_transcript_bytes, audit_pair_bytes
from security.compact_cbor_reader import FIELDS, decode_compact
from security.verify_cose_es256 import decode_strict, verify_es256_cose
from security.verify_jws_es256 import stable_digest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(shutil.which("node") is None, "Node.js unavailable")
class IndependentCompactBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        environment = dict(os.environ, RDINP_FIXTURE_FORMAT="COSE")
        output = subprocess.check_output(
            ["node", str(ROOT / "security" / "emit_signed_fixture.js")],
            cwd=str(ROOT), env=environment, timeout=15)
        cls.fixture = json.loads(output)
        cls.plan_raw = base64.b64decode(cls.fixture["planRawB64"])

    def test_all_node_compact_messages_decode_to_exact_signed_logical_objects(self):
        self.assertEqual("COSE-SIGN1-DETACHED", self.fixture["format"])
        self.assertEqual(tuple(self.fixture["compactFieldNames"]), FIELDS)
        for run, terminal in (("committed", "RESOURCE_COMMITTED"),
                              ("rejected", "RESOURCE_REJECTED")):
            pairs = []
            for entry in self.fixture[run]:
                request_raw = base64.b64decode(entry["requestB64"])
                response_raw = base64.b64decode(entry["responseB64"])
                request_wire = base64.b64decode(entry["requestCompactB64"])
                response_wire = base64.b64decode(entry["responseCompactB64"])
                request = decode_compact(request_wire)
                response = decode_compact(response_wire)
                self.assertEqual(request, json.loads(request_raw))
                self.assertEqual(response, json.loads(response_raw))
                self.assertFalse(list(VALIDATOR.iter_errors(request)))
                self.assertFalse(list(VALIDATOR.iter_errors(response)))
                self.assertTrue(verify_es256_cose(request, self.fixture["publicKeySpkiPem"],
                                                   "ephemeral-test-es256"))
                self.assertTrue(verify_es256_cose(response, self.fixture["publicKeySpkiPem"],
                                                   "ephemeral-test-es256"))
                self.assertEqual(hashlib.sha256(canonicalize(request)).hexdigest(),
                                 response["requestPayloadSha256"])
                self.assertNotEqual(hashlib.sha256(request_wire).hexdigest(),
                                    response["requestPayloadSha256"])
                pairs.append((canonicalize(request), canonicalize(response)))
            audited = audit_complete_transcript_bytes(self.plan_raw, pairs)
            self.assertTrue(audited["valid"], audited["errors"])
            self.assertEqual(terminal, audited["terminal"])
            self.assertFalse(audited["signatureVerified"])

    def test_truncation_and_trailing_bytes_are_rejected(self):
        wire = base64.b64decode(self.fixture["committed"][0]["requestCompactB64"])
        for altered in (wire[:-1], wire + b"\x00"):
            with self.subTest(length=len(altered)):
                with self.assertRaises(ValueError):
                    decode_compact(altered)

    def test_non_application_boolean_round_trips_across_node_and_python(self):
        # The source signature is intentionally stale after the body change:
        # this test isolates transport reversibility and never claims authentication.
        response = json.loads(base64.b64decode(self.fixture["committed"][2]["responseB64"]))
        previous = response["body"]
        response["body"] = {"status": "COMMIT_NOT_APPLIED", "reason": "RESERVATION_EXPIRED",
            "reservationId": previous["reservationId"],
            "resourceEpoch": previous["acceptedResourceEpoch"],
            "fencingToken": previous["fencingToken"],
            "decisionDigest": previous["decisionDigest"],
            "commitApplied": False, "receiptDigest": "0" * 64}
        response["body"]["receiptDigest"] = stable_digest(response)
        self.assertFalse(list(VALIDATOR.iter_errors(response)))
        script = ("const c=require(process.argv[1]);"
                  "const m=JSON.parse(Buffer.from(process.argv[2],'base64').toString('utf8'));"
                  "process.stdout.write(c.encodeCompact(m).toString('base64'));")
        encoded = base64.b64encode(json.dumps(response).encode("utf-8")).decode("ascii")
        wire = base64.b64decode(subprocess.check_output(
            ["node", "-e", script, str(ROOT / "security" / "compact_cbor_binding.js"), encoded],
            timeout=10))
        self.assertEqual(response, decode_compact(wire))
        self.assertFalse(verify_es256_cose(response, self.fixture["publicKeySpkiPem"],
                                           "ephemeral-test-es256"))

    def test_signed_non_application_pair_survives_independent_compact_decode(self):
        entry = self.fixture["expired"]
        request = decode_compact(base64.b64decode(entry["requestCompactB64"]))
        response = decode_compact(base64.b64decode(entry["responseCompactB64"]))
        self.assertFalse(list(VALIDATOR.iter_errors(response)))
        self.assertEqual("COMMIT_NOT_APPLIED", response["body"]["status"])
        self.assertTrue(verify_es256_cose(request, self.fixture["publicKeySpkiPem"],
                                          "ephemeral-test-es256"))
        self.assertTrue(verify_es256_cose(response, self.fixture["publicKeySpkiPem"],
                                          "ephemeral-test-es256"))
        pair = audit_pair_bytes(self.plan_raw, canonicalize(request), canonicalize(response))
        self.assertTrue(pair["valid"], pair["errors"])
        self.assertFalse(pair["fullProtocolQualified"])

    def test_independent_cose_verifier_rejects_wrong_key_nonce_scope_and_payload(self):
        wire = base64.b64decode(self.fixture["committed"][0]["responseCompactB64"])
        original = decode_compact(wire)
        wrong_key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
        self.assertFalse(verify_es256_cose(original, wrong_key, "ephemeral-test-es256"))
        self.assertFalse(verify_es256_cose(original, self.fixture["publicKeySpkiPem"], "wrong-kid"))
        tampered = dict(original)
        tampered["responseToAttempt"] = 2
        self.assertFalse(verify_es256_cose(tampered, self.fixture["publicKeySpkiPem"],
                                            "ephemeral-test-es256"))
        tampered = dict(original, signature=dict(original["signature"], nonce="wrong-nonce"))
        self.assertFalse(verify_es256_cose(tampered, self.fixture["publicKeySpkiPem"],
                                            "ephemeral-test-es256"))
        tampered = dict(original, signature=dict(original["signature"], scope="wrong-scope"))
        self.assertFalse(verify_es256_cose(tampered, self.fixture["publicKeySpkiPem"],
                                            "ephemeral-test-es256"))

    def test_cose_decoder_rejects_nonminimal_integer_and_unsorted_map(self):
        for raw in (b"\x18\x01", b"\xa2\x01\x01\x00\x00", b"\x9f\xff"):
            with self.subTest(raw=raw.hex()):
                with self.assertRaises(ValueError):
                    decode_strict(raw)


if __name__ == "__main__":
    unittest.main()
