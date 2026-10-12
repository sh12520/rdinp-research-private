"""Synthetic negative controls for caller-asserted loss-stream classification."""

import hashlib
import json
import unittest
from pathlib import Path

from loss_scope_contract import PHASE_ROOT
from scoped_message_events import audit_scoped_message_events
from tests.test_negotiation_message_pair import encode, next_attempt, pair


ROOT = Path(__file__).resolve().parent
PLAN_RAW = (PHASE_ROOT / "examples/b2-four-phase-shared-clock-candidate.json").read_bytes()
EXAMPLE = json.loads((ROOT / "example-b2-loss-scope-candidate.json").read_bytes())


def contract_raw():
    contract = json.loads(json.dumps(EXAMPLE))
    contract["negotiationId"] = "neg-1"
    contract["initiatorId"] = "agent-c"
    contract["responderId"] = "agent-s"
    for scope in contract["phaseScopes"]:
        scope["operationId"] = ("intent-operation-1" if
                                scope["phaseId"].startswith("INTENT_") else
                                "commit-operation-1")
    return encode(contract)


def event(raw, delivered):
    return {"messageRaw": raw, "delivered": delivered}


def second_pair():
    first_request, first_response = pair("INTENT_REQUEST", "INTENT_INITIAL")
    second_request = next_attempt(first_request, 2)
    second_response = json.loads(first_response)
    second_response["responseToAttempt"] = 2
    second_response["requestPayloadSha256"] = hashlib.sha256(second_request).hexdigest()
    second_response["messageId"] = "00000000-0000-4000-8000-000000000004"
    second_response["signature"]["nonce"] = "synthetic-second-response-nonce"
    return first_request, first_response, second_request, encode(second_response)


class ScopedMessageEventTests(unittest.TestCase):
    def audit(self, events):
        return audit_scoped_message_events(PLAN_RAW, contract_raw(), events)

    def test_interleaved_response_masks_two_target_losses_in_global_stream(self):
        request1, response1, request2, response2 = second_pair()
        other = json.loads(response1)
        other["negotiationId"] = "other-negotiation"
        other_response = encode(other)
        result = self.audit([event(request1, True), event(request2, True),
                             event(response1, False), event(other_response, True),
                             event(response2, False)])
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(1, result["globalMaximumLossRun"]["RESPONSE"])
        self.assertEqual(2, result["phaseStreams"]["INTENT_INITIAL"]["RESPONSE"]["maximumLossRun"])
        self.assertEqual(1, result["excludedOtherTrafficEvents"])
        self.assertFalse(result["captureProvenanceVerified"])
        self.assertFalse(result["hardBoundQualified"])

    def test_interleaved_request_masks_two_target_losses(self):
        request1, _, request2, _ = second_pair()
        other = json.loads(request1)
        other["negotiationId"] = "other-negotiation"
        result = self.audit([event(request1, False), event(encode(other), True),
                             event(request2, False)])
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(1, result["globalMaximumLossRun"]["REQUEST"])
        self.assertEqual(2, result["phaseStreams"]["INTENT_INITIAL"]["REQUEST"]["maximumLossRun"])
        self.assertIsNone(result["phaseStreams"]["INTENT_INITIAL"]["RESPONSE"]["maximumLossRun"])

    def test_response_needs_delivered_request_and_exact_request_hash(self):
        request, response = pair("INTENT_REQUEST", "INTENT_INITIAL")
        denied = self.audit([event(request, False), event(response, False)])
        self.assertFalse(denied["valid"])
        self.assertIn("no supplied delivered target request", denied["errors"][0])
        changed = json.loads(response)
        changed["requestPayloadSha256"] = "0" * 64
        denied = self.audit([event(request, True), event(encode(changed), True)])
        self.assertFalse(denied["valid"])
        self.assertIn("does not bind canonical signed request", denied["errors"][0])

    def test_target_cannot_escape_scope_by_changing_operation_or_agent(self):
        request, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        for field in ("operationId", "sender"):
            with self.subTest(field=field):
                changed = json.loads(request)
                if field == "operationId":
                    changed[field] = "other-operation"
                else:
                    changed[field]["agentId"] = "other-agent"
                denied = self.audit([event(encode(changed), True)])
                self.assertFalse(denied["valid"])
                self.assertIn("target identity/phase/plan mismatch", denied["errors"][0])

    def test_same_attempt_changed_bytes_and_duplicate_json_key_fail_closed(self):
        request, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        changed = json.loads(request)
        changed["signature"]["nonce"] = "changed-nonce"
        denied = self.audit([event(request, True), event(encode(changed), True)])
        self.assertFalse(denied["valid"])
        self.assertIn("changes bytes of one target attempt", denied["errors"][0])
        duplicate = request.replace(b'"protocol":"6G-RDINP",',
                                    b'"protocol":"6G-RDINP","protocol":"6G-RDINP",')
        denied = self.audit([event(duplicate, True)])
        self.assertFalse(denied["valid"])
        self.assertIn("duplicate JSON key", denied["errors"][0])

    def test_missing_event_and_invalid_contract_never_qualify(self):
        self.assertFalse(self.audit([])["valid"])
        request, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        bad_contract = json.loads(contract_raw())
        bad_contract["approved"] = True
        result = audit_scoped_message_events(
            PLAN_RAW, encode(bad_contract), [event(request, True)])
        self.assertFalse(result["valid"])
        self.assertFalse(result["fullProtocolQualified"])

    def test_request_gap_and_egress_budget_violation_fail_closed(self):
        request, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        gap = self.audit([event(next_attempt(request, 2), True)])
        self.assertFalse(gap["valid"])
        self.assertIn("attempt gap/regression", gap["errors"][0])
        over_budget = self.audit([event(request, True)] * 10)
        self.assertFalse(over_budget["valid"])
        self.assertIn("supplied datagrams exceed maxAttempts", " ".join(over_budget["errors"]))

    def test_duplicate_response_cannot_hide_missing_request_arrival(self):
        request, response = pair("INTENT_REQUEST", "INTENT_INITIAL")
        result = self.audit([event(request, True), event(response, True),
                             event(response, True)])
        self.assertFalse(result["valid"])
        self.assertIn("more supplied responses than delivered requests",
                      " ".join(result["errors"]))
        self.assertFalse(result["responseGenerationCoverageVerified"])
        self.assertFalse(result["networkDuplicationQualified"])

    def test_missing_response_is_not_reclassified_as_network_loss(self):
        request, _ = pair("INTENT_REQUEST", "INTENT_INITIAL")
        result = self.audit([event(request, True)])
        self.assertTrue(result["valid"], result["errors"])
        self.assertIsNone(result["phaseStreams"]["INTENT_INITIAL"]["RESPONSE"]["candidateBoundHeldOnSuppliedEvents"])
        self.assertFalse(result["responseGenerationCoverageVerified"])


if __name__ == "__main__":
    unittest.main()
