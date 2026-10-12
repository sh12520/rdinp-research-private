"""Local pair correlation checks, not evidence of actual transmissions."""

import copy
import hashlib
import json
import unittest
from pathlib import Path

from group_exchange_pair import audit_exchange_pair
from group_model import _canonical_jcs, member_set_digest
from group_wire import group_decision_digest, resource_vector_digest, seal_message


ROOT = Path(__file__).resolve().parents[1]
PLAN_RAW = (ROOT / "example-b2-three-member-plan.json").read_bytes()
MEMBERS = ("agent-a", "agent-b", "agent-c")
COORDINATOR = "resource-authority"
GROUP = "group-pair"
INTENT = "intent-pair"
RESOURCES = {"cpuMilli": 300, "bandwidthKbps": 600}
PLAN_SHA = hashlib.sha256(PLAN_RAW).hexdigest()


def message(kind, sender, recipient, ordinal, body, decision_digest=None):
    item = {"protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
            "canonicalization": "JCS-RFC8785-INT-V1", "messageType": kind,
            "groupId": GROUP, "intentId": INTENT,
            "memberSetDigest": member_set_digest(MEMBERS),
            "planSha256": PLAN_SHA, "senderId": sender,
            "recipientId": recipient, "attemptOrdinal": ordinal,
            "body": body}
    if decision_digest is not None:
        item["decisionDigest"] = decision_digest
    return _canonical_jcs(seal_message(item))


def prepare_pair(member="agent-a", request_ordinal=1, response_ordinal=1):
    request = message("GROUP_PREPARE", COORDINATOR, member, request_ordinal,
                      {"resourceEpoch": 1, "requestedResources": RESOURCES})
    response = message("GROUP_VOTE", member, COORDINATOR, response_ordinal,
                       {"vote": "ACCEPT", "resourceEpoch": 1,
                        "requestedResourcesDigest": resource_vector_digest(RESOURCES)})
    return request, response


def decision_pair(member="agent-a", request_ordinal=1, response_ordinal=1):
    body = {"groupId": GROUP, "intentId": INTENT,
            "memberSetDigest": member_set_digest(MEMBERS),
            "planSha256": PLAN_SHA, "resourceEpoch": 1,
            "requestedResources": RESOURCES, "outcome": "COMMIT",
            "reason": "ALL_ACCEPTED_AND_FEASIBLE"}
    digest = group_decision_digest(body)
    request = message("GROUP_DECISION", COORDINATOR, member, request_ordinal,
                      body, digest)
    response = message("GROUP_ACK", member, COORDINATOR, response_ordinal,
                       {"decisionDigest": digest})
    return request, response


def audit(request, response, member="agent-a", plan_raw=PLAN_RAW):
    return audit_exchange_pair(plan_raw, request, response,
                               coordinator_id=COORDINATOR, group_id=GROUP,
                               intent_id=INTENT, member_id=member,
                               resource_epoch=1, requested_resources=RESOURCES)


class GroupExchangePairTests(unittest.TestCase):
    def test_both_waves_pair_and_keep_external_gates_false(self):
        for factory, request_type, response_type in (
                (prepare_pair, "GROUP_PREPARE", "GROUP_VOTE"),
                (decision_pair, "GROUP_DECISION", "GROUP_ACK")):
            with self.subTest(request_type=request_type):
                request, response = factory()
                result = audit(request, response)
                self.assertEqual([], result["errors"])
                self.assertTrue(result["pairCorrelated"])
                self.assertEqual((request_type, response_type),
                                 (result["requestType"], result["responseType"]))
                self.assertFalse(result["externalAuthenticationVerified"])
                self.assertFalse(result["sourceTransmissionVerified"])
                self.assertFalse(result["memberDurabilityVerified"])
                self.assertFalse(result["fullProtocolQualified"])

    def test_individually_well_formed_but_unsent_attempt_is_rejected(self):
        for factory in (prepare_pair, decision_pair):
            with self.subTest(factory=factory.__name__):
                request, response = factory(response_ordinal=2)
                result = audit(request, response)
                self.assertFalse(result["valid"])
                self.assertIn("response attempt", result["errors"][0])

    def test_individually_well_formed_but_wrong_member_is_rejected(self):
        request, _ = prepare_pair("agent-a")
        _, response = prepare_pair("agent-b")
        result = audit(request, response)
        self.assertFalse(result["valid"])
        self.assertIn("response route", result["errors"][0])

    def test_ack_to_different_decision_is_rejected(self):
        request, response = decision_pair()
        changed = json.loads(response)
        changed["body"]["decisionDigest"] = "0" * 64
        response = _canonical_jcs(seal_message({key: value for key, value in
                                                 changed.items() if key != "messageDigest"}))
        result = audit(request, response)
        self.assertFalse(result["valid"])
        self.assertIn("ACK does not bind", result["errors"][0])

    def test_closed_shape_byte_pin_and_duplicate_key_reject(self):
        request, response = prepare_pair()
        wrong_route = audit(request, response, member="agent-b")
        self.assertIn("request route", wrong_route["errors"][0])
        mutated_plan = copy.deepcopy(json.loads(PLAN_RAW))
        mutated_plan["planId"] = "another-plan"
        unpinned = audit(request, response, plan_raw=_canonical_jcs(mutated_plan))
        self.assertFalse(unpinned["valid"])
        self.assertIn("plan", unpinned["errors"][0])
        duplicate = request.replace(b'"groupId":"group-pair",',
                                    b'"groupId":"group-pair","groupId":"group-pair",')
        self.assertIn("duplicate JSON key", audit(duplicate, response)["errors"][0])
        extra = json.loads(response)
        extra["notAllowed"] = True
        invalid = audit(request, _canonical_jcs(extra))
        self.assertFalse(invalid["valid"])
        self.assertIn("schema invalid", invalid["errors"][0])


if __name__ == "__main__":
    unittest.main()
