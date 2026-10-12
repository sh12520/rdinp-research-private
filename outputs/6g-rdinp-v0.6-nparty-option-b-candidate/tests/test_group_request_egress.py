"""Synthetic coordinator egress accounting; not actual packet provenance."""

import copy
import hashlib
import json
from pathlib import Path
import unittest

from group_model import GroupCoordinatorModel, member_set_digest
from group_request_egress import audit_group_request_egress
from group_wire import group_decision_digest, seal_message


ROOT = Path(__file__).resolve().parents[1]
PLAN_RAW = (ROOT / "example-b2-three-member-plan.json").read_bytes()
MEMBERS = ("agent-a", "agent-b", "agent-c")
COORDINATOR = "resource-authority"
REQUEST = {"cpuMilli": 500, "bandwidthKbps": 1000}
PLAN_SHA = hashlib.sha256(PLAN_RAW).hexdigest()


def wire(message_type, recipient, ordinal=1, *, decision=None,
         plan_sha=PLAN_SHA):
    if decision is None:
        body = {"resourceEpoch": 1, "requestedResources": REQUEST}
    else:
        body = decision
    message = {
        "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
        "canonicalization": "JCS-RFC8785-INT-V1",
        "messageType": message_type, "groupId": "group-1", "intentId": "intent-1",
        "memberSetDigest": member_set_digest(MEMBERS),
        "planSha256": plan_sha, "senderId": COORDINATOR,
        "recipientId": recipient, "attemptOrdinal": ordinal,
        "body": body,
    }
    if decision is not None:
        message["decisionDigest"] = group_decision_digest(decision)
    return json.dumps(seal_message(message), sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def committed_decision():
    authority = GroupCoordinatorModel(
        "group-1", "intent-1", MEMBERS, REQUEST,
        {"cpuMilli": 1000, "bandwidthKbps": 2000}, 1, 0, 500, 600, PLAN_SHA)
    for member in MEMBERS:
        authority.vote(member, "ACCEPT", 100)
    return authority.finalize(400)


def audit(events, plan_raw=PLAN_RAW):
    return audit_group_request_egress(
        plan_raw, events, coordinator_id=COORDINATOR, group_id="group-1",
        intent_id="intent-1", resource_epoch=1,
        requested_resources=REQUEST)


class GroupRequestEgressTests(unittest.TestCase):
    def test_all_six_streams_at_nine_sends_fit_request_and_wire_budgets(self):
        decision = committed_decision()
        events = [wire("GROUP_PREPARE", member, ordinal)
                  for member in MEMBERS for ordinal in range(1, 10)]
        events += [wire("GROUP_DECISION", member, ordinal, decision=decision)
                   for member in MEMBERS for ordinal in range(1, 10)]
        result = audit(events)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(54, result["requestDatagramsObserved"])
        self.assertEqual(54, result["requestDatagramBudget"])
        self.assertEqual(108, result["wireDatagramBudget"])
        self.assertFalse(result["completeEgressProvenanceVerified"])
        self.assertFalse(result["responseEgressVerified"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_identical_repeat_still_consumes_a_send_slot(self):
        first = wire("GROUP_PREPARE", MEMBERS[0])
        self.assertTrue(audit([first] * 9)["valid"])
        failed = audit([first] * 10)
        self.assertFalse(failed["valid"])
        self.assertIn("exceeds per-member wave datagram budget", failed["errors"][0])
        self.assertEqual(10, failed["requestDatagramsObserved"])

    def test_attempt_gap_and_exact_byte_change_fail_closed(self):
        second = wire("GROUP_PREPARE", MEMBERS[0], 2)
        self.assertIn("non-contiguous first attempt", audit([second])["errors"][0])
        first = wire("GROUP_PREPARE", MEMBERS[0])
        reserialized = json.dumps(json.loads(first), indent=2).encode("utf-8")
        self.assertIn("changed exact bytes", audit([first, reserialized])["errors"][0])

    def test_plan_pin_message_family_and_duplicate_json_key_rejected(self):
        wrong = wire("GROUP_PREPARE", MEMBERS[0], plan_sha="0" * 64)
        self.assertIn("does not bind expected", audit([wrong])["errors"][0])
        response = json.loads(wire("GROUP_PREPARE", MEMBERS[0]))
        response["messageType"] = "GROUP_VOTE"
        self.assertIn("not a planned coordinator request", audit([
            json.dumps(response).encode("utf-8")])["errors"][0])
        valid = wire("GROUP_PREPARE", MEMBERS[0])
        duplicated = valid.replace(b'"groupId":',
                                   b'"groupId":"shadow","groupId":', 1)
        self.assertIn("duplicate JSON key", audit([duplicated])["errors"][0])

    def test_cross_member_decision_must_remain_one_immutable_value(self):
        decision = committed_decision()
        conflicting = copy.deepcopy(decision)
        conflicting["outcome"] = "ABORT"
        conflicting["reason"] = "RESOURCE_INFEASIBLE"
        events = [wire("GROUP_DECISION", MEMBERS[0], decision=decision),
                  wire("GROUP_DECISION", MEMBERS[1], decision=conflicting)]
        self.assertIn("changed the immutable group decision", audit(events)["errors"][0])


if __name__ == "__main__":
    unittest.main()
