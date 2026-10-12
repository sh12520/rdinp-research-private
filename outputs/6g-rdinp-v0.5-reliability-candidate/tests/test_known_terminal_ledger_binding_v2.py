"""Causal-order negatives over mutable local ledger evidence."""

from jcs_integer_profile import MAX_SAFE
from known_terminal_ledger_binding_v2 import audit_known_terminal_ledger_binding
from tests import test_known_terminal_ledger_binding as v1_fixtures


class KnownTerminalLedgerBindingV2Tests(v1_fixtures.KnownTerminalLedgerBindingTests):
    # The inherited v1 cases also exercise compatibility of the v2 auditor.
    def check(self, candidate, trace, pairs):
        from tests.test_negotiation_message_pair import PLAN_RAW, encode
        return audit_known_terminal_ledger_binding(PLAN_RAW, encode(trace), pairs, candidate)

    def test_effect_order_rejects_commit_before_reservation_sequence(self):
        candidate, trace, pairs = self.build()
        reserve_seq = candidate.db.execute(
            "SELECT seq FROM audit WHERE event='RESERVATION_CREATED'").fetchone()[0]
        commit_seq = candidate.db.execute(
            "SELECT seq FROM audit WHERE event='COMMIT_APPLIED'").fetchone()[0]
        candidate.db.execute("UPDATE audit SET seq=? WHERE event='RESERVATION_CREATED'",
                             (commit_seq + 1,))
        candidate.db.execute("UPDATE audit SET seq=? WHERE event='COMMIT_APPLIED'",
                             (reserve_seq,))
        candidate.db.execute("UPDATE audit SET seq=? WHERE event='RESERVATION_CREATED'",
                             (commit_seq,))
        self.assertFalse(self.check(candidate, trace, pairs)["valid"])

    def test_effect_order_rejects_server_timestamp_regression(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("UPDATE audit SET at_ns=999999999 WHERE event='COMMIT_APPLIED'")
        self.assertFalse(self.check(candidate, trace, pairs)["valid"])

    def test_effect_order_rejects_negative_server_timestamp(self):
        candidate, trace, pairs = self.build(True)
        candidate.db.execute("UPDATE audit SET at_ns=-1 WHERE event='RESOURCE_REJECTED'")
        self.assertFalse(self.check(candidate, trace, pairs)["valid"])

    def test_effect_order_rejects_unsafe_server_timestamp(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("UPDATE audit SET at_ns=? WHERE event='COMMIT_APPLIED'",
                             (MAX_SAFE + 1,))
        self.assertFalse(self.check(candidate, trace, pairs)["valid"])

    def test_effect_order_rejects_fractional_server_timestamp(self):
        candidate, trace, pairs = self.build()
        candidate.db.execute("UPDATE audit SET at_ns=1000000000.5 WHERE event='COMMIT_APPLIED'")
        self.assertFalse(self.check(candidate, trace, pairs)["valid"])

    def test_audit_timestamp_after_lease_cannot_qualify_effect_deadline(self):
        candidate, trace, pairs = self.build()
        lease = candidate.db.execute("SELECT lease_until_ns FROM negotiations").fetchone()[0]
        candidate.db.execute("UPDATE audit SET at_ns=? WHERE event='COMMIT_APPLIED'", (lease,))
        result = self.check(candidate, trace, pairs)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["localEffectOrderConsistent"])
        self.assertFalse(result["serverClockQualified"])
        self.assertFalse(result["traceToServerTimeBridgeVerified"])
        self.assertFalse(result["eventTimestampIsEffectLinearization"])
        self.assertFalse(result["fullProtocolQualified"])
