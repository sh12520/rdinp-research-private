"""Cross-implementation vectors for candidate JCS integer-profile digests."""

import base64
import hashlib
import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from group_wire import (MESSAGE_DOMAIN, RESOURCE_DOMAIN, digest_json,
                        group_decision_digest, message_digest,
                        resource_vector_digest, seal_message)
from jcs_integer_profile import CANONICALIZATION_ID, canonicalize


ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT.parent
V05_CANON_PATH = OUTPUTS / "6g-rdinp-v0.5-reliability-candidate" / "jcs_integer_profile.py"
NODE_CRYPTO = OUTPUTS / "6g-rdinp-v0.4-draft" / "security" / "rdinp_crypto.js"


def _v05_canonicalize():
    spec = importlib.util.spec_from_file_location("rdinp_v05_jcs_integer", V05_CANON_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.canonicalize


class GroupJcsInteropTests(unittest.TestCase):
    def test_integer_profile_matches_existing_v05_python_reference(self):
        reference = _v05_canonicalize()
        cases = [
            {"😀": "emoji", "\ue000": "private", "€": "euro",
             "a": "line\nquote\"", "n": 9007199254740991},
            {"nested": [{"z": 0, "a": -7}], "text": "中文/6G"},
            {"empty": [], "false": False, "nil": None, "true": True},
        ]
        for value in cases:
            with self.subTest(value=value):
                self.assertEqual(reference(value), canonicalize(value))

    def test_integer_profile_rejects_values_outside_its_wire_domain(self):
        for value in ({"n": 9007199254740992}, {"n": 1.5}, {"bad": "\ud800"}):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError):
                    canonicalize(value)

    @unittest.skipIf(shutil.which("node") is None, "Node.js unavailable")
    def test_message_resource_and_decision_digests_match_independent_node_jcs(self):
        resources = {"cpuMilli": 400, "bandwidthKbps": 700}
        decision = {
            "groupId": "g-1", "intentId": "i-1", "memberSetDigest": "a" * 64,
            "planSha256": "b" * 64, "resourceEpoch": 1,
            "requestedResources": resources, "outcome": "COMMIT",
            "reason": "ALL_ACCEPTED_AND_FEASIBLE",
        }
        message = seal_message({
            "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
            "canonicalization": CANONICALIZATION_ID, "messageType": "GROUP_VOTE",
            "groupId": "g-1", "intentId": "i-1", "memberSetDigest": "a" * 64,
            "planSha256": "b" * 64, "senderId": "agent-a",
            "recipientId": "resource-authority", "attemptOrdinal": 1,
            "body": {"vote": "ACCEPT", "resourceEpoch": 1,
                     "requestedResourcesDigest": resource_vector_digest(resources)},
        })
        preimage = {key: value for key, value in message.items() if key != "messageDigest"}
        vectors = [
            (MESSAGE_DOMAIN, preimage, message_digest(message)),
            (RESOURCE_DOMAIN, resources, resource_vector_digest(resources)),
            (b"6G-RDINP:GROUP-DECISION:0.6-OPTION-B-CANDIDATE\x00",
             decision, group_decision_digest(decision)),
        ]
        payload = [{"domainHex": domain.hex(), "value": value}
                   for domain, value, _ in vectors]
        encoded = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        script = (
            "const crypto=require('crypto');"
            "const {jcsCanonicalize}=require(process.argv[1]);"
            "const items=JSON.parse(Buffer.from(process.argv[2],'base64').toString('utf8'));"
            "const out=items.map(x=>{const b=jcsCanonicalize(x.value);"
            "const d=crypto.createHash('sha256').update(Buffer.concat(["
            "Buffer.from(x.domainHex,'hex'),b])).digest('hex');"
            "return {canonicalB64:b.toString('base64'),digest:d};});"
            "process.stdout.write(JSON.stringify(out));"
        )
        actual = json.loads(subprocess.check_output(
            ["node", "-e", script, str(NODE_CRYPTO), encoded.decode("ascii")],
            timeout=15))
        self.assertEqual(3, len(actual))
        for index, ((domain, value, expected_digest), result) in enumerate(zip(vectors, actual)):
            with self.subTest(vector=index):
                self.assertEqual(canonicalize(value), base64.b64decode(result["canonicalB64"]))
                self.assertEqual(expected_digest, result["digest"])
                self.assertEqual(expected_digest, digest_json(domain, value))

    def test_message_canonicalization_id_is_digest_bound(self):
        message = {
            "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
            "canonicalization": CANONICALIZATION_ID, "messageType": "GROUP_ACK",
            "groupId": "g-1", "intentId": "i-1", "memberSetDigest": "a" * 64,
            "planSha256": "b" * 64, "senderId": "agent-a",
            "recipientId": "resource-authority", "attemptOrdinal": 1,
            "body": {"decisionDigest": "c" * 64},
        }
        sealed = seal_message(message)
        changed = dict(sealed, canonicalization="UNSUPPORTED-CANON")
        self.assertNotEqual(sealed["messageDigest"], message_digest(changed))
        self.assertEqual(hashlib.sha256(MESSAGE_DOMAIN + canonicalize(message)).hexdigest(),
                         sealed["messageDigest"])


if __name__ == "__main__":
    unittest.main()
