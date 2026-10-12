from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "reference"
sys.path.insert(0, str(REFERENCE))

from distributed_bundle_commit import (  # noqa: E402
    DistributedDecisionLog,
    certificate_digest,
)
from profile_lifecycle import LifecycleError  # noqa: E402


class DistributedCommitConformanceTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="rdinp-dc-conformance-", suffix=".sqlite", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.log = DistributedDecisionLog(self.path)
        self.now = datetime(2026, 9, 10, 8, 0, tzinfo=timezone.utc)
        self.decision_by = self.now + timedelta(milliseconds=100)
        self.guard = self.now + timedelta(milliseconds=200)
        self.participants = ["agent-a", "agent-b"]
        identity = self.log.create_transaction(
            transaction_id="tx", bundle_digest="b" * 64,
            participants=self.participants, coordinator_epoch=1,
            decision_by=self.decision_by, terminal_guard=self.guard,
        )
        self.participant_digest = identity["participantSetDigest"]

    def tearDown(self):
        self.log.close()
        try:
            self.path.unlink()
        except OSError:
            pass

    def test_openapi_exposes_vote_and_decision_contracts(self):
        text = (ROOT / "openapi.yaml").read_text(encoding="utf-8")
        for fragment in (
            "operationId: submitDistributedPrepareVote",
            "operationId: queryOrRecoverDistributedDecision",
            "$ref: './prepare-vote.schema.json'",
            "$ref: './prepare-vote-receipt.schema.json'",
            "$ref: './decision-query.schema.json'",
            "$ref: './decision-certificate.schema.json'",
            "'425':",
        ):
            self.assertIn(fragment, text)

    def test_schemas_pin_message_types_and_signature_scopes(self):
        expectations = {
            "prepare-vote.schema.json": ("PREPARE_VOTE", "RDINP-PREPARE-VOTE-V0.4-DRAFT"),
            "decision-query.schema.json": ("DECISION_QUERY", "RDINP-DECISION-QUERY-V0.4-DRAFT"),
            "decision-certificate.schema.json": ("DECISION_CERTIFICATE", "RDINP-DISTRIBUTED-DECISION-V0.4-DRAFT"),
        }
        for name, (message_type, scope) in expectations.items():
            schema = json.loads((ROOT / name).read_text(encoding="utf-8"))
            self.assertEqual(message_type, schema["properties"]["messageType"]["const"])
            signature = schema["$defs"]["signature"] if "$defs" in schema else schema["properties"]["signature"]
            self.assertEqual(scope, signature["properties"]["scope"]["const"])

    def test_commit_certificate_is_self_consistent_and_replay_stable(self):
        for index, participant in enumerate(self.participants):
            self.log.record_vote("tx", participant_id=participant, vote="PREPARED", prepare_digest=f"{index + 1:064x}", now=self.now)
        certificate = self.log.decide("tx", now=self.now + timedelta(milliseconds=1))
        replay = self.log.recover("tx", now=self.decision_by)
        self.assertEqual("COMMIT", certificate["decision"])
        self.assertEqual(certificate_digest(certificate), certificate["certificateDigest"])
        self.assertEqual(certificate["decisionId"], replay["decisionId"])

    def test_exact_decision_by_is_abort_not_commit(self):
        for index, participant in enumerate(self.participants):
            self.log.record_vote("tx", participant_id=participant, vote="PREPARED", prepare_digest=f"{index + 1:064x}", now=self.now)
        certificate = self.log.decide("tx", now=self.decision_by)
        self.assertEqual("ABORT", certificate["decision"])
        self.assertEqual("DECISION_CUTOFF_REACHED", certificate["reasonCode"])

    def test_participant_cannot_change_durable_vote(self):
        self.log.record_vote("tx", participant_id="agent-a", vote="PREPARED", prepare_digest="1" * 64, now=self.now)
        with self.assertRaises(LifecycleError) as raised:
            self.log.record_vote("tx", participant_id="agent-a", vote="NO", prepare_digest="2" * 64, now=self.now)
        self.assertEqual("DISTRIBUTED_DECISION_CONFLICT", raised.exception.code)

    def test_unpinned_participant_vote_is_rejected(self):
        with self.assertRaises(LifecycleError) as raised:
            self.log.record_vote("tx", participant_id="agent-c", vote="PREPARED", prepare_digest="3" * 64, now=self.now)
        self.assertEqual("PARTICIPANT_SET_MISMATCH", raised.exception.code)

    def test_unauthenticated_vote_is_rejected_before_state_change(self):
        with self.assertRaises(LifecycleError) as raised:
            self.log.record_vote("tx", participant_id="agent-a", vote="PREPARED", prepare_digest="1" * 64, now=self.now, authenticated=False)
        self.assertEqual("AUTHENTICATION_FAILED", raised.exception.code)
        self.assertEqual([], self.log.snapshot()["votes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
