"""Atomic local read-view regression using interleaved SQLite connections."""

import sqlite3
from unittest.mock import patch

import known_terminal_ledger_binding_v2 as v2
import known_terminal_ledger_binding_v3 as v3
from tests import test_known_terminal_ledger_binding_v2 as v2_fixtures


class KnownTerminalLedgerBindingV3Tests(v2_fixtures.KnownTerminalLedgerBindingV2Tests):
    def check(self, candidate, trace, pairs):
        from tests.test_negotiation_message_pair import PLAN_RAW, encode
        return v3.audit_known_terminal_ledger_binding(PLAN_RAW, encode(trace), pairs, candidate)

    def test_writer_commit_does_not_mix_inflight_read_views(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("PRAGMA journal_mode=WAL")
        path = candidate.db.execute("PRAGMA database_list").fetchone()[2]
        original_v1 = v2.audit_v1
        writer = sqlite3.connect(path, isolation_level=None)
        self.addCleanup(writer.close)

        def commit_after_first_checks(*args):
            initial_result = original_v1(*args)
            self.assertTrue(initial_result["valid"], initial_result["errors"])
            writer.execute("DELETE FROM audit WHERE event='COMMIT_APPLIED'")
            return initial_result

        with patch.object(v2, "audit_v1", side_effect=commit_after_first_checks):
            result = self.check(candidate, trace, pairs)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["snapshotReadEstablished"])
        self.assertTrue(result["atomicSnapshotBindingVerified"])
        self.assertFalse(result["snapshotSourceAuthenticated"])
        # The source now contains the newer invalid version, independently of
        # the coherent earlier version that the inflight reader must retain.
        self.assertEqual(0, candidate.db.execute(
            "SELECT count(*) FROM audit WHERE event='COMMIT_APPLIED'").fetchone()[0])
        from tests.test_negotiation_message_pair import PLAN_RAW, encode
        self.assertFalse(v2.audit_known_terminal_ledger_binding(
            PLAN_RAW, encode(trace), pairs, candidate)["valid"])

    def test_source_transaction_is_preserved_and_not_read_as_committed(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("BEGIN IMMEDIATE")
        candidate.db.execute("DELETE FROM request_attempts")
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertFalse(result["snapshotReadEstablished"])
        self.assertTrue(candidate.db.in_transaction)
        candidate.db.rollback()
        self.assertTrue(self.check(candidate, trace, pairs)["valid"])

    def test_closed_source_connection_returns_structured_failure(self):
        candidate, trace, pairs = self.build()
        candidate.close()
        result = self.check(candidate, trace, pairs)
        self.assertFalse(result["valid"])
        self.assertFalse(result["atomicSnapshotBindingVerified"])

    def test_audit_keeps_source_connection_and_evidence_unchanged(self):
        candidate, trace, pairs = self.build()
        original_connection = candidate.db
        original_dump = list(candidate.db.iterdump())
        result = self.check(candidate, trace, pairs)
        self.assertTrue(result["valid"], result["errors"])
        self.assertIs(original_connection, candidate.db)
        self.assertFalse(candidate.db.in_transaction)
        self.assertEqual(original_dump, list(candidate.db.iterdump()))
