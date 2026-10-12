import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from group_wire import group_decision_digest, seal_message
from member_reply_journal import MemberReplyJournal
from member_model import GroupMemberModel
from test_member_reply_cache import (COORDINATOR, EPOCH, GROUP, INTENT,
                                     MEMBER, MEMBERS, PLAN, RESOURCES,
                                     request, raw)


def open_journal(path, **changes):
    binding = {
        "members": MEMBERS, "member_id": MEMBER,
        "coordinator_id": COORDINATOR, "group_id": GROUP,
        "intent_id": INTENT, "plan_sha256": PLAN,
        "resource_epoch": EPOCH,
        "requested_resources": RESOURCES,
        "terminal_deadline_ms": 1100,
    }
    binding.update(changes)
    return MemberReplyJournal(path, **binding)


def receive(journal, message, vote=None, observed_ms=10):
    return journal.receive(raw(message), authenticated_principal=COORDINATOR,
                           signature_verified=True, observed_ms=observed_ms,
                           choose_vote=vote)


def abort_request():
    message = request("GROUP_DECISION", 1)
    message["body"]["outcome"] = "ABORT"
    message["body"]["reason"] = "MEMBER_REJECTED"
    message["decisionDigest"] = group_decision_digest(message["body"])
    del message["messageDigest"]
    return seal_message(message)


class MemberReplyJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.temp.name) / "member-replies.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_vote_and_reply_survive_reopen_without_rechoosing(self):
        votes_chosen = []

        def choose_accept(_):
            votes_chosen.append("ACCEPT")
            return "ACCEPT"

        with open_journal(self.path) as journal:
            first = receive(journal, request(), choose_accept)
            self.assertEqual("ACCEPT", journal.inspect()["vote"])
            self.assertEqual(1, journal.inspect()["cachedAttempts"])
        with open_journal(self.path) as journal:
            replay = receive(journal, request(),
                             lambda _: self.fail("replay recomputed the vote"))
            self.assertEqual(first, replay)
            second = receive(journal, request(ordinal=2),
                             lambda _: self.fail("new attempt recomputed the vote"))
            self.assertEqual("ACCEPT", json.loads(second)["body"]["vote"])
            self.assertEqual(2, json.loads(second)["attemptOrdinal"])
            self.assertEqual(2, journal.inspect()["cachedAttempts"])
        self.assertEqual(["ACCEPT"], votes_chosen)

    def test_commit_ack_and_decision_survive_reopen(self):
        with open_journal(self.path) as journal:
            receive(journal, request(), lambda _: "ACCEPT")
            first = receive(journal, request("GROUP_DECISION", 1))
            digest = journal.inspect()["decisionDigest"]
            self.assertEqual(json.loads(first)["body"]["decisionDigest"], digest)
        with open_journal(self.path) as journal:
            self.assertEqual(first, receive(journal, request("GROUP_DECISION", 1)))
            second = receive(journal, request("GROUP_DECISION", 2))
            self.assertEqual(2, json.loads(second)["attemptOrdinal"])
            self.assertEqual(digest, json.loads(second)["body"]["decisionDigest"])
            self.assertEqual(3, journal.inspect()["cachedAttempts"])
            self.assertEqual(digest, journal.inspect()["decisionDigest"])

    def test_commit_without_own_durable_accept_does_not_create_ack(self):
        with open_journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "prior durable ACCEPT"):
                receive(journal, request("GROUP_DECISION", 1))
            self.assertEqual(0, journal.inspect()["cachedAttempts"])
            self.assertIsNone(journal.inspect()["decisionDigest"])

    def test_conflicting_claimed_authority_decision_after_reopen_latches_failure(self):
        with open_journal(self.path) as journal:
            receive(journal, request(), lambda _: "ACCEPT")
            receive(journal, request("GROUP_DECISION", 1))
            original_digest = journal.inspect()["decisionDigest"]
        conflict = request("GROUP_DECISION", 2)
        conflict["body"]["outcome"] = "ABORT"
        conflict["body"]["reason"] = "MEMBER_REJECTED"
        conflict["decisionDigest"] = group_decision_digest(conflict["body"])
        del conflict["messageDigest"]
        conflict = seal_message(conflict)
        with open_journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "logical request changed"):
                receive(journal, conflict)
            state = journal.inspect()
            self.assertTrue(state["failedClosed"])
            self.assertEqual("INTEGRITY_FAILURE", state["localState"])
            self.assertEqual(original_digest, state["decisionDigest"])
        with open_journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "already failed closed"):
                receive(journal, request("GROUP_DECISION", 1))

    def test_fault_before_commit_rolls_back_vote_and_reply_together(self):
        with open_journal(self.path) as journal:
            journal._before_commit = lambda: self.fail("injected pre-commit stop")
            with self.assertRaisesRegex(AssertionError, "injected pre-commit"):
                receive(journal, request(), lambda _: "ACCEPT")
            self.assertEqual({"vote": None, "decisionDigest": None,
                              "failedClosed": False, "cachedAttempts": 0,
                              "operationCount": 0, "localState": "PENDING",
                              "decisionObservedMs": None,
                              "lastObservedMs": None}, journal.inspect())
        with open_journal(self.path) as journal:
            reply = receive(journal, request(), lambda _: "REJECT")
            self.assertEqual("REJECT", json.loads(reply)["body"]["vote"])
            self.assertEqual(1, journal.inspect()["cachedAttempts"])

    def test_same_attempt_content_collision_latches_across_reopen(self):
        with open_journal(self.path) as journal:
            receive(journal, request(), lambda _: "ACCEPT")
        with open_journal(self.path) as journal:
            changed = request(resources={"cpuMilli": 401,
                                         "bandwidthKbps": 700})
            with self.assertRaisesRegex(ValueError, "same messageAttempt"):
                receive(journal, changed)
            self.assertTrue(journal.inspect()["failedClosed"])
            self.assertEqual(1, journal.inspect()["cachedAttempts"])
        with open_journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "already failed closed"):
                receive(journal, request())

    def test_reopen_with_different_binding_refuses_existing_outbox(self):
        with open_journal(self.path) as journal:
            receive(journal, request(), lambda _: "ACCEPT")
        with self.assertRaisesRegex(ValueError, "binding differs"):
            open_journal(self.path, plan_sha256="b" * 64)
        with open_journal(self.path) as journal:
            self.assertEqual(1, journal.inspect()["cachedAttempts"])

    def test_new_prepare_after_decision_is_rejected_but_old_reply_replays(self):
        with open_journal(self.path) as journal:
            original = receive(journal, request(), lambda _: "ACCEPT")
            receive(journal, request("GROUP_DECISION", 1))
            self.assertEqual(original, receive(journal, request()))
            with self.assertRaisesRegex(ValueError, "new PREPARE attempt"):
                receive(journal, request(ordinal=2))
            self.assertEqual(2, journal.inspect()["cachedAttempts"])

    def test_unverified_authority_cannot_create_durable_state(self):
        with open_journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "verified authority"):
                journal.receive(raw(request()),
                                authenticated_principal=COORDINATOR,
                                signature_verified=False,
                                observed_ms=10,
                                choose_vote=lambda _: "ACCEPT")
            self.assertEqual(0, journal.inspect()["cachedAttempts"])

    def test_timely_decision_remains_timely_after_reopen_and_late_replay(self):
        with open_journal(self.path) as journal:
            receive(journal, request(), lambda _: "ACCEPT", observed_ms=10)
            original_ack = receive(journal, request("GROUP_DECISION"),
                                   observed_ms=1025)
            self.assertEqual("TIMELY_COMMIT", journal.inspect()["localState"])
            self.assertEqual(1025, journal.inspect()["decisionObservedMs"])
        with open_journal(self.path) as journal:
            self.assertEqual("TIMELY_COMMIT", journal.expire_local_deadline(1200))
            replay = receive(journal, request("GROUP_DECISION"),
                             observed_ms=1201)
            self.assertEqual(original_ack, replay)
            self.assertEqual("TIMELY_COMMIT", journal.inspect()["localState"])
            self.assertEqual(1025, journal.inspect()["decisionObservedMs"])

    def test_late_commit_and_local_expiry_are_recovery_not_abort(self):
        for expire_first in (False, True):
            with self.subTest(expire_first=expire_first):
                path = self.path + ("-expired" if expire_first else "-direct")
                view = GroupMemberModel(MEMBER, GROUP, INTENT, MEMBERS,
                                        RESOURCES, EPOCH, PLAN, 1100)
                with open_journal(path) as journal:
                    receive(journal, request(), lambda _: "ACCEPT")
                    if expire_first:
                        self.assertEqual("RECOVERY_REQUIRED",
                                         journal.expire_local_deadline(1100))
                        self.assertEqual("RECOVERY_REQUIRED",
                                         view.expire_local_deadline(1100))
                        self.assertIsNone(journal.inspect()["decisionDigest"])
                    arrival = 1200 if expire_first else 1100
                    ack = receive(journal, request("GROUP_DECISION"),
                                  observed_ms=arrival)
                    self.assertEqual("GROUP_ACK", json.loads(ack)["messageType"])
                    self.assertEqual("RECOVERY_REQUIRED", journal.inspect()["localState"])
                    self.assertEqual(journal.inspect()["localState"],
                                     view.accept_verified_decision(
                                         request("GROUP_DECISION")["body"],
                                         journal.inspect()["decisionDigest"], arrival))
                with open_journal(path) as journal:
                    self.assertEqual("RECOVERY_REQUIRED", journal.inspect()["localState"])
                    self.assertEqual("COMMIT", json.loads(
                        journal.db.execute("SELECT decision_bytes FROM member_origin")
                        .fetchone()[0])["outcome"])

    def test_timely_abort_matches_existing_member_view(self):
        abort = abort_request()
        view = GroupMemberModel(MEMBER, GROUP, INTENT, MEMBERS, RESOURCES,
                                EPOCH, PLAN, 1100)
        with open_journal(self.path) as journal:
            ack = receive(journal, abort, observed_ms=1025)
            state = journal.inspect()
            self.assertEqual("TIMELY_ABORT", state["localState"])
            self.assertEqual(state["localState"], view.accept_verified_decision(
                abort["body"], abort["decisionDigest"], 1025))
            self.assertEqual(abort["decisionDigest"],
                             json.loads(ack)["body"]["decisionDigest"])

    def test_local_time_cannot_move_backwards_or_change_frozen_deadline(self):
        with open_journal(self.path) as journal:
            receive(journal, request(), lambda _: "ACCEPT", observed_ms=100)
            with self.assertRaisesRegex(ValueError, "moved backwards"):
                journal.expire_local_deadline(99)
            with self.assertRaisesRegex(ValueError, "moved backwards"):
                receive(journal, request(), observed_ms=99)
            self.assertEqual(100, journal.inspect()["lastObservedMs"])
        with self.assertRaisesRegex(ValueError, "binding differs"):
            open_journal(self.path, terminal_deadline_ms=1200)

    def test_late_prepare_cannot_create_vote_but_old_attempt_replays(self):
        with open_journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "new PREPARE after local terminal"):
                receive(journal, request(), lambda _: "ACCEPT", observed_ms=1100)
            self.assertEqual("RECOVERY_REQUIRED", journal.inspect()["localState"])
            self.assertIsNone(journal.inspect()["vote"])
            self.assertEqual(0, journal.inspect()["cachedAttempts"])
        with open_journal(self.path + "-replay") as journal:
            original = receive(journal, request(), lambda _: "ACCEPT",
                               observed_ms=10)
            self.assertEqual(original, receive(journal, request(),
                                               observed_ms=1100))
            self.assertEqual("RECOVERY_REQUIRED", journal.inspect()["localState"])
            with self.assertRaisesRegex(ValueError, "new PREPARE attempt"):
                receive(journal, request(ordinal=2), observed_ms=1101)

    def test_prior_outbox_schema_is_refused_without_migration(self):
        db = sqlite3.connect(self.path)
        try:
            db.execute("CREATE TABLE member_origin (id INTEGER PRIMARY KEY, "
                       "context_bytes BLOB, vote TEXT, decision_digest TEXT, "
                       "decision_bytes BLOB, failed_closed INTEGER)")
            db.commit()
        finally:
            db.close()
        original_bytes = Path(self.path).read_bytes()
        with self.assertRaisesRegex(ValueError, "prior member outbox schema"):
            open_journal(self.path)
        self.assertEqual(original_bytes, Path(self.path).read_bytes())
        db = sqlite3.connect(self.path)
        try:
            self.assertEqual([("member_origin",)], db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'").fetchall())
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
