"""Local multi-agent resource safety tests; not cross-host qualification."""

import datetime
import base64
import hashlib
import itertools
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from resource_ledger import ResourceLedger
from jcs_integer_profile import MAX_SAFE
from security.verify_jws_es256 import stable_digest
from tests.test_negotiation_message_schema import message


PROFILE = "a" * 64
PLAN = "c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb"
PLAN_RAW = (Path(__file__).resolve().parents[1] / "examples" /
            "b2-four-phase-shared-clock-candidate.json").read_bytes()
WALL = datetime.datetime(2026, 9, 24, 0, 0, 0)


class FakeClock:
    def __init__(self):
        self.ns = 1000000000

    def __call__(self):
        return self.ns

    def advance_ms(self, milliseconds):
        self.ns += milliseconds * 1000000


class JumpAfterReadClock(FakeClock):
    def __init__(self):
        super().__init__()
        self.jump_after_next_read_ns = 0

    def __call__(self):
        value = self.ns
        if self.jump_after_next_read_ns:
            self.ns += self.jump_after_next_read_ns
            self.jump_after_next_read_ns = 0
        return value


def intent(agent="agent-a", neg="neg-a", epoch=1, cpu=500, bw=1000,
           phase="INTENT_INITIAL"):
    item = message("INTENT_REQUEST", phase)
    item["negotiationId"] = neg
    item["intentId"] = "intent-" + neg
    item["requestId"] = "request-" + neg
    item["operationId"] = "operation-" + neg
    item["sender"]["agentId"] = agent
    item["recipient"]["agentId"] = "agent-server"
    item["body"]["observedResourceEpoch"] = epoch
    item["body"]["requestedResources"] = {"cpuMilli": cpu, "bandwidthKbps": bw}
    item["messageId"] = str(uuid.uuid5(uuid.NAMESPACE_URL, neg + "/" + phase))
    item["signature"]["nonce"] = neg + "-" + phase
    return item


def commit(source, offer, phase="COMMIT_INITIAL"):
    item = message("COMMIT_REQUEST", phase)
    item["negotiationId"] = source["negotiationId"]
    item["intentId"] = source["intentId"]
    item["requestId"] = "commit-request-" + source["negotiationId"]
    item["operationId"] = "commit-operation-" + source["negotiationId"]
    item["sender"]["agentId"] = source["sender"]["agentId"]
    item["recipient"]["agentId"] = "agent-server"
    item["body"] = {"reservationId": offer["reservationId"],
                    "resourceEpoch": offer["resourceEpoch"],
                    "fencingToken": offer["fencingToken"],
                    "decisionDigest": offer["decisionDigest"]}
    item["messageId"] = str(uuid.uuid5(uuid.NAMESPACE_URL,
                                        source["negotiationId"] + "/" + phase))
    item["signature"]["nonce"] = source["negotiationId"] + "-" + phase
    return item


def ledger(path, clock, cpu=1000, bw=2000, boot_id="synthetic-boot-1"):
    return ResourceLedger(path, cpu, bw, PROFILE, PLAN_RAW, "agent-server",
                          clock=clock, wall_clock=lambda: WALL, boot_id=boot_id)


class ResourceLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "resource.sqlite"
        self.clock = FakeClock()

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_ms_plan_cannot_overflow_server_ns_lease_deadline(self):
        plan = json.loads(PLAN_RAW)
        plan["resourceLeaseMs"] = MAX_SAFE - 51
        plan["resourceReleaseDeadlineMs"] = MAX_SAFE - 1
        raw = json.dumps(plan, separators=(",", ":")).encode("utf-8")
        candidate = ResourceLedger(
            self.path, 1000, 2000, PROFILE, raw, "agent-server",
            clock=self.clock, wall_clock=lambda: WALL, boot_id="synthetic-boot-1")
        request = intent()
        request["phasePlanSha256"] = hashlib.sha256(raw).hexdigest()
        try:
            with self.assertRaisesRegex(ValueError, "lease deadline exceeds safe nanosecond range"):
                candidate.handle_intent(request, "agent-a")
            self.assertEqual([], candidate.snapshot()["negotiations"])
            self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0},
                             candidate.snapshot()["used"])
        finally:
            candidate.close()

    def test_clock_boundary_rejects_lease_overflow_and_invalid_clock(self):
        candidate = ledger(self.path, self.clock)
        try:
            self.clock.ns = MAX_SAFE - 2100 * 1000000 + 1
            with self.assertRaisesRegex(ValueError, "lease deadline exceeds safe nanosecond range"):
                candidate.handle_intent(intent(), "agent-a")
            self.clock.ns = MAX_SAFE + 1
            with self.assertRaisesRegex(ValueError, "server monotonic clock outside safe"):
                candidate.expire_due()
            with self.assertRaisesRegex(ValueError, "server monotonic clock outside safe"):
                candidate.handle_intent(intent(), "agent-a")
            self.assertEqual([], candidate.snapshot()["negotiations"])
        finally:
            candidate.close()

    def test_wall_clock_expiry_overflow_is_structured_failure(self):
        candidate = ResourceLedger(
            self.path, 1000, 2000, PROFILE, PLAN_RAW, "agent-server",
            clock=self.clock,
            wall_clock=lambda: datetime.datetime(9999, 12, 31, 23, 59, 59),
            boot_id="synthetic-boot-1")
        try:
            with self.assertRaisesRegex(ValueError, "wall-clock lease expiry unavailable"):
                candidate.handle_intent(intent(), "agent-a")
            self.assertEqual([], candidate.snapshot()["negotiations"])
        finally:
            candidate.close()

    def test_two_agents_concurrent_admission_never_overbooks(self):
        initial = ledger(self.path, self.clock, cpu=500, bw=1000)
        initial.close()
        barrier = threading.Barrier(2)

        def worker(agent, neg):
            local = ledger(self.path, self.clock, cpu=500, bw=1000)
            try:
                barrier.wait(timeout=5)
                return local.handle_intent(intent(agent, neg), agent)
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda args: worker(*args),
                                    [("agent-a", "neg-a"), ("agent-b", "neg-b")]))
        self.assertEqual(["RESOURCE_OFFER", "RESOURCE_REJECTED"],
                         sorted(result["status"] for result in results))
        reopened = ledger(self.path, self.clock, cpu=500, bw=1000)
        try:
            self.assertEqual({"cpuMilli": 500, "bandwidthKbps": 1000}, reopened.snapshot()["used"])
            self.assertEqual(1, sum(e["event"] == "RESERVATION_CREATED" for e in reopened.audit()))
            self.assertEqual("ok", reopened.integrity_check())
            self.assertTrue(reopened.inspect_invariants()["valid"])
        finally:
            reopened.close()

    def test_all_two_agent_intent_commit_and_expiry_orders_preserve_capacity(self):
        events = ("I_A", "I_B", "C_A", "C_B", "X")
        legal = [order for order in itertools.permutations(events)
                 if order.index("I_A") < order.index("C_A") and
                    order.index("I_B") < order.index("C_B")]
        self.assertEqual(30, len(legal))
        for index, order in enumerate(legal):
            with self.subTest(order=order), tempfile.TemporaryDirectory() as directory:
                clock = FakeClock()
                instance = ledger(Path(directory) / "resource.sqlite", clock,
                                  cpu=500, bw=1000)
                requests = {"A": intent("agent-a", "neg-a"),
                            "B": intent("agent-b", "neg-b")}
                decisions = {}
                try:
                    for event in order:
                        if event == "X":
                            clock.advance_ms(2100)
                            instance.expire_due()
                        elif event.startswith("I_"):
                            label = event[-1]
                            decisions[label] = instance.handle_intent(
                                requests[label], requests[label]["sender"]["agentId"])
                        else:
                            label = event[-1]
                            decision = decisions[label]
                            if decision["status"] == "RESOURCE_OFFER":
                                outcome = instance.handle_commit(
                                    commit(requests[label], decision),
                                    requests[label]["sender"]["agentId"])
                                self.assertIn(outcome["status"],
                                              ("RESOURCE_COMMITTED", "COMMIT_NOT_APPLIED"))
                        snapshot = instance.snapshot()
                        self.assertLessEqual(snapshot["used"]["cpuMilli"], 500)
                        self.assertLessEqual(snapshot["used"]["bandwidthKbps"], 1000)
                        self.assertTrue(instance.inspect_invariants()["valid"],
                                        "order %d: %r" % (index, order))
                    self.assertLessEqual(sum(e["event"] == "COMMIT_APPLIED"
                                             for e in instance.audit()), 1)
                finally:
                    instance.close()

    def test_replay_and_restart_preserve_decision_and_commit_once(self):
        first = ledger(self.path, self.clock)
        request = intent()
        offer = first.handle_intent(request, "agent-a")
        self.assertEqual(offer["decisionDigest"], stable_digest({
            **first._response_base(request, "INTENT_DECISION"), "body": offer}))
        first.close()  # simulate lost response after durable decision
        second = ledger(self.path, self.clock)
        replay = intent(phase="INTENT_REPLAY")
        replay["messageAttempt"] = 9
        self.assertEqual(offer, second.handle_intent(replay, "agent-a"))
        commit_request = commit(request, offer)
        receipt = second.handle_commit(commit_request, "agent-a")
        self.assertEqual(receipt["receiptDigest"], stable_digest({
            **second._response_base(commit_request, "COMMIT_RECEIPT"), "body": receipt}))
        second.close()  # simulate lost receipt after durable commit
        third = ledger(self.path, self.clock)
        try:
            self.assertEqual(receipt, third.handle_commit(commit(request, offer, "COMMIT_REPLAY"), "agent-a"))
            self.assertEqual("CONFIRMED", third.snapshot()["negotiations"][0]["status"])
            self.assertEqual(1, sum(e["event"] == "RESERVATION_CREATED" for e in third.audit()))
            self.assertEqual(1, sum(e["event"] == "COMMIT_APPLIED" for e in third.audit()))
            self.assertEqual("ok", third.integrity_check())
            self.assertTrue(third.inspect_invariants()["valid"])
        finally:
            third.close()

    def test_epoch_reduction_blocks_new_admission_but_protects_existing_reservation(self):
        instance = ledger(self.path, self.clock)
        try:
            original = intent()
            offer = instance.handle_intent(original, "agent-a")
            self.assertEqual(2, instance.update_admission_capacity(0, 0))
            self.assertEqual({"cpuMilli": 500, "bandwidthKbps": 1000}, instance.snapshot()["used"])
            stale = instance.handle_intent(intent("agent-b", "neg-b", epoch=1), "agent-b")
            self.assertEqual("RESOURCE_EPOCH_CHANGED", stale["reason"])
            infeasible = instance.handle_intent(intent("agent-c", "neg-c", epoch=2), "agent-c")
            self.assertEqual("RESOURCE_INFEASIBLE", infeasible["reason"])
            receipt = instance.handle_commit(commit(original, offer), "agent-a")
            self.assertEqual(1, receipt["acceptedResourceEpoch"])
            self.assertEqual(2, receipt["currentResourceEpoch"])
            self.assertEqual({"cpuMilli": 500, "bandwidthKbps": 1000}, instance.snapshot()["used"])
        finally:
            instance.close()

    def test_server_local_lease_expires_once_and_never_resurrects(self):
        instance = ledger(self.path, self.clock, cpu=500, bw=1000)
        try:
            request = intent()
            offer = instance.handle_intent(request, "agent-a")
            self.clock.advance_ms(2100)
            self.assertEqual(1, instance.expire_due())
            self.assertEqual(0, instance.expire_due())
            self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0}, instance.snapshot()["used"])
            with self.assertRaisesRegex(ValueError, "RESERVATION_EXPIRED"):
                instance.handle_intent(intent(phase="INTENT_REPLAY"), "agent-a")
            first_commit = commit(request, offer)
            denial = instance.handle_commit(first_commit, "agent-a")
            self.assertEqual("COMMIT_NOT_APPLIED", denial["status"])
            self.assertEqual("RESERVATION_EXPIRED", denial["reason"])
            self.assertIs(False, denial["commitApplied"])
            self.assertEqual(denial["receiptDigest"], stable_digest({
                **instance._response_base(first_commit, "COMMIT_RECEIPT"), "body": denial}))
            wrong_binding = commit(request, offer)
            wrong_binding["body"]["fencingToken"] += 1
            with self.assertRaisesRegex(ValueError, "COMMIT_BINDING_MISMATCH"):
                instance.handle_commit(wrong_binding, "agent-a")
            self.assertEqual(denial, instance.handle_commit(
                commit(request, offer, "COMMIT_REPLAY"), "agent-a"))
            conflicting = commit(request, offer)
            conflicting["operationId"] += "-conflict"
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                instance.handle_commit(conflicting, "agent-a")
            new_offer = instance.handle_intent(intent("agent-b", "neg-b"), "agent-b")
            self.assertEqual("RESOURCE_OFFER", new_offer["status"])
            self.assertEqual(1, sum(e["event"] == "RESERVATION_EXPIRED" for e in instance.audit()))
            self.assertEqual(1, sum(e["event"] == "COMMIT_NOT_APPLIED" for e in instance.audit()))
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED" for e in instance.audit()))
            self.assertTrue(instance.inspect_invariants()["valid"])
        finally:
            instance.close()

    def test_commit_rechecks_lease_after_initial_transaction_read(self):
        clock = JumpAfterReadClock()
        instance = ledger(self.path, clock)
        try:
            request = intent()
            offer = instance.handle_intent(request, "agent-a")
            lease_until = instance.snapshot()["negotiations"][0]["leaseUntilServerNs"]
            clock.ns = lease_until - 1
            clock.jump_after_next_read_ns = 2
            receipt = instance.handle_commit(commit(request, offer), "agent-a")
            self.assertEqual("COMMIT_NOT_APPLIED", receipt["status"])
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED" for e in instance.audit()))
            self.assertEqual({"cpuMilli": 0, "bandwidthKbps": 0}, instance.snapshot()["used"])
        finally:
            instance.close()

    def test_boot_change_expires_old_monotonic_reservations_but_preserves_commits(self):
        first = ledger(self.path, self.clock)
        committed_request = intent("agent-a", "neg-a")
        committed_offer = first.handle_intent(committed_request, "agent-a")
        first.handle_commit(commit(committed_request, committed_offer), "agent-a")
        pending_request = intent("agent-b", "neg-b")
        pending_offer = first.handle_intent(pending_request, "agent-b")
        first.close()
        rebooted = ledger(self.path, FakeClock(), boot_id="synthetic-boot-2")
        try:
            states = {item["negotiationId"]: item["status"] for item in
                      rebooted.snapshot()["negotiations"]}
            self.assertEqual({"neg-a": "CONFIRMED", "neg-b": "EXPIRED"}, states)
            self.assertEqual({"cpuMilli": 500, "bandwidthKbps": 1000},
                             rebooted.snapshot()["used"])
            self.assertEqual(2, rebooted.snapshot()["resourceEpoch"])
            self.assertEqual("RESOURCE_COMMITTED", rebooted.handle_commit(
                commit(committed_request, committed_offer, "COMMIT_REPLAY"), "agent-a")["status"])
            self.assertEqual("COMMIT_NOT_APPLIED", rebooted.handle_commit(
                commit(pending_request, pending_offer), "agent-b")["status"])
            stale = rebooted.handle_intent(intent("agent-c", "neg-c", epoch=1), "agent-c")
            self.assertEqual("RESOURCE_EPOCH_CHANGED", stale["reason"])
            fresh = rebooted.handle_intent(intent("agent-d", "neg-d", epoch=2), "agent-d")
            self.assertEqual("RESOURCE_OFFER", fresh["status"])
            self.assertEqual(1, sum(e["event"] == "RESERVATION_EXPIRED_ON_BOOT_CHANGE"
                                    for e in rebooted.audit()))
            self.assertTrue(rebooted.inspect_invariants()["valid"])
        finally:
            rebooted.close()

    def test_missing_trusted_boot_identity_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid profile"):
            ResourceLedger(self.path, 1000, 2000, PROFILE, PLAN_RAW,
                           "agent-server", clock=self.clock)
        self.assertFalse(self.path.exists())

    def test_legacy_database_is_not_implicitly_migrated(self):
        old = sqlite3.connect(str(self.path))
        old.execute("CREATE TABLE metadata (id INTEGER PRIMARY KEY, epoch INTEGER NOT NULL)")
        old.execute("INSERT INTO metadata VALUES (1, 1)")
        old.commit()
        old.close()
        with self.assertRaisesRegex(ValueError, "legacy ledger lacks boot identity"):
            ledger(self.path, self.clock)
        check = sqlite3.connect(str(self.path))
        try:
            self.assertEqual([("metadata",)], check.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall())
            self.assertEqual((1, 1), check.execute("SELECT id,epoch FROM metadata").fetchone())
        finally:
            check.close()

    def test_release_deadline_violation_is_detected_not_falsely_qualified(self):
        instance = ledger(self.path, self.clock)
        try:
            instance.handle_intent(intent(), "agent-a")
            self.clock.advance_ms(2151)  # lease=2100, release budget=50
            result = instance.inspect_invariants()
            self.assertFalse(result["valid"])
            self.assertEqual(["neg-a"], result["leaseReleaseOverdue"])
            self.assertFalse(result["hostTimingQualified"])
            self.assertEqual(1, instance.expire_due())
            self.assertTrue(instance.inspect_invariants()["valid"])
        finally:
            instance.close()

    def test_plan_bytes_pinned_on_restart_and_wall_clock_jump_not_safety_clock(self):
        instance = ledger(self.path, self.clock)
        request = intent()
        offer = instance.handle_intent(request, "agent-a")
        instance.wall_clock = lambda: WALL - datetime.timedelta(days=1)
        self.clock.advance_ms(100)
        self.assertEqual("RESOURCE_COMMITTED",
                         instance.handle_commit(commit(request, offer), "agent-a")["status"])
        instance.close()
        changed = json.loads(PLAN_RAW)
        changed["resourceLeaseMs"] = 2200
        changed["resourceReleaseDeadlineMs"] = 2250
        changed_raw = json.dumps(changed).encode("utf-8")
        with self.assertRaises(ValueError):
            ResourceLedger(self.path, 1000, 2000, PROFILE, changed_raw,
                           "agent-server", clock=self.clock)
        with self.assertRaisesRegex(ValueError, "invalid source phase plan"):
            ResourceLedger(self.path, 1000, 2000, PROFILE, b"{}",
                           "agent-server", clock=self.clock)

    def test_conflict_wrong_principal_and_commit_binding_fail_closed(self):
        instance = ledger(self.path, self.clock)
        try:
            request = intent()
            with self.assertRaisesRegex(ValueError, "identity"):
                instance.handle_intent(request, "agent-impostor")
            self.assertEqual([], instance.snapshot()["negotiations"])
            offer = instance.handle_intent(request, "agent-a")
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                instance.handle_intent(intent(cpu=501), "agent-a")
            wrong = commit(request, offer)
            wrong["body"]["fencingToken"] += 1
            with self.assertRaisesRegex(ValueError, "COMMIT_BINDING_MISMATCH"):
                instance.handle_commit(wrong, "agent-a")
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED" for e in instance.audit()))
            receipt = instance.handle_commit(commit(request, offer), "agent-a")
            self.assertEqual("RESOURCE_COMMITTED", receipt["status"])
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                instance.handle_commit(wrong, "agent-a")
            self.assertEqual(1, sum(e["event"] == "COMMIT_APPLIED" for e in instance.audit()))
        finally:
            instance.close()

    def test_request_attempt_identity_is_durable_across_reopen(self):
        first = ledger(self.path, self.clock)
        request = intent()
        offer = first.handle_intent(request, "agent-a")
        first.close()
        reopened = ledger(self.path, self.clock)
        try:
            self.assertEqual(offer, reopened.handle_intent(intent(), "agent-a"))
            changed_same_attempt = intent()
            changed_same_attempt["signature"]["nonce"] = "new-signed-object-nonce"
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                reopened.handle_intent(changed_same_attempt, "agent-a")

            retry = intent()
            retry["messageAttempt"] = 2
            retry["messageId"] = str(uuid.uuid5(uuid.NAMESPACE_URL, "neg-a/INTENT_INITIAL/2"))
            retry["signature"]["nonce"] = "neg-a-INTENT_INITIAL-2"
            self.assertEqual(offer, reopened.handle_intent(retry, "agent-a"))
            reused_nonce = intent()
            reused_nonce["messageAttempt"] = 3
            reused_nonce["messageId"] = str(uuid.uuid5(uuid.NAMESPACE_URL, "neg-a/INTENT_INITIAL/3"))
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                reopened.handle_intent(reused_nonce, "agent-a")

            original_commit = commit(request, offer)
            receipt = reopened.handle_commit(original_commit, "agent-a")
            self.assertEqual(receipt, reopened.handle_commit(commit(request, offer), "agent-a"))
            changed_commit_attempt = commit(request, offer)
            changed_commit_attempt["messageId"] = str(uuid.uuid5(
                uuid.NAMESPACE_URL, "neg-a/COMMIT_INITIAL/changed"))
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                reopened.handle_commit(changed_commit_attempt, "agent-a")
            self.assertEqual(1, sum(e["event"] == "RESERVATION_CREATED"
                                    for e in reopened.audit()))
            self.assertEqual(1, sum(e["event"] == "COMMIT_APPLIED"
                                    for e in reopened.audit()))
        finally:
            reopened.close()

    def test_new_reservation_rolls_back_if_attempt_identity_insert_conflicts(self):
        instance = ledger(self.path, self.clock)
        try:
            first = intent("agent-a", "neg-a")
            instance.handle_intent(first, "agent-a")
            conflicting = intent("agent-b", "neg-b")
            conflicting["messageId"] = first["messageId"]
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                instance.handle_intent(conflicting, "agent-b")
            self.assertEqual(["neg-a"], [row["negotiationId"] for row in
                                          instance.snapshot()["negotiations"]])
            self.assertEqual({"cpuMilli": 500, "bandwidthKbps": 1000},
                             instance.snapshot()["used"])
            self.assertEqual(1, sum(event["event"] == "RESERVATION_CREATED"
                                    for event in instance.audit()))
            self.assertEqual("RESOURCE_OFFER",
                             instance.handle_intent(intent("agent-b", "neg-b"),
                                                    "agent-b")["status"])
            self.assertTrue(instance.inspect_invariants()["valid"])
        finally:
            instance.close()

    def test_first_commit_rolls_back_if_attempt_nonce_conflicts(self):
        instance = ledger(self.path, self.clock)
        try:
            source = intent()
            offer = instance.handle_intent(source, "agent-a")
            conflicting = commit(source, offer)
            conflicting["signature"]["nonce"] = source["signature"]["nonce"]
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_CONFLICT"):
                instance.handle_commit(conflicting, "agent-a")
            self.assertEqual("RESERVED", instance.snapshot()["negotiations"][0]["status"])
            self.assertEqual(0, sum(event["event"] == "COMMIT_APPLIED"
                                    for event in instance.audit()))
            self.assertEqual("RESOURCE_COMMITTED",
                             instance.handle_commit(commit(source, offer),
                                                    "agent-a")["status"])
            self.assertEqual(1, sum(event["event"] == "COMMIT_APPLIED"
                                    for event in instance.audit()))
            self.assertTrue(instance.inspect_invariants()["valid"])
        finally:
            instance.close()

    def test_every_arrived_four_phase_attempt_returns_stable_response_body(self):
        instance = ledger(self.path, self.clock)
        source = intent()
        offer = None
        receipt = None
        try:
            for phase in ("INTENT_INITIAL", "INTENT_REPLAY"):
                for attempt in range(1, 10):
                    request = intent(phase=phase)
                    request["messageAttempt"] = attempt
                    request["messageId"] = str(uuid.uuid5(
                        uuid.NAMESPACE_URL, "neg-a/%s/%d" % (phase, attempt)))
                    request["signature"]["nonce"] = "neg-a-%s-%d" % (phase, attempt)
                    request["signature"]["value"] = (
                        "eyJhbGciOiJFZERTQSJ9..c3ludGhldGlj-%s-%d" % (phase, attempt))
                    returned = instance.handle_intent(request, "agent-a")
                    if offer is None:
                        offer = returned
                    self.assertEqual(offer, returned)
            for phase in ("COMMIT_INITIAL", "COMMIT_REPLAY"):
                for attempt in range(1, 10):
                    request = commit(source, offer, phase=phase)
                    request["messageAttempt"] = attempt
                    request["messageId"] = str(uuid.uuid5(
                        uuid.NAMESPACE_URL, "neg-a/%s/%d" % (phase, attempt)))
                    request["signature"]["nonce"] = "neg-a-%s-%d" % (phase, attempt)
                    request["signature"]["value"] = (
                        "eyJhbGciOiJFZERTQSJ9..c3ludGhldGlj-%s-%d" % (phase, attempt))
                    returned = instance.handle_commit(request, "agent-a")
                    if receipt is None:
                        receipt = returned
                    self.assertEqual(receipt, returned)
            self.assertEqual("RESOURCE_COMMITTED", receipt["status"])
            self.assertEqual(1, sum(event["event"] == "RESERVATION_CREATED"
                                    for event in instance.audit()))
            self.assertEqual(1, sum(event["event"] == "COMMIT_APPLIED"
                                    for event in instance.audit()))
            self.assertTrue(instance.inspect_invariants()["valid"])
        finally:
            instance.close()

    def test_plan_attempt_limit_is_checked_before_resource_effects(self):
        instance = ledger(self.path, self.clock)
        try:
            late_intent = intent()
            late_intent["messageAttempt"] = 10  # wire Schema permits 289; this plan permits 9
            with self.assertRaisesRegex(ValueError, "message attempt exceeds frozen phase plan"):
                instance.handle_intent(late_intent, "agent-a")
            self.assertEqual([], instance.snapshot()["negotiations"])

            request = intent()
            offer = instance.handle_intent(request, "agent-a")
            late_commit = commit(request, offer)
            late_commit["messageAttempt"] = 10
            with self.assertRaisesRegex(ValueError, "message attempt exceeds frozen phase plan"):
                instance.handle_commit(late_commit, "agent-a")
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED"
                                    for e in instance.audit()))
            self.assertEqual("RESOURCE_COMMITTED",
                             instance.handle_commit(commit(request, offer), "agent-a")["status"])
        finally:
            instance.close()

    def test_unknown_and_rejected_commit_cannot_claim_authoritative_non_application(self):
        instance = ledger(self.path, self.clock, cpu=500, bw=1000)
        try:
            made_up = commit(intent(), {"reservationId": "res-unknown", "resourceEpoch": 1,
                                         "fencingToken": 1, "decisionDigest": "a" * 64})
            with self.assertRaisesRegex(ValueError, "UNKNOWN_RESERVATION"):
                instance.handle_commit(made_up, "agent-a")
            instance.handle_intent(intent(), "agent-a")
            rejection = instance.handle_intent(intent("agent-b", "neg-b", cpu=501), "agent-b")
            self.assertEqual("RESOURCE_REJECTED", rejection["status"])
            made_up = commit(intent("agent-b", "neg-b"), {"reservationId": "res-fake",
                "resourceEpoch": 1, "fencingToken": 1, "decisionDigest": rejection["decisionDigest"]})
            with self.assertRaisesRegex(ValueError, "NO_OFFER_FOR_COMMIT"):
                instance.handle_commit(made_up, "agent-b")
            self.assertEqual(0, sum(e["event"] == "COMMIT_NOT_APPLIED" for e in instance.audit()))
        finally:
            instance.close()

    def test_abrupt_process_exit_after_durable_decision_and_commit(self):
        root = Path(__file__).resolve().parents[1]
        first = ("import os,sys; from pathlib import Path; "
                 "from tests.test_resource_ledger import ledger,intent,FakeClock; "
                 "x=ledger(Path(sys.argv[1]),FakeClock()); "
                 "x.handle_intent(intent(),'agent-a'); os._exit(0)")
        subprocess.check_call([sys.executable, "-c", first, str(self.path)],
                              cwd=str(root), timeout=15)
        parent = ledger(self.path, self.clock)
        try:
            offer = parent.handle_intent(intent(phase="INTENT_REPLAY"), "agent-a")
            self.assertEqual(1, sum(e["event"] == "RESERVATION_CREATED" for e in parent.audit()))
        finally:
            parent.close()
        second = ("import os,sys; from pathlib import Path; "
                  "from tests.test_resource_ledger import ledger,intent,commit,FakeClock; "
                  "x=ledger(Path(sys.argv[1]),FakeClock()); "
                  "r=intent(); o=x.handle_intent(r,'agent-a'); "
                  "x.handle_commit(commit(r,o),'agent-a'); os._exit(0)")
        subprocess.check_call([sys.executable, "-c", second, str(self.path)],
                              cwd=str(root), timeout=15)
        reopened = ledger(self.path, self.clock)
        try:
            receipt = reopened.handle_commit(commit(intent(), offer, "COMMIT_REPLAY"), "agent-a")
            self.assertEqual("RESOURCE_COMMITTED", receipt["status"])
            self.assertEqual(1, sum(e["event"] == "RESERVATION_CREATED" for e in reopened.audit()))
            self.assertEqual(1, sum(e["event"] == "COMMIT_APPLIED" for e in reopened.audit()))
            self.assertEqual("ok", reopened.integrity_check())
        finally:
            reopened.close()

    def test_abrupt_process_exit_after_durable_non_application(self):
        root = Path(__file__).resolve().parents[1]
        script = ("import os,sys; from pathlib import Path; "
                  "from tests.test_resource_ledger import ledger,intent,commit,FakeClock; "
                  "c=FakeClock(); x=ledger(Path(sys.argv[1]),c); "
                  "r=intent(); o=x.handle_intent(r,'agent-a'); "
                  "c.advance_ms(2100); x.handle_commit(commit(r,o),'agent-a'); os._exit(0)")
        subprocess.check_call([sys.executable, "-c", script, str(self.path)],
                              cwd=str(root), timeout=15)
        reopened = ledger(self.path, self.clock)
        try:
            offer = next(json.loads(row[0]) for row in reopened.db.execute(
                "SELECT decision_body FROM negotiations WHERE neg_id='neg-a'"))
            request = commit(intent(), offer, "COMMIT_REPLAY")
            receipt = reopened.handle_commit(request, "agent-a")
            self.assertEqual("COMMIT_NOT_APPLIED", receipt["status"])
            self.assertEqual(receipt["receiptDigest"], stable_digest({
                **reopened._response_base(request, "COMMIT_RECEIPT"), "body": receipt}))
            self.assertEqual(1, sum(e["event"] == "COMMIT_NOT_APPLIED" for e in reopened.audit()))
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED" for e in reopened.audit()))
            self.assertTrue(reopened.inspect_invariants()["valid"])
        finally:
            reopened.close()

    def test_corrupt_durable_replay_receipts_fail_closed(self):
        for expired in (False, True):
            with self.subTest(expired=expired):
                path = Path(self.temp.name) / ("expired.sqlite" if expired else "committed.sqlite")
                clock = FakeClock()
                instance = ledger(path, clock)
                request = intent()
                offer = instance.handle_intent(request, "agent-a")
                if expired:
                    clock.advance_ms(2100)
                receipt = instance.handle_commit(commit(request, offer), "agent-a")
                self.assertEqual("COMMIT_NOT_APPLIED" if expired else "RESOURCE_COMMITTED",
                                 receipt["status"])
                instance.close()
                reopened = ledger(path, clock)
                try:
                    mutated = dict(receipt)
                    mutated["receiptDigest"] = "0" * 64
                    with reopened._transaction():
                        reopened.db.execute("UPDATE negotiations SET receipt_body=? WHERE neg_id=?",
                                            (json.dumps(mutated), request["negotiationId"]))
                    with self.assertRaisesRegex(ValueError, "CORRUPT_DURABLE_RECEIPT"):
                        reopened.handle_commit(commit(request, offer, "COMMIT_REPLAY"), "agent-a")
                    audit = reopened.inspect_invariants()
                    self.assertFalse(audit["valid"])
                    self.assertFalse(audit["durableReceiptDigestsAudited"])
                    self.assertEqual(0 if expired else 1,
                        sum(e["event"] == "COMMIT_APPLIED" for e in reopened.audit()))
                finally:
                    reopened.close()

    def test_invariants_recompute_durable_receipt_digest_from_saved_context(self):
        instance = ledger(self.path, self.clock)
        request = intent()
        offer = instance.handle_intent(request, "agent-a")
        instance.handle_commit(commit(request, offer), "agent-a")
        instance.close()
        reopened = ledger(self.path, self.clock)
        try:
            audit = reopened.inspect_invariants()
            self.assertTrue(audit["valid"], audit["errors"])
            self.assertEqual(1, audit["durableReceiptCount"])
            self.assertTrue(audit["durableReceiptDigestsAudited"])
            with reopened._transaction():
                reopened.db.execute(
                    "UPDATE negotiations SET receipt_context=? WHERE neg_id=?",
                    ('{"operationId":"forged"}', request["negotiationId"]))
            audit = reopened.inspect_invariants()
            self.assertFalse(audit["valid"])
            self.assertFalse(audit["durableReceiptDigestsAudited"])
            self.assertIn("durable receipt context or digest audit failed: neg-a",
                          audit["errors"])
        finally:
            reopened.close()

    def test_corrupt_durable_intent_decisions_fail_closed_on_replay(self):
        for rejected in (False, True):
            with self.subTest(rejected=rejected):
                path = Path(self.temp.name) / ("reject-decision.sqlite" if rejected else
                                               "offer-decision.sqlite")
                instance = ledger(path, self.clock, cpu=500, bw=1000)
                request = intent(cpu=501 if rejected else 500)
                decision = instance.handle_intent(request, "agent-a")
                instance.close()
                reopened = ledger(path, self.clock, cpu=500, bw=1000)
                try:
                    mutated = dict(decision)
                    mutated["decisionDigest"] = "0" * 64
                    with reopened._transaction():
                        reopened.db.execute(
                            "UPDATE negotiations SET decision_body=? WHERE neg_id=?",
                            (json.dumps(mutated), request["negotiationId"]))
                    with self.assertRaisesRegex(ValueError, "CORRUPT_DURABLE_DECISION"):
                        reopened.handle_intent(intent(cpu=501 if rejected else 500,
                                                      phase="INTENT_REPLAY"), "agent-a")
                    self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED"
                                            for e in reopened.audit()))
                    self.assertEqual(1, len(reopened.snapshot()["negotiations"]))
                finally:
                    reopened.close()

    def test_commit_does_not_use_corrupt_persisted_offer_body(self):
        instance = ledger(self.path, self.clock)
        request = intent()
        offer = instance.handle_intent(request, "agent-a")
        instance.close()
        reopened = ledger(self.path, self.clock)
        try:
            mutated = dict(offer)
            mutated["status"] = "RESOURCE_REJECTED"
            with reopened._transaction():
                reopened.db.execute(
                    "UPDATE negotiations SET decision_body=? WHERE neg_id=?",
                    (json.dumps(mutated), request["negotiationId"]))
            with self.assertRaisesRegex(ValueError, "CORRUPT_DURABLE_DECISION"):
                reopened.handle_commit(commit(request, offer), "agent-a")
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED" for e in reopened.audit()))
            self.assertEqual("RESERVED", reopened.snapshot()["negotiations"][0]["status"])
        finally:
            reopened.close()

    def test_rehashed_persisted_offer_cannot_replace_original_decision(self):
        instance = ledger(self.path, self.clock)
        request = intent()
        offer = instance.handle_intent(request, "agent-a")
        instance.close()
        reopened = ledger(self.path, self.clock)
        try:
            mutated = dict(offer)
            mutated["reservationExpiresAt"] = "2099-01-01T00:00:00.000Z"
            response = {**reopened._response_base(request, "INTENT_DECISION"),
                        "body": mutated}
            mutated["decisionDigest"] = stable_digest(response)
            self.assertNotEqual(offer["decisionDigest"], mutated["decisionDigest"])
            with reopened._transaction():
                reopened.db.execute(
                    "UPDATE negotiations SET decision_body=? WHERE neg_id=?",
                    (json.dumps(mutated), request["negotiationId"]))
            with self.assertRaisesRegex(ValueError, "CORRUPT_DURABLE_DECISION"):
                reopened.handle_commit(commit(request, mutated), "agent-a")
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED"
                                    for e in reopened.audit()))
            self.assertEqual("RESERVED", reopened.snapshot()["negotiations"][0]["status"])
        finally:
            reopened.close()

    def test_persisted_original_decision_context_is_checked_before_commit(self):
        instance = ledger(self.path, self.clock)
        request = intent()
        offer = instance.handle_intent(request, "agent-a")
        instance.close()
        reopened = ledger(self.path, self.clock)
        try:
            with reopened._transaction():
                reopened.db.execute(
                    "UPDATE negotiations SET decision_context=? WHERE neg_id=?",
                    ('{"operationId":"forged"}', request["negotiationId"]))
            with self.assertRaisesRegex(ValueError, "CORRUPT_DURABLE_DECISION"):
                reopened.handle_commit(commit(request, offer), "agent-a")
            self.assertEqual(0, sum(e["event"] == "COMMIT_APPLIED"
                                    for e in reopened.audit()))
        finally:
            reopened.close()

    def test_legacy_decision_table_requires_explicit_migration(self):
        old = sqlite3.connect(str(self.path))
        try:
            old.execute("CREATE TABLE negotiations (neg_id TEXT PRIMARY KEY)")
            old.commit()
        finally:
            old.close()
        with self.assertRaisesRegex(ValueError,
                                    "legacy ledger lacks independent decision commitment"):
            ledger(self.path, self.clock)
        check = sqlite3.connect(str(self.path))
        try:
            columns = {row[1] for row in check.execute("PRAGMA table_info(negotiations)")}
            self.assertNotIn("decision_context", columns)
            self.assertNotIn("initial_decision_digest", columns)
        finally:
            check.close()

    def test_legacy_receipt_schema_requires_explicit_migration(self):
        old = sqlite3.connect(str(self.path))
        try:
            old.execute("CREATE TABLE negotiations (neg_id TEXT PRIMARY KEY, intent_id TEXT NOT NULL, initiator_id TEXT NOT NULL, intent_fingerprint TEXT NOT NULL, status TEXT NOT NULL, cpu INTEGER NOT NULL, bw INTEGER NOT NULL, reservation_id TEXT UNIQUE, fencing_token INTEGER, reserved_epoch INTEGER, lease_until_ns INTEGER, decision_body TEXT NOT NULL, commit_fingerprint TEXT, receipt_body TEXT, decision_context TEXT NOT NULL, initial_decision_digest TEXT NOT NULL)")
            old.commit()
        finally:
            old.close()
        with self.assertRaisesRegex(ValueError,
                                    "legacy ledger lacks durable receipt context; explicit migration required"):
            ledger(self.path, self.clock)
        check = sqlite3.connect(str(self.path))
        try:
            columns = {row[1] for row in check.execute("PRAGMA table_info(negotiations)")}
            self.assertNotIn("receipt_context", columns)
        finally:
            check.close()

    def test_legacy_attempt_history_requires_explicit_migration(self):
        instance = ledger(self.path, self.clock)
        instance.close()
        old = sqlite3.connect(str(self.path))
        try:
            old.execute("DROP TABLE request_attempts")
            old.commit()
        finally:
            old.close()
        with self.assertRaisesRegex(
                ValueError, "legacy ledger lacks durable request attempt history"):
            ledger(self.path, self.clock)
        check = sqlite3.connect(str(self.path))
        try:
            tables = {row[0] for row in check.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertNotIn("request_attempts", tables)
        finally:
            check.close()

    @unittest.skipIf(shutil.which("node") is None, "Node.js unavailable")
    def test_ledger_decision_and_receipt_digests_match_node_contract(self):
        instance = ledger(self.path, self.clock)
        module = Path(__file__).resolve().parents[1] / "security" / "digest_contract.js"
        script = ("const d=require(process.argv[1]);"
                  "const m=JSON.parse(Buffer.from(process.argv[2],'base64').toString('utf8'));"
                  "process.stdout.write(m.messageType==='INTENT_DECISION'"
                  "?d.computeDecisionDigest(m):d.computeReceiptDigest(m));")
        try:
            request = intent()
            offer = instance.handle_intent(request, "agent-a")
            commit_request = commit(request, offer)
            receipt = instance.handle_commit(commit_request, "agent-a")
            for response in ({**instance._response_base(request, "INTENT_DECISION"), "body": offer},
                             {**instance._response_base(commit_request, "COMMIT_RECEIPT"), "body": receipt}):
                encoded = base64.b64encode(json.dumps(response).encode("utf-8")).decode("ascii")
                node_digest = subprocess.check_output(
                    ["node", "-e", script, str(module), encoded], timeout=10).decode("ascii")
                field = "decisionDigest" if response["messageType"] == "INTENT_DECISION" else "receiptDigest"
                self.assertEqual(response["body"][field], node_digest)
        finally:
            instance.close()

    @unittest.skipIf(shutil.which("node") is None, "Node.js unavailable")
    def test_expired_non_application_digest_matches_node_contract(self):
        instance = ledger(self.path, self.clock)
        try:
            request = intent()
            offer = instance.handle_intent(request, "agent-a")
            self.clock.advance_ms(2100)
            commit_request = commit(request, offer)
            receipt = instance.handle_commit(commit_request, "agent-a")
            response = {**instance._response_base(commit_request, "COMMIT_RECEIPT"),
                        "body": receipt}
            module = Path(__file__).resolve().parents[1] / "security" / "digest_contract.js"
            script = ("const d=require(process.argv[1]);"
                      "const m=JSON.parse(Buffer.from(process.argv[2],'base64').toString('utf8'));"
                      "process.stdout.write(d.computeReceiptDigest(m));")
            encoded = base64.b64encode(json.dumps(response).encode("utf-8")).decode("ascii")
            digest = subprocess.check_output(["node", "-e", script, str(module), encoded],
                                             timeout=10).decode("ascii")
            self.assertEqual(receipt["receiptDigest"], digest)
        finally:
            instance.close()


if __name__ == "__main__":
    unittest.main()
