#!/usr/bin/env python3
"""Static cross-checks between the terminal-outcome note and RDINP draft."""
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SCHEMA = json.loads((ROOT / "6g-rdinp-standard-draft-00" / "rdinp-v1.0.schema.json").read_text(encoding="utf-8"))
SPEC = (ROOT / "6g-rdinp-standard-draft-00" / "draft-rdinp-00.md").read_text(encoding="utf-8")
NOTE = (ROOT / "rdinp-v3b0-terminal-outcome-evidence-crosswalk-draft-v2-20260924.md").read_text(encoding="utf-8")


class TerminalOutcomeCrosswalkTests(unittest.TestCase):
    def test_terminal_decision_is_responder_owned_signed_outcome_object(self):
        terminal = SCHEMA["$defs"]["TerminalDecision"]
        self.assertTrue({"decisionId", "outcome", "decisionDigest", "reasonCode",
                         "decidedBy", "decidedAt", "resourceDisposition"}.issubset(
                             set(terminal["required"])))
        self.assertEqual(["REJECTED", "ABORTED", "EXPIRED"],
                         terminal["properties"]["outcome"]["enum"])
        self.assertIn("decidedBy 必须是 R", SPEC)

    def test_abort_request_is_not_a_terminal_decision_and_ack_binds_digest(self):
        abort = SCHEMA["$defs"]["AbortRequestPayload"]
        ack = SCHEMA["$defs"]["TerminateAckPayload"]
        self.assertEqual(["requestId", "reasonCode"], abort["required"])
        self.assertNotIn("decision", abort["properties"])
        self.assertEqual(["terminateMessageId", "decisionId", "decisionDigest"], ack["required"])
        self.assertIn("本身非终局", SPEC)
        self.assertIn("is a request, not a terminal decision", NOTE)

    def test_commit_assumption_breach_cannot_be_rewritten_as_failure_terminal(self):
        self.assertIn("MUST NOT** transition from COMMITTING to any failure terminal state.", SPEC)
        self.assertIn("RECOVERY_REQUIRED", SPEC)
        self.assertIn("保留已持久化 COMMIT/资源决定", SPEC)
        self.assertIn("post-COMMIT preserves the commit and enters recovery", NOTE)

    def test_existing_agreement_property_is_durable_matching_decision_not_common_knowledge(self):
        self.assertIn("失败时双方保存 R 签发的同一 TerminalDecision", SPEC)
        self.assertIn("verified retrospectively from both evidence sets", NOTE)
        self.assertIn("Do not silently strengthen this to", NOTE)

    def test_protocol_decision_and_local_timing_terminal_remain_distinct(self):
        self.assertIn("OPERATION_TERMINAL", NOTE)
        self.assertIn("TERMINATE", NOTE)
        self.assertIn("does not replace", NOTE)
        self.assertIn("PEER_OUTCOME_UNCONFIRMED", NOTE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
