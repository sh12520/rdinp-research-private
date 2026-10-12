"""Node memory-only signer -> Python all-wire crypto and full archive replay."""

import base64
import copy
import datetime
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import local_evidence_bundle_v1 as archive
import signed_local_evidence_bundle_v1 as signed_audit
from jcs_integer_profile import canonicalize
from resource_ledger import ResourceLedger
from tests import test_local_evidence_bundle_node_v2 as node_resources
from tests.test_negotiation_message_pair import PLAN_RAW
from tests.test_negotiation_message_transcript import transcript
from tests.test_negotiation_terminal_trace import load_trace

NODE = shutil.which("node")
FORMATS = ("JWS-COMPACT-DETACHED", "COSE-SIGN1-DETACHED")


@unittest.skipUnless(NODE, "Node unavailable; no cross-runtime signed result")
class SignedLocalEvidenceBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-signed-unit-")
        self.addCleanup(self.temp.cleanup)
        self.signers = {}
        self.ledgers = []

    def signer(self, format):
        if format not in self.signers:
            process = subprocess.Popen([NODE, str(archive.ROOT / "tests" / "ephemeral_message_signer_v1.js"), format],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=archive.ROOT)
            bindings = json.loads(process.stdout.readline())
            self.signers[format] = process, canonicalize(bindings)

            def cleanup():
                process.stdin.close()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                process.stdout.close()
                process.stderr.close()
            self.addCleanup(cleanup)
        return self.signers[format]

    def sign(self, message, format, nonce=None):
        process, _ = self.signer(format)
        item = copy.deepcopy(message)
        envelope = item.pop("signature", {})
        nonce = nonce or envelope.get("nonce", "unit-nonce")
        process.stdin.write(json.dumps({"message": item, "nonce": nonce}, ensure_ascii=True).encode() + b"\n")
        process.stdin.flush()
        return base64.b64decode(json.loads(process.stdout.readline())["wireB64"])

    def build(self, format, reject=False, dropped=False, extra_response=False, unicode=False):
        _, bindings_raw = self.signer(format)
        ledger = ResourceLedger(Path(self.temp.name) / (str(len(self.ledgers)) + ".sqlite"),
            100 if reject else 1000, 100 if reject else 2000,
            "a" * 64, PLAN_RAW, "agent-s", clock=lambda: 1000000000,
            wall_clock=lambda: datetime.datetime(2026, 9, 24), boot_id="synthetic-signed-boot")
        self.ledgers.append(ledger)
        self.addCleanup(ledger.close)
        pairs = []
        offer = None
        for request_raw, response_raw in transcript(reject):
            request, response = json.loads(request_raw), json.loads(response_raw)
            if unicode:
                request["intentId"] = response["intentId"] = "意图-😀"
            if request["messageType"] == "COMMIT_REQUEST":
                request["body"] = {field: offer[field] for field in (
                    "reservationId", "resourceEpoch", "fencingToken", "decisionDigest")}
            request_raw = self.sign(request, format)
            request = json.loads(request_raw)
            handler = ledger.handle_intent if request["messageType"] == "INTENT_REQUEST" else ledger.handle_commit
            response["body"] = handler(request, "agent-c")
            if request["messageType"] == "INTENT_REQUEST":
                offer = response["body"]
            response["requestPayloadSha256"] = hashlib.sha256(request_raw).hexdigest()
            pairs.append((request_raw, self.sign(response, format)))
        trace = load_trace("rejected-synthetic-trace.json" if reject else "committed-synthetic-trace.json")
        for phase, (request_raw, response_raw) in zip(trace["phases"], pairs):
            request = json.loads(request_raw)
            response = json.loads(response_raw)
            phase["requestAttemptsSent"] = request["messageAttempt"]
            phase["responseToAttempt"] = request["messageAttempt"]
            phase["responseDigest"] = response["body"]["decisionDigest" if response["messageType"] == "INTENT_DECISION" else "receiptDigest"]
            if response["messageType"] == "COMMIT_RECEIPT":
                phase["boundDecisionDigest"] = response["body"]["decisionDigest"]
        histories = [[request] for request, _ in pairs]
        drops = [[False] for _ in pairs]
        arrivals = [[(request, [response])] for request, response in pairs]
        response_drops = [[False] for _ in pairs]
        if dropped or extra_response:
            request = json.loads(pairs[0][0])
            request.update(messageAttempt=2, messageId="00000000-0000-4000-8000-000000000097")
            extra = self.sign(request, format, "unit-extra-request")
            histories[0].append(extra)
            drops[0].append(dropped)
            trace["phases"][0]["requestAttemptsSent"] = 2
            if extra_response:
                response = json.loads(pairs[0][1])
                response.update(responseToAttempt=2, messageId="00000000-0000-4000-8000-000000000099",
                                requestPayloadSha256=hashlib.sha256(extra).hexdigest())
                self.assertEqual(response["body"], ledger.handle_intent(json.loads(extra), "agent-c"))
                arrivals[0].append((extra, [self.sign(response, format, "unit-extra-response")]))
                response_drops[0].append(True)
        raw = archive.export_local_evidence_bundle_bytes(PLAN_RAW, canonicalize(trace), pairs,
            histories, drops, arrivals, response_drops, ledger)
        return raw, bindings_raw

    def audit(self, raw, keys, **kwargs):
        return signed_audit.audit_signed_local_evidence_bundle_bytes(raw, keys, **kwargs)

    def node(self, raw):
        process = subprocess.run([NODE, str(archive.ROOT / "local_evidence_bundle_node_v4.js")],
            input=raw, capture_output=True, cwd=archive.ROOT, timeout=30)
        return json.loads(process.stdout)

    def change_nonselected_signature(self, raw, response=False):
        bundle = json.loads(raw)
        phase = bundle["phases"][0]
        old = phase["arrivals"][-1]["responseWireSha256"] if response else phase["requestSends"][-1]["wireSha256"]
        message = json.loads(base64.b64decode(bundle["wires"][old]))
        value = message["signature"]["value"]
        if message["signature"]["format"] == FORMATS[0]:
            header, _, tail = value.split(".")
            signature = bytearray(base64.urlsafe_b64decode(tail + "=" * (-len(tail) % 4)))
            signature[0] ^= 1
            message["signature"]["value"] = header + ".." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
        else:
            artifact = bytearray(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
            artifact[-1] ^= 1
            message["signature"]["value"] = base64.urlsafe_b64encode(artifact).rstrip(b"=").decode()
        changed = canonicalize(message)
        new = hashlib.sha256(changed).hexdigest()
        del bundle["wires"][old]
        bundle["wires"][new] = base64.b64encode(changed).decode()
        if response:
            phase["arrivals"][-1]["responseWireSha256"] = new
        else:
            phase["requestSends"][-1]["wireSha256"] = new
        return node_resources.NodeResourceBundleTests.rebind(self, bundle)

    def test_all_four_phases_and_rejected_terminals_are_signed_in_both_formats(self):
        for format in FORMATS:
            for reject in (False, True):
                with self.subTest(format=format, reject=reject):
                    raw, keys = self.build(format, reject)
                    result = self.audit(raw, keys)
                    self.assertTrue(result["valid"], result["errors"])
                    self.assertTrue(result["messageSignaturesVerified"])
                    self.assertTrue(result["signatureVerified"])
                    self.assertTrue(result["callerKeyBindingsMatched"])
                    self.assertEqual(4 if reject else 8, result["uniqueMessageWiresVerified"])
                    self.assertTrue(self.node(raw)["valid"])
                    self.assertFalse(result["localReplay"]["jointAudit"]["signatureVerified"])

    def test_cose_unicode_is_supported_but_existing_jws_ascii_subset_is_not_expanded(self):
        for format, expected in ((FORMATS[0], False), (FORMATS[1], True)):
            raw, keys = self.build(format, unicode=True)
            self.assertTrue(archive.replay_local_evidence_bundle_bytes(raw)["valid"])
            result = self.audit(raw, keys)
            self.assertEqual(expected, result["valid"], result["errors"])
            self.assertFalse(result["fullProtocolQualified"])

    def test_dropped_nonselected_request_signature_is_required_after_coordinated_rehash(self):
        for format in FORMATS:
            raw, keys = self.build(format, dropped=True)
            self.assertEqual(9, self.audit(raw, keys)["uniqueMessageWiresVerified"])
            changed = self.change_nonselected_signature(raw)
            self.assertTrue(archive.replay_local_evidence_bundle_bytes(changed)["valid"])
            self.assertTrue(self.node(changed)["valid"])
            rejected = self.audit(changed, keys)
            self.assertFalse(rejected["valid"])
            self.assertTrue(rejected["offlineReplayVerified"])
            self.assertFalse(rejected["messageSignaturesVerified"])
            self.assertIn("signature verification rejected", " ".join(rejected["errors"]))

    def test_dropped_nonselected_generated_response_signature_is_required(self):
        for format in FORMATS:
            raw, keys = self.build(format, extra_response=True)
            self.assertEqual(10, self.audit(raw, keys)["uniqueMessageWiresVerified"])
            changed = self.change_nonselected_signature(raw, response=True)
            self.assertTrue(archive.replay_local_evidence_bundle_bytes(changed)["valid"])
            self.assertTrue(self.node(changed)["valid"])
            self.assertFalse(self.audit(changed, keys)["valid"])

    def test_swapped_public_keys_or_sender_role_kid_format_binding_reject(self):
        raw, keys_raw = self.build(FORMATS[0])
        original = json.loads(keys_raw)
        mutations = []
        swapped = copy.deepcopy(original)
        swapped["bindings"][0]["publicKeySpkiPem"], swapped["bindings"][1]["publicKeySpkiPem"] = swapped["bindings"][1]["publicKeySpkiPem"], swapped["bindings"][0]["publicKeySpkiPem"]
        mutations.append(swapped)
        for field, value in (("agentId", "impostor"), ("role", "RESPONDER"), ("kid", "wrong-kid"), ("format", FORMATS[1])):
            changed = copy.deepcopy(original)
            changed["bindings"][0][field] = value
            mutations.append(changed)
        for changed in mutations:
            with self.subTest(bindings=changed["bindings"][0]["kid"]):
                self.assertFalse(self.audit(raw, canonicalize(changed))["valid"])

    def test_duplicate_extra_missing_and_false_approval_key_inputs_reject(self):
        raw, keys_raw = self.build(FORMATS[1])
        original = json.loads(keys_raw)
        mutations = []
        changed = copy.deepcopy(original)
        changed["bindings"].append(copy.deepcopy(changed["bindings"][0]))
        mutations.append(changed)
        changed = copy.deepcopy(original)
        extra = dict(changed["bindings"][0], agentId="unused-agent")
        changed["bindings"].append(extra)
        mutations.append(changed)
        changed = copy.deepcopy(original)
        changed["bindings"].pop()
        mutations.append(changed)
        mutations.append(dict(original, trustRootQualified=True))
        mutations.append(dict(original, status="APPROVED"))
        for changed in mutations:
            self.assertFalse(self.audit(raw, canonicalize(changed))["valid"])

    def test_invalid_and_wrong_curve_keys_fail_closed(self):
        raw, keys_raw = self.build(FORMATS[0])
        wrong = ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        for pem in ("not a public key", wrong, "非ASCII"):
            changed = json.loads(keys_raw)
            changed["bindings"][0]["publicKeySpkiPem"] = pem
            self.assertFalse(self.audit(raw, canonicalize(changed))["valid"])

    def test_raw_key_binding_parser_and_external_digest_fail_closed(self):
        raw, keys = self.build(FORMATS[0])
        for changed in (b'{"status":"UNTRUSTED_CALLER_INPUT",' + keys[1:],
                        json.dumps(json.loads(keys), indent=2).encode(), b"{}",
                        b" " * (signed_audit.MAX_BINDINGS_BYTES + 1), b"\xff"):
            self.assertFalse(self.audit(raw, changed)["valid"])
        bundle_digest = json.loads(raw)["bundleJcsSha256"]
        accepted = self.audit(raw, keys, expected_bundle_sha256=bundle_digest,
            expected_bindings_wire_sha256=hashlib.sha256(keys).hexdigest())
        self.assertTrue(accepted["valid"], accepted["errors"])
        self.assertTrue(accepted["externalBindingsWireDigestMatched"])
        for kwargs in ({"expected_bundle_sha256": "0" * 64}, {"expected_bindings_wire_sha256": "0" * 64}):
            self.assertFalse(self.audit(raw, keys, **kwargs)["valid"])

    def test_schema_and_crypto_dependency_byte_drift_rejects(self):
        raw, keys = self.build(FORMATS[0])
        original_read = Path.read_bytes
        for name in signed_audit.PINS:
            target = signed_audit.ROOT / name
            def read(path):
                value = original_read(path)
                return value + b" " if path == target else value
            with self.subTest(name=name), patch.object(Path, "read_bytes", read):
                result = self.audit(raw, keys)
                self.assertFalse(result["valid"])
                self.assertIn("unreviewed local dependency bytes", " ".join(result["errors"]))

    def test_schema_validation_uses_exact_pinned_read_not_a_later_reread(self):
        raw, keys = self.build(FORMATS[0])
        bindings = json.loads(keys)
        bindings["unsafeApproval"] = True
        schema_path = signed_audit.ROOT / "local-message-key-bindings-v1.schema.json"
        original_read = Path.read_bytes
        schema = json.loads(original_read(schema_path))
        schema["additionalProperties"] = True
        changed_schema = canonicalize(schema)
        reads = []
        def read(path):
            if path == schema_path:
                reads.append(path)
                if len(reads) > 1:
                    return changed_schema
            return original_read(path)
        with patch.object(Path, "read_bytes", read):
            result = self.audit(raw, canonicalize(bindings))
        self.assertFalse(result["valid"], "Schema bytes changed after hash check must not bypass closure")
        self.assertEqual(1, len(reads))

    def test_signed_messages_do_not_authenticate_declared_time_or_ledger_capture(self):
        raw, keys = self.build(FORMATS[1])
        bundle = json.loads(raw)
        bundle["auditNowServerNs"] += 1
        changed = node_resources.NodeResourceBundleTests.rebind(self, bundle)
        result = self.audit(changed, keys)
        self.assertTrue(result["valid"], result["errors"])
        for flag in ("trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
                     "noncePersistenceVerified", "planTraceLedgerCryptographicallyAuthenticated", "archiveSourceAuthenticated",
                     "captureProvenanceVerified", "lossObservationProvenanceVerified", "resourceEffectsIndependentlyVerified",
                     "deadlineIndependentlyVerified", "futureLossBoundQualified", "safeToApplyResourceEffect",
                     "hostEvidenceQualified", "fullProtocolQualified"):
            self.assertFalse(result[flag], flag)

    def test_repeated_identical_arrivals_verify_unique_wires_without_nonce_authority(self):
        raw, keys = self.build(FORMATS[1])
        bundle = json.loads(raw)
        phase = bundle["phases"][0]
        phase["requestSends"] *= 3
        phase["arrivals"] = [dict(phase["arrivals"][0], responseDropped=value) for value in (True, True, False)]
        old = bundle["traceWireSha256"]
        trace = json.loads(base64.b64decode(bundle["wires"][old]))
        trace["phases"][0]["requestAttemptsSent"] = 3
        trace_raw = canonicalize(trace)
        new = hashlib.sha256(trace_raw).hexdigest()
        del bundle["wires"][old]
        bundle["wires"][new] = base64.b64encode(trace_raw).decode()
        bundle["traceWireSha256"] = new
        result = self.audit(node_resources.NodeResourceBundleTests.rebind(self, bundle), keys)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(8, result["uniqueMessageWiresVerified"])
        self.assertFalse(result["noncePersistenceVerified"])

    def test_valid_signatures_do_not_bypass_inconsistent_resource_ledger(self):
        raw, keys = self.build(FORMATS[0])
        bundle = json.loads(raw)
        bundle["ledgerSnapshot"]["negotiations"][0][5] += 1
        result = self.audit(node_resources.NodeResourceBundleTests.rebind(self, bundle), keys)
        self.assertFalse(result["valid"])
        self.assertFalse(result["messageSignaturesVerified"])
        self.assertIn("local replay rejected", " ".join(result["errors"]))


if __name__ == "__main__":
    unittest.main()
