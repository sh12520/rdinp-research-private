"""Pinned message Schema differential coverage; no trust/host qualification."""

import base64
import copy
import json
import shutil
import subprocess
import unittest

import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from negotiation_message import VALIDATOR
from tests import test_local_evidence_bundle_node_v3 as fixtures
from tests.test_negotiation_message_pair import encode
from tests.test_negotiation_message_schema import message

NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node unavailable; no cross-runtime result")
class NodeWireSchemaBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.NodeProtocolBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def node(self, raw, digest=None, version=4):
        command = [NODE, str(archive.ROOT / ("local_evidence_bundle_node_v%d.js" % version))]
        if digest is not None:
            command.append(digest)
        process = subprocess.run(command, input=raw, capture_output=True, cwd=archive.ROOT, timeout=30)
        result = json.loads(process.stdout)
        self.assertEqual(0 if result["valid"] else 1, process.returncode, process.stderr.decode())
        return result

    def wire_checks(self, raws, schema_raw=None):
        module = str(archive.ROOT / "negotiation_message_schema_node_v1.js")
        code = "const m=require(%s),p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(p.raws.map(r=>m.auditMessageBytes(Buffer.from(r,'base64'),p.schema===null?null:Buffer.from(p.schema,'base64')))));" % json.dumps(module)
        process = subprocess.run([NODE, "-e", code], input=encode({"raws": [base64.b64encode(raw).decode() for raw in raws],
            "schema": None if schema_raw is None else base64.b64encode(schema_raw).decode()}),
            capture_output=True, timeout=30)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        return json.loads(process.stdout)

    def schema_parity(self, items):
        results = self.wire_checks([encode(item) for item in items])
        self.assertEqual(len(items), len(results))
        for index, (item, result) in enumerate(zip(items, results)):
            with self.subTest(index=index):
                self.assertEqual(VALIDATOR.is_valid(item), result["valid"], result["errors"])
                self.assertFalse(result["signatureVerified"])
                self.assertFalse(result["safeToApplyResourceEffect"])
                self.assertFalse(result["fullProtocolQualified"])
        return results

    def variants(self):
        values = [message(kind, phase) for kind in ("INTENT_REQUEST", "INTENT_DECISION", "COMMIT_REQUEST", "COMMIT_RECEIPT")
            for phase in (("INTENT_INITIAL", "INTENT_REPLAY") if kind.startswith("INTENT") else ("COMMIT_INITIAL", "COMMIT_REPLAY"))]
        for reason in ("RESOURCE_EPOCH_CHANGED", "RESOURCE_EPOCH_CHANGED_INFEASIBLE", "RESOURCE_INFEASIBLE"):
            item = message("INTENT_DECISION")
            item["body"] = {"status": "RESOURCE_REJECTED", "reason": reason, "resourceEpoch": 1, "decisionDigest": "a" * 64}
            values.append(item)
        item = message("COMMIT_RECEIPT")
        item["body"] = {"status": "COMMIT_NOT_APPLIED", "reason": "RESERVATION_EXPIRED",
            "reservationId": "res-expired", "resourceEpoch": 1, "fencingToken": 1,
            "decisionDigest": "a" * 64, "commitApplied": False, "receiptDigest": "b" * 64}
        values.append(item)
        return values

    def test_all_message_variants_and_signature_shapes_match(self):
        items = self.variants()
        cose = message()
        cose["signature"].update(format="COSE-SIGN1-DETACHED", value="abcdefghijklmnop")
        items.append(cose)
        results = self.schema_parity(items)
        self.assertTrue(all(result["valid"] for result in results))
        for key in ("$ref", "allOf", "if", "then", "not", "anyOf", "oneOf", "format", "additionalProperties"):
            self.assertIn(key, results[0]["schemaKeywordsEvaluated"])

    def test_every_required_envelope_and_body_field_is_checked(self):
        items = []
        schema = json.loads((archive.ROOT / "negotiation-message.schema.json").read_bytes())
        for base in self.variants():
            for key in schema["required"]:
                item = copy.deepcopy(base)
                del item[key]
                items.append(item)
            for key in base["body"]:
                item = copy.deepcopy(base)
                del item["body"][key]
                items.append(item)
        results = self.schema_parity(items)
        self.assertTrue(all(not result["valid"] for result in results))

    def test_closed_shapes_direction_and_roles(self):
        items = []
        for base in self.variants():
            for container in ((), ("body",), ("signature",), ("sender",), ("recipient",)):
                item = copy.deepcopy(base)
                target = item
                for field in container:
                    target = target[field]
                target["unregistered"] = 1
                items.append(item)
        for kind in ("INTENT_REQUEST", "COMMIT_REQUEST"):
            for field in ("responseToAttempt", "requestPayloadSha256"):
                item = message(kind)
                item[field] = 1 if field == "responseToAttempt" else "a" * 64
                items.append(item)
        for kind in ("INTENT_DECISION", "COMMIT_RECEIPT"):
            item = message(kind)
            item["messageAttempt"] = 1
            items.append(item)
        for kind in ("INTENT_REQUEST", "INTENT_DECISION", "COMMIT_REQUEST", "COMMIT_RECEIPT"):
            item = message(kind)
            item["sender"]["role"] = "RESPONDER" if kind.endswith("REQUEST") else "INITIATOR"
            items.append(item)
            item = message(kind)
            item["phaseId"] = "COMMIT_INITIAL" if kind.startswith("INTENT") else "INTENT_INITIAL"
            items.append(item)
        self.assertTrue(all(not result["valid"] for result in self.schema_parity(items)))

    def test_integer_unicode_length_and_digest_pattern_boundaries(self):
        items = []
        for value in (0, 1, 289, 290, True, "1"):
            item = message()
            item["messageAttempt"] = value
            items.append(item)
        for value in (0, 1, 9007199254740991, 9007199254740992, True, "1"):
            item = message()
            item["body"]["requestedResources"]["cpuMilli"] = value
            items.append(item)
        for text in ("", "a" * 128, "a" * 129, "\U0001f642" * 128, "\U0001f642" * 129):
            item = message()
            item["intentId"] = text
            items.append(item)
        for text in ("a" * 64, "A" * 64, "a" * 63, "a" * 64 + "\n", "a" * 64 + "\r", "a" * 64 + "\u2028"):
            item = message()
            item["compositionProfileDigest"] = text
            items.append(item)
        self.schema_parity(items)

    def test_installed_uuid_format_acceptance_edges_match(self):
        uuid = "00000000-0000-4000-8000-000000000001"
        values = [uuid, uuid.upper(), uuid.replace("-", ""), "{" + uuid + "}", "urn:uuid:" + uuid,
            uuid + "-", uuid + "--", uuid[:-1] + "-1", uuid + "\n", uuid + "\r",
            "+0000000-0000-4000-8000-000000000001", "000_0000-0000-4000-8000-000000000001",
            "٠" * 8 + "-0000-4000-8000-000000000001",
            "\U0001d7ce" * 8 + "-0000-4000-8000-000000000001",
            "0x000000-0000-4000-8000-000000000001",
            "00000000-0000-4000-8000-00000000000g", uuid[1:], uuid + "{}"]
        items = []
        for value in values:
            item = message()
            item["messageId"] = value
            items.append(item)
        self.schema_parity(items)
        # Do not silently turn FormatChecker compatibility into canonical UUID policy.
        self.assertTrue(VALIDATOR.is_valid(items[5]))

    def test_installed_calendar_date_time_profile_edges_match(self):
        values = ["2024-02-29T23:59:59Z", "2023-02-29T00:00:00Z", "2000-02-29T00:00:00Z",
            "1900-02-29T00:00:00Z", "0000-01-01T00:00:00Z", "0001-01-01T00:00:00Z",
            "2026-09-24t00:00:00z", "2026-09-24T00:00:00.123456Z", "2026-09-24T00:00:00Z\n",
            "2026-09-24T00:00:00Z\r", "2026-09-24T00:00:00Z\u2028",
            "2026-09-24T23:59:60Z", "2026-09-24T24:00:00Z", "2026-09-24T00:00:00+23:59",
            "2026-09-24T00:00:00+24:00", "2026-09-24T00:00:00-00:00", "2026-04-31T00:00:00Z",
            "2026-01-01T00:00:00", "2026-01-01 00:00:00Z", "２０２６-01-01T00:00:00Z"]
        items = []
        for value in values:
            for kind in ("INTENT_REQUEST", "INTENT_DECISION"):
                item = message(kind)
                if kind == "INTENT_REQUEST":
                    item["createdAt"] = value
                else:
                    item["body"]["reservationExpiresAt"] = value
                items.append(item)
        self.schema_parity(items)

    def test_signature_and_oneof_variant_negative_controls(self):
        items = []
        for field, value in (("alg", "Ed25519"), ("scope", "wrong"), ("canonicalization", "JSON"),
                             ("format", "RAW"), ("value", "short"), ("value", "abcdefghijklmnop"),
                             ("value", "abcdefghijklmnop..qrstuvwxyz012345\r")):
            item = message()
            item["signature"][field] = value
            items.append(item)
        for value in (False, True, 0, "false"):
            item = self.variants()[-1]
            item["body"]["commitApplied"] = value
            items.append(item)
        item = message("INTENT_DECISION")
        item["body"]["reason"] = "RESOURCE_INFEASIBLE"
        items.append(item)
        self.schema_parity(items)

    def test_schema_byte_drift_and_strict_json_profile_are_rejected(self):
        schema_raw = (archive.ROOT / "negotiation-message.schema.json").read_bytes()
        self.assertFalse(self.wire_checks([encode(message())], schema_raw + b" ")[0]["valid"])
        raw = encode(message())
        fractional = raw.replace(b'"messageAttempt":1', b'"messageAttempt":1.0')
        self.assertNotEqual(raw, fractional)
        self.assertTrue(VALIDATOR.is_valid(json.loads(fractional)))
        with self.assertRaises(ValueError):
            canonicalize(json.loads(fractional))
        duplicated = b'{"protocol":"6G-RDINP",' + raw[1:]
        for result in self.wire_checks([fractional, duplicated, b"\xff", b'{"x":"\\ud800"}', b" " * (2 * 1024 * 1024 + 1)]):
            self.assertFalse(result["valid"])

    def test_known_archives_validate_every_wire_and_preserve_manifest(self):
        for reject in (False, True):
            data = self.fixture.fixture.build(reject)
            raw = self.fixture.export(data)
            digest = json.loads(raw)["bundleJcsSha256"]
            node = self.node(raw, digest)
            py = archive.replay_local_evidence_bundle_bytes(raw, digest)
            self.assertTrue(node["valid"], node["errors"])
            self.assertTrue(py["valid"], py["errors"])
            self.assertTrue(node["wireMessageSchemaValidated"])
            self.assertEqual(4 if reject else 8, node["wireSchemaSummary"]["uniqueMessageWiresValidated"])
            self.assertEqual(py["jointAudit"]["manifestJcsSha256"], node["manifestJcsSha256"])
            for flag in ("fullPythonAuditEquivalent", "signatureVerified", "archiveSourceAuthenticated",
                         "futureLossBoundQualified", "hostEvidenceQualified", "fullProtocolQualified"):
                self.assertFalse(node[flag], flag)

    def test_prior_dropped_request_schema_gap_is_closed(self):
        raw = self.fixture.changed_dropped_wire(self.fixture.dropped_retry_bundle(),
            lambda r: r.update(unregisteredWireField="not-allowed"))
        self.assertTrue(self.node(raw, version=3)["valid"])
        self.assertFalse(self.node(raw)["valid"])
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(raw)["valid"])

    def test_all_dropped_nonselected_wire_fields_are_checked(self):
        changes = [lambda r: r.update(createdAt="2026-02-30T00:00:00Z"),
                   lambda r: r.update(messageId="not-a-uuid"),
                   lambda r: r["signature"].update(alg="Ed25519"),
                   lambda r: r["signature"].update(value="not-a-detached-jws"),
                   lambda r: r["signature"].update(scope="wrong"),
                   lambda r: r["body"]["requestedResources"].update(extra=1)]
        original = self.fixture.dropped_retry_bundle()
        for change in changes:
            raw = self.fixture.changed_dropped_wire(copy.deepcopy(original), change)
            self.assertFalse(self.node(raw)["valid"])
            self.assertFalse(archive.replay_local_evidence_bundle_bytes(raw)["valid"])

    def test_external_original_digest_still_rejects_coordinated_changes(self):
        raw = self.fixture.export(self.fixture.fixture.build())
        self.assertFalse(self.node(raw, "0" * 64)["valid"])


if __name__ == "__main__":
    unittest.main()
