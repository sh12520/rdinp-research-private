"""SQLite single-authority N-party journal model; candidate, not production.

All transitions use BEGIN IMMEDIATE. Caller-supplied identities/votes must be
authenticated before entering this model. It checks local atomicity, durable
replay and resource conservation; it does not qualify storage, clocks, crypto,
crash consistency on target filesystems, or a network implementation.
"""

from contextlib import contextmanager
import hashlib
import json
import re
import sqlite3

from group_model import DECISION_DOMAIN, ID, _canonical_jcs, member_set_digest
from group_wire import message_digest, resource_vector_digest
from jcs_integer_profile import CANONICALIZATION_ID


MAX_SAFE = 9007199254740991
HEX = re.compile(r"[0-9a-f]{64}\Z")


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _vector(value, positive=False):
    return (isinstance(value, dict) and set(value) == {"cpuMilli", "bandwidthKbps"} and
            all(type(item) is int and (1 if positive else 0) <= item <= MAX_SAFE
                for item in value.values()))


class GroupJournal:
    def __init__(self, db_path, physical, admission=None, initial_epoch=1):
        if not _vector(physical, positive=True):
            raise ValueError("physical capacity must be a positive resource vector")
        if admission is None:
            admission = dict(physical)
        if not _vector(admission) or any(admission[key] > physical[key] for key in physical):
            raise ValueError("admission capacity outside physical capacity")
        if type(initial_epoch) is not int or not 1 <= initial_epoch <= MAX_SAFE:
            raise ValueError("invalid initial resource epoch")
        self.db = sqlite3.connect(db_path, timeout=15, isolation_level=None,
                                  check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS metadata (
                id INTEGER PRIMARY KEY CHECK (id=1),
                physical_cpu INTEGER NOT NULL,
                physical_bw INTEGER NOT NULL,
                admission_cpu INTEGER NOT NULL,
                admission_bw INTEGER NOT NULL,
                epoch INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS groups (
                group_id TEXT PRIMARY KEY,
                intent_id TEXT NOT NULL,
                members_json TEXT NOT NULL,
                member_set_digest TEXT NOT NULL,
                requested_json TEXT NOT NULL,
                requested_cpu INTEGER NOT NULL,
                requested_bw INTEGER NOT NULL,
                plan_sha256 TEXT NOT NULL,
                initial_epoch INTEGER NOT NULL,
                created_ms INTEGER NOT NULL,
                prepare_cutoff_ms INTEGER NOT NULL,
                lease_deadline_ms INTEGER NOT NULL,
                lifecycle TEXT NOT NULL CHECK (lifecycle IN ('PREPARING','COMMITTED','ABORTED','EXPIRED')),
                vote_conflict INTEGER NOT NULL DEFAULT 0 CHECK (vote_conflict IN (0,1)),
                decision_json TEXT,
                decision_digest TEXT,
                vote_conflict_received_ms INTEGER CHECK (
                    vote_conflict_received_ms IS NULL OR
                    (typeof(vote_conflict_received_ms)='integer' AND
                     vote_conflict_received_ms BETWEEN 0 AND 9007199254740991)
                )
            );
            CREATE TABLE IF NOT EXISTS votes (
                group_id TEXT NOT NULL REFERENCES groups(group_id),
                member_id TEXT NOT NULL,
                vote TEXT NOT NULL CHECK (vote IN ('ACCEPT','REJECT')),
                received_ms INTEGER NOT NULL,
                PRIMARY KEY (group_id, member_id)
            );
            CREATE TABLE IF NOT EXISTS acknowledgements (
                group_id TEXT NOT NULL REFERENCES groups(group_id),
                member_id TEXT NOT NULL,
                decision_digest TEXT NOT NULL,
                PRIMARY KEY (group_id, member_id)
            );
            CREATE TABLE IF NOT EXISTS message_attempts (
                group_id TEXT NOT NULL REFERENCES groups(group_id),
                message_type TEXT NOT NULL CHECK (message_type IN ('GROUP_VOTE','GROUP_ACK')),
                sender_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                attempt_ordinal INTEGER NOT NULL,
                message_digest TEXT NOT NULL,
                PRIMARY KEY (group_id,message_type,sender_id,recipient_id,attempt_ordinal)
            );
            CREATE TABLE IF NOT EXISTS events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT,
                event TEXT NOT NULL,
                details_json TEXT NOT NULL
            );
        """)
        # Keep existing candidate journals readable when this review-only
        # column is introduced. This is not a production migration contract.
        group_columns = {row[1] for row in self.db.execute("PRAGMA table_info(groups)")}
        if "vote_conflict_received_ms" not in group_columns:
            self.db.execute(
                "ALTER TABLE groups ADD COLUMN vote_conflict_received_ms INTEGER CHECK ("
                "vote_conflict_received_ms IS NULL OR ("
                "typeof(vote_conflict_received_ms)='integer' AND "
                "vote_conflict_received_ms BETWEEN 0 AND 9007199254740991))")
        try:
            with self._transaction():
                row = self.db.execute("SELECT physical_cpu,physical_bw FROM metadata WHERE id=1").fetchone()
                if row is None:
                    self.db.execute("INSERT INTO metadata VALUES (1,?,?,?,?,?)",
                                    (physical["cpuMilli"], physical["bandwidthKbps"],
                                     admission["cpuMilli"], admission["bandwidthKbps"], initial_epoch))
                elif row != (physical["cpuMilli"], physical["bandwidthKbps"]):
                    raise ValueError("physical capacity differs from the journal's immutable origin")
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def _event(self, group_id, event, details):
        self.db.execute("INSERT INTO events(group_id,event,details_json) VALUES (?,?,?)",
                        (group_id, event, _json(details)))

    def _latch_vote_conflict(self, group_id, received_ms):
        self.db.execute(
            "UPDATE groups SET vote_conflict=1, vote_conflict_received_ms="
            "CASE WHEN vote_conflict_received_ms IS NULL OR vote_conflict_received_ms < ? "
            "THEN ? ELSE vote_conflict_received_ms END "
            "WHERE group_id=? AND lifecycle='PREPARING'",
            (received_ms, received_ms, group_id))

    def _metadata(self):
        row = self.db.execute("SELECT physical_cpu,physical_bw,admission_cpu,admission_bw,epoch "
                              "FROM metadata WHERE id=1").fetchone()
        if row is None:
            raise RuntimeError("group journal metadata is missing")
        return row

    def _require_not_before_reclaimed_lease(self, now_ms):
        """A released lease must not disappear from an earlier capacity view."""
        floor = self.db.execute(
            "SELECT MAX(lease_deadline_ms) FROM groups WHERE lifecycle='EXPIRED'"
        ).fetchone()[0]
        if floor is not None and now_ms < floor:
            raise ValueError("time is before reclaimed lease boundary")

    def _group(self, group_id):
        row = self.db.execute(
            "SELECT intent_id,members_json,member_set_digest,requested_json,requested_cpu,requested_bw,"
            "plan_sha256,initial_epoch,created_ms,prepare_cutoff_ms,lease_deadline_ms,lifecycle,"
            "vote_conflict,decision_json,decision_digest,vote_conflict_received_ms "
            "FROM groups WHERE group_id=?", (group_id,)).fetchone()
        if row is None:
            raise ValueError("unknown group ID")
        return row

    def group_binding(self, group_id):
        group = self._group(group_id)
        return {"groupId": group_id, "intentId": group[0],
                "members": json.loads(group[1]), "memberSetDigest": group[2],
                "requestedResources": json.loads(group[3]), "planSha256": group[6],
                "resourceEpoch": group[7], "createdMs": group[8],
                "prepareCutoffMs": group[9], "leaseDeadlineMs": group[10]}

    def decision_digest_for(self, group_id):
        group = self._group(group_id)
        return group[14]

    def create_group(self, group_id, intent_id, members, requested, plan_sha256,
                     resource_epoch, created_ms, prepare_cutoff_ms, lease_deadline_ms):
        if (not isinstance(group_id, str) or not ID.fullmatch(group_id) or
                not isinstance(intent_id, str) or not ID.fullmatch(intent_id) or
                not _vector(requested, positive=True) or
                not isinstance(plan_sha256, str) or not HEX.fullmatch(plan_sha256) or
                type(resource_epoch) is not int or not 1 <= resource_epoch <= MAX_SAFE or
                type(created_ms) is not int or not 0 <= created_ms < MAX_SAFE or
                type(prepare_cutoff_ms) is not int or not created_ms < prepare_cutoff_ms <= MAX_SAFE or
                type(lease_deadline_ms) is not int or not prepare_cutoff_ms < lease_deadline_ms <= MAX_SAFE):
            raise ValueError("invalid group creation binding")
        digest = member_set_digest(members)
        ordered = sorted(members)
        with self._transaction():
            existing = self.db.execute(
                "SELECT intent_id,members_json,member_set_digest,requested_json,plan_sha256,initial_epoch,"
                "created_ms,prepare_cutoff_ms,lease_deadline_ms "
                "FROM groups WHERE group_id=?", (group_id,)).fetchone()
            binding = (intent_id, _json(ordered), digest, _json(requested), plan_sha256,
                       resource_epoch, created_ms, prepare_cutoff_ms, lease_deadline_ms)
            if existing is not None:
                if existing != binding:
                    raise ValueError("group ID reused with different immutable creation binding")
                return "IDENTICAL_REPLAY"
            self.db.execute(
                "INSERT INTO groups(group_id,intent_id,members_json,member_set_digest,requested_json,requested_cpu,requested_bw,"
                "plan_sha256,initial_epoch,created_ms,prepare_cutoff_ms,lease_deadline_ms,lifecycle) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (group_id, intent_id, _json(ordered), digest, _json(requested),
                 requested["cpuMilli"], requested["bandwidthKbps"], plan_sha256,
                 resource_epoch, created_ms, prepare_cutoff_ms, lease_deadline_ms, "PREPARING"))
            self._event(group_id, "GROUP_CREATED", {"memberSetDigest": digest,
                                                      "resourceEpoch": resource_epoch})
            return "CREATED"

    def record_vote(self, group_id, member_id, vote, received_ms):
        if (not isinstance(member_id, str) or not ID.fullmatch(member_id) or
                vote not in ("ACCEPT", "REJECT") or type(received_ms) is not int or
                not 0 <= received_ms <= MAX_SAFE):
            raise ValueError("invalid authenticated member vote")
        with self._transaction():
            group = self._group(group_id)
            members = json.loads(group[1])
            if member_id not in members:
                raise ValueError("vote from outside fixed member set")
            if received_ms < group[8]:
                raise ValueError("vote timestamp precedes group creation")
            previous = self.db.execute("SELECT vote FROM votes WHERE group_id=? AND member_id=?",
                                       (group_id, member_id)).fetchone()
            if previous is not None:
                if previous[0] == vote:
                    return "IDENTICAL_REPLAY"
                if group[11] != "PREPARING":
                    raise ValueError("terminal group does not accept a conflicting new vote")
                self._latch_vote_conflict(group_id, received_ms)
                self._event(group_id, "VOTE_CONFLICT", {"memberId": member_id,
                                                          "receivedMs": received_ms})
                return "CONFLICT_RECORDED"
            if group[11] != "PREPARING":
                raise ValueError("terminal group does not accept a new vote")
            self.db.execute("INSERT INTO votes(group_id,member_id,vote,received_ms) VALUES (?,?,?,?)",
                            (group_id, member_id, vote, received_ms))
            self._event(group_id, "VOTE_RECORDED", {"memberId": member_id, "vote": vote,
                                                      "receivedMs": received_ms})
            return "RECORDED"

    def record_vote_message(self, message, received_ms):
        """Atomically bind one validated GROUP_VOTE attempt and its vote."""
        if (not isinstance(message, dict) or message.get("messageType") != "GROUP_VOTE" or
                not isinstance(message.get("messageDigest"), str) or
                not HEX.fullmatch(message["messageDigest"]) or
                type(received_ms) is not int or not 0 <= received_ms <= MAX_SAFE):
            raise ValueError("validated GROUP_VOTE and receive timestamp required")
        if (message_digest(message) != message["messageDigest"] or
                message.get("protocol") != "6G-RDINP" or
                message.get("version") != "0.6-option-b-candidate" or
                message.get("canonicalization") != CANONICALIZATION_ID or
                type(message.get("attemptOrdinal")) is not int or
                not 1 <= message["attemptOrdinal"] <= 289):
            raise ValueError("GROUP_VOTE content digest or envelope mismatch")
        group_id = message.get("groupId")
        sender = message.get("senderId")
        recipient = message.get("recipientId")
        ordinal = message.get("attemptOrdinal")
        body = message.get("body")
        if (not isinstance(group_id, str) or not ID.fullmatch(group_id) or
                not isinstance(sender, str) or not ID.fullmatch(sender) or
                not isinstance(recipient, str) or not ID.fullmatch(recipient) or
                type(ordinal) is not int or ordinal < 1 or not isinstance(body, dict) or
                body.get("vote") not in ("ACCEPT", "REJECT")):
            raise ValueError("invalid GROUP_VOTE attempt identity")
        with self._transaction():
            group = self._group(group_id)
            if (message.get("intentId") != group[0] or message.get("memberSetDigest") != group[2] or
                    message.get("planSha256") != group[6] or sender not in json.loads(group[1])):
                raise ValueError("GROUP_VOTE does not bind its durable group")
            if (set(body) != {"vote", "resourceEpoch", "requestedResourcesDigest"} or
                    not isinstance(body.get("vote"), str) or body["vote"] not in ("ACCEPT", "REJECT") or
                    type(body.get("resourceEpoch")) is not int or
                    body["resourceEpoch"] < group[7] or
                    (body["vote"] == "ACCEPT" and body["resourceEpoch"] != group[7]) or
                    body.get("requestedResourcesDigest") != resource_vector_digest(json.loads(group[3]))):
                raise ValueError("GROUP_VOTE body does not bind the durable resource request")
            if received_ms < group[8]:
                raise ValueError("vote timestamp precedes group creation")
            key = (group_id, "GROUP_VOTE", sender, recipient, ordinal)
            previous_attempt = self.db.execute(
                "SELECT message_digest FROM message_attempts WHERE group_id=? AND message_type=? "
                "AND sender_id=? AND recipient_id=? AND attempt_ordinal=?", key).fetchone()
            if previous_attempt is not None:
                if previous_attempt[0] == message["messageDigest"]:
                    return "IDENTICAL_REPLAY"
                if group[11] == "PREPARING":
                    self._latch_vote_conflict(group_id, received_ms)
                self._event(group_id, "MESSAGE_ATTEMPT_CONTENT_CONFLICT",
                            {"messageType": "GROUP_VOTE", "senderId": sender,
                             "attemptOrdinal": ordinal, "receivedMs": received_ms})
                return "ATTEMPT_CONTENT_CONFLICT"
            if group[11] != "PREPARING":
                raise ValueError("terminal group does not accept a new vote attempt")
            self.db.execute("INSERT INTO message_attempts VALUES (?,?,?,?,?,?)",
                            (group_id, "GROUP_VOTE", sender, recipient, ordinal,
                             message["messageDigest"]))
            previous_vote = self.db.execute("SELECT vote FROM votes WHERE group_id=? AND member_id=?",
                                            (group_id, sender)).fetchone()
            vote = body["vote"]
            if previous_vote is not None:
                if previous_vote[0] == vote:
                    return "IDENTICAL_VOTE_NEW_ATTEMPT"
                self._latch_vote_conflict(group_id, received_ms)
                self._event(group_id, "VOTE_CONFLICT", {"memberId": sender,
                                                          "receivedMs": received_ms})
                return "CONFLICT_RECORDED"
            self.db.execute("INSERT INTO votes(group_id,member_id,vote,received_ms) VALUES (?,?,?,?)",
                            (group_id, sender, vote, received_ms))
            self._event(group_id, "VOTE_RECORDED", {"memberId": sender, "vote": vote,
                                                      "receivedMs": received_ms,
                                                      "attemptOrdinal": ordinal})
            return "RECORDED"

    def finalize(self, group_id, now_ms):
        if type(now_ms) is not int or not 0 <= now_ms <= MAX_SAFE:
            raise ValueError("invalid time")
        with self._transaction():
            self._require_not_before_reclaimed_lease(now_ms)
            group = self._group(group_id)
            if group[13] is not None:
                return json.loads(group[13])
            if now_ms < group[8]:
                raise ValueError("finalization time precedes group creation")
            if group[15] is not None and now_ms < group[15]:
                raise ValueError("finalization time precedes a recorded vote conflict")
            (physical_cpu, physical_bw, admission_cpu, admission_bw, epoch) = self._metadata()
            vote_rows = self.db.execute("SELECT member_id,vote,received_ms FROM votes WHERE group_id=?",
                                        (group_id,)).fetchall()
            votes = {member_id: (vote, received_ms) for member_id, vote, received_ms in vote_rows}
            if any(received_ms > now_ms for _, received_ms in votes.values()):
                raise ValueError("finalization time precedes a recorded vote")
            members = json.loads(group[1])
            if group[12]:
                outcome, reason = "ABORT", "VOTE_CONFLICT"
            elif any(vote == "REJECT" for vote, _ in votes.values()):
                outcome, reason = "ABORT", "MEMBER_REJECTED"
            elif (len(votes) != len(members) or
                  any(received_ms >= group[9] for _, received_ms in votes.values())):
                if now_ms < group[9]:
                    return None
                outcome, reason = "ABORT", "INCOMPLETE_VOTES"
            elif epoch != group[7]:
                outcome, reason = "ABORT", "RESOURCE_EPOCH_CHANGED"
            elif now_ms >= group[10]:
                outcome, reason = "ABORT", "RESERVATION_EXPIRED"
            else:
                used_cpu, used_bw = self.db.execute(
                    "SELECT COALESCE(SUM(requested_cpu),0),COALESCE(SUM(requested_bw),0) FROM groups "
                    "WHERE lifecycle='COMMITTED' AND lease_deadline_ms>?", (now_ms,)).fetchone()
                available_cpu = max(0, min(physical_cpu, admission_cpu) - used_cpu)
                available_bw = max(0, min(physical_bw, admission_bw) - used_bw)
                if group[4] > available_cpu or group[5] > available_bw:
                    outcome, reason = "ABORT", "RESOURCE_INFEASIBLE"
                else:
                    outcome, reason = "COMMIT", "ALL_ACCEPTED_AND_FEASIBLE"
            decision = {
                "groupId": group_id, "intentId": group[0],
                "memberSetDigest": group[2], "planSha256": group[6],
                "resourceEpoch": epoch, "requestedResources": json.loads(group[3]),
                "outcome": outcome, "reason": reason,
            }
            digest = hashlib.sha256(DECISION_DOMAIN + _canonical_jcs(decision)).hexdigest()
            lifecycle = "COMMITTED" if outcome == "COMMIT" else "ABORTED"
            self.db.execute("UPDATE groups SET lifecycle=?,decision_json=?,decision_digest=? WHERE group_id=?",
                            (lifecycle, _json(decision), digest, group_id))
            self._event(group_id, "GROUP_DECISION_DURABLE", {"decisionDigest": digest,
                                                               "outcome": outcome, "reason": reason})
            return decision

    def acknowledge(self, group_id, member_id, decision_digest):
        if not isinstance(member_id, str) or not ID.fullmatch(member_id) or not isinstance(decision_digest, str) or not HEX.fullmatch(decision_digest):
            raise ValueError("invalid ACK binding")
        with self._transaction():
            group = self._group(group_id)
            if group[13] is None or member_id not in json.loads(group[1]):
                raise ValueError("no decision or ACK member outside frozen group")
            if group[14] != decision_digest:
                raise ValueError("ACK does not bind durable group decision")
            old = self.db.execute("SELECT decision_digest FROM acknowledgements WHERE group_id=? AND member_id=?",
                                  (group_id, member_id)).fetchone()
            if old is not None and old[0] != decision_digest:
                raise ValueError("conflicting durable ACK")
            if old is None:
                self.db.execute("INSERT INTO acknowledgements VALUES (?,?,?)",
                                (group_id, member_id, decision_digest))
                self._event(group_id, "GROUP_ACK_DURABLE", {"memberId": member_id})
            count = self.db.execute("SELECT COUNT(*) FROM acknowledgements WHERE group_id=?",
                                    (group_id,)).fetchone()[0]
            return count == len(json.loads(group[1]))

    def acknowledge_message(self, message):
        """Atomically persist a validated GROUP_ACK and its attempt identity."""
        if (not isinstance(message, dict) or message.get("messageType") != "GROUP_ACK" or
                not isinstance(message.get("messageDigest"), str) or
                not HEX.fullmatch(message["messageDigest"])):
            raise ValueError("validated GROUP_ACK required")
        if (message_digest(message) != message["messageDigest"] or
                message.get("protocol") != "6G-RDINP" or
                message.get("version") != "0.6-option-b-candidate" or
                message.get("canonicalization") != CANONICALIZATION_ID or
                type(message.get("attemptOrdinal")) is not int or
                not 1 <= message["attemptOrdinal"] <= 289):
            raise ValueError("GROUP_ACK content digest or envelope mismatch")
        group_id = message.get("groupId")
        sender = message.get("senderId")
        recipient = message.get("recipientId")
        ordinal = message.get("attemptOrdinal")
        body = message.get("body")
        if (not isinstance(group_id, str) or not ID.fullmatch(group_id) or
                not isinstance(sender, str) or not ID.fullmatch(sender) or
                not isinstance(recipient, str) or not ID.fullmatch(recipient) or
                type(ordinal) is not int or ordinal < 1 or not isinstance(body, dict)):
            raise ValueError("invalid GROUP_ACK attempt identity")
        with self._transaction():
            group = self._group(group_id)
            if (message.get("intentId") != group[0] or message.get("memberSetDigest") != group[2] or
                    message.get("planSha256") != group[6] or sender not in json.loads(group[1]) or
                    group[13] is None or set(body) != {"decisionDigest"} or
                    body.get("decisionDigest") != group[14]):
                raise ValueError("GROUP_ACK does not bind durable group decision")
            key = (group_id, "GROUP_ACK", sender, recipient, ordinal)
            previous_attempt = self.db.execute(
                "SELECT message_digest FROM message_attempts WHERE group_id=? AND message_type=? "
                "AND sender_id=? AND recipient_id=? AND attempt_ordinal=?", key).fetchone()
            if previous_attempt is not None:
                if previous_attempt[0] == message["messageDigest"]:
                    return self.db.execute("SELECT COUNT(*) FROM acknowledgements WHERE group_id=?",
                                           (group_id,)).fetchone()[0] == len(json.loads(group[1]))
                self._event(group_id, "MESSAGE_ATTEMPT_CONTENT_CONFLICT",
                            {"messageType": "GROUP_ACK", "senderId": sender,
                             "attemptOrdinal": ordinal})
                return "ATTEMPT_CONTENT_CONFLICT"
            self.db.execute("INSERT INTO message_attempts VALUES (?,?,?,?,?,?)",
                            (group_id, "GROUP_ACK", sender, recipient, ordinal,
                             message["messageDigest"]))
            old = self.db.execute("SELECT decision_digest FROM acknowledgements WHERE group_id=? AND member_id=?",
                                  (group_id, sender)).fetchone()
            if old is not None and old[0] != group[14]:
                self._event(group_id, "ACK_CONFLICT", {"memberId": sender})
                return "ACK_CONFLICT"
            if old is None:
                self.db.execute("INSERT INTO acknowledgements VALUES (?,?,?)",
                                (group_id, sender, group[14]))
                self._event(group_id, "GROUP_ACK_DURABLE", {"memberId": sender,
                                                               "attemptOrdinal": ordinal})
            count = self.db.execute("SELECT COUNT(*) FROM acknowledgements WHERE group_id=?",
                                    (group_id,)).fetchone()[0]
            return count == len(json.loads(group[1]))

    def update_admission(self, capacity):
        if not _vector(capacity):
            raise ValueError("invalid admission capacity")
        with self._transaction():
            physical_cpu, physical_bw, _, _, epoch = self._metadata()
            if (capacity["cpuMilli"] > physical_cpu or capacity["bandwidthKbps"] > physical_bw or
                    epoch >= MAX_SAFE):
                raise ValueError("admission update outside physical pool or epoch range")
            next_epoch = epoch + 1
            self.db.execute("UPDATE metadata SET admission_cpu=?,admission_bw=?,epoch=? WHERE id=1",
                            (capacity["cpuMilli"], capacity["bandwidthKbps"], next_epoch))
            self._event(None, "ADMISSION_EPOCH_UPDATED", {"resourceEpoch": next_epoch,
                                                           "capacity": capacity})
            return next_epoch

    def expire_due(self, now_ms):
        if type(now_ms) is not int or not 0 <= now_ms <= MAX_SAFE:
            raise ValueError("invalid time")
        with self._transaction():
            self._require_not_before_reclaimed_lease(now_ms)
            rows = self.db.execute("SELECT group_id FROM groups WHERE lifecycle='COMMITTED' AND lease_deadline_ms<=? ORDER BY group_id",
                                   (now_ms,)).fetchall()
            group_ids = [row[0] for row in rows]
            for group_id in group_ids:
                self.db.execute("UPDATE groups SET lifecycle='EXPIRED' WHERE group_id=?", (group_id,))
                self._event(group_id, "GROUP_RESOURCES_EXPIRED", {"atMs": now_ms})
            return group_ids

    def snapshot(self, now_ms):
        if type(now_ms) is not int or not 0 <= now_ms <= MAX_SAFE:
            raise ValueError("invalid time")
        with self._transaction():
            self._require_not_before_reclaimed_lease(now_ms)
            physical_cpu, physical_bw, admission_cpu, admission_bw, epoch = self._metadata()
            used_cpu, used_bw = self.db.execute(
                "SELECT COALESCE(SUM(requested_cpu),0),COALESCE(SUM(requested_bw),0) FROM groups "
                "WHERE lifecycle='COMMITTED' AND lease_deadline_ms>?", (now_ms,)).fetchone()
            return {"resourceEpoch": epoch,
                    "physical": {"cpuMilli": physical_cpu, "bandwidthKbps": physical_bw},
                    "admission": {"cpuMilli": admission_cpu, "bandwidthKbps": admission_bw},
                    "used": {"cpuMilli": used_cpu, "bandwidthKbps": used_bw},
                    "available": {"cpuMilli": max(0, min(physical_cpu, admission_cpu) - used_cpu),
                                  "bandwidthKbps": max(0, min(physical_bw, admission_bw) - used_bw)}}

    def integrity_errors(self, now_ms):
        snapshot = self.snapshot(now_ms)
        errors = []
        if (snapshot["used"]["cpuMilli"] > snapshot["physical"]["cpuMilli"] or
                snapshot["used"]["bandwidthKbps"] > snapshot["physical"]["bandwidthKbps"]):
            errors.append("active committed groups exceed physical capacity")
        for group_id, decision_body, decision_digest, lifecycle in self.db.execute(
                "SELECT group_id,decision_json,decision_digest,lifecycle FROM groups"):
            if decision_body is None:
                if decision_digest is not None or lifecycle in ("COMMITTED", "ABORTED", "EXPIRED"):
                    errors.append("terminal group lacks complete durable decision: " + group_id)
                continue
            body = json.loads(decision_body)
            expected = hashlib.sha256(DECISION_DOMAIN + _canonical_jcs(body)).hexdigest()
            if expected != decision_digest:
                errors.append("durable decision digest mismatch: " + group_id)
            if body["outcome"] == "COMMIT" and lifecycle not in ("COMMITTED", "EXPIRED"):
                errors.append("committed decision has incompatible lifecycle: " + group_id)
            if body["outcome"] == "ABORT" and lifecycle != "ABORTED":
                errors.append("aborted decision has incompatible lifecycle: " + group_id)
        return errors

    def events(self):
        return [{"groupId": row[0], "event": row[1], "details": json.loads(row[2])}
                for row in self.db.execute("SELECT group_id,event,details_json FROM events ORDER BY sequence")]
