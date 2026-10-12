"""SQLite member reply outbox for the unfrozen fixed-group candidate.

The caller authenticates the authority and verifies its request signature.
This model atomically saves a member's semantic vote/observed decision and the
unsigned canonical reply before returning reply bytes. The supplied deadline
and observations must share one trustworthy local monotonic clock domain;
this module does not qualify that clock or translate cross-host deadlines.
It is not a network sender, signer, target-filesystem crash qualification or
production store.
"""

import hashlib
import sqlite3

from group_model import _canonical_jcs
from group_wire import resource_vector_digest, seal_message
from jcs_integer_profile import CANONICALIZATION_ID
from member_reply_cache import (HEX, MemberReplyCache, REQUEST_TYPES,
                                _attempt_key, _decode_object)


MAX_SAFE = 9007199254740991


class MemberReplyJournal:
    """One fixed member/group binding with an append-only attempt outbox."""

    def __init__(self, db_path, *, members, member_id, coordinator_id,
                 group_id, intent_id, plan_sha256, resource_epoch,
                 requested_resources, terminal_deadline_ms, max_attempts=289):
        if (not isinstance(requested_resources, dict) or
                set(requested_resources) != {"cpuMilli", "bandwidthKbps"} or
                any(type(value) is not int or not 1 <= value <= MAX_SAFE
                    for value in requested_resources.values())):
            raise ValueError("invalid fixed requested resource vector")
        if (type(terminal_deadline_ms) is not int or
                not 1 <= terminal_deadline_ms <= MAX_SAFE):
            raise ValueError("invalid local terminal deadline")
        self.cache_args = {
            "members": list(members), "member_id": member_id,
            "coordinator_id": coordinator_id, "group_id": group_id,
            "intent_id": intent_id, "plan_sha256": plan_sha256,
            "resource_epoch": resource_epoch,
            "requested_resources": dict(requested_resources),
            "max_attempts": max_attempts,
        }
        candidate = MemberReplyCache(**self.cache_args)
        self.member_digest = candidate.member_digest
        self.coordinator_id = coordinator_id
        self.member_id = member_id
        self.group_id = group_id
        self.intent_id = intent_id
        self.plan_sha256 = plan_sha256
        self.resource_epoch = resource_epoch
        self.requested_resources = dict(requested_resources)
        self.terminal_deadline_ms = terminal_deadline_ms
        context = dict(self.cache_args)
        context["terminalDeadlineMs"] = terminal_deadline_ms
        context["members"] = sorted(context["members"])
        context["memberSetDigest"] = self.member_digest
        self.context_bytes = _canonical_jcs(context)
        self.db = sqlite3.connect(db_path, timeout=15, isolation_level=None)
        try:
            existing_tables = {row[0] for row in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'")}
            if existing_tables and "member_origin" not in existing_tables:
                raise ValueError("database has unrelated tables, not a member outbox")
            if "member_origin" in existing_tables:
                columns = {row[1] for row in self.db.execute(
                    "PRAGMA table_info(member_origin)")}
                if not {"local_state", "decision_observed_ms",
                        "last_observed_ms"} <= columns:
                    raise ValueError(
                        "prior member outbox schema is incompatible; preserve its snapshot")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS member_origin (
                    id INTEGER PRIMARY KEY CHECK (id=1),
                    context_bytes BLOB NOT NULL,
                    vote TEXT CHECK (vote IN ('ACCEPT','REJECT')),
                    decision_digest TEXT,
                    decision_bytes BLOB,
                    failed_closed INTEGER NOT NULL DEFAULT 0
                        CHECK (failed_closed IN (0,1)),
                    local_state TEXT NOT NULL DEFAULT 'PENDING'
                        CHECK (local_state IN ('PENDING','TIMELY_COMMIT',
                                              'TIMELY_ABORT','RECOVERY_REQUIRED',
                                              'INTEGRITY_FAILURE')),
                    decision_observed_ms INTEGER,
                    last_observed_ms INTEGER,
                    CHECK ((decision_digest IS NULL) = (decision_bytes IS NULL))
                );
                CREATE TABLE IF NOT EXISTS member_operations (
                    request_type TEXT PRIMARY KEY
                        CHECK (request_type IN ('GROUP_PREPARE','GROUP_DECISION')),
                    request_semantic TEXT NOT NULL,
                    reply_semantic TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS member_replies (
                    request_type TEXT NOT NULL REFERENCES member_operations(request_type),
                    attempt_ordinal INTEGER NOT NULL CHECK (attempt_ordinal >= 1),
                    content_digest TEXT NOT NULL,
                    reply_bytes BLOB NOT NULL,
                    reply_sha256 TEXT NOT NULL,
                    PRIMARY KEY (request_type, attempt_ordinal)
                );
            """)
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row = self.db.execute(
                    "SELECT context_bytes FROM member_origin WHERE id=1").fetchone()
                if row is None:
                    self.db.execute(
                        "INSERT INTO member_origin(id,context_bytes) VALUES (1,?)",
                        (self.context_bytes,))
                elif bytes(row[0]) != self.context_bytes:
                    raise ValueError("member outbox binding differs from its origin")
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def _before_commit(self):
        """Fault-injection seam; no network send may occur before commit."""

    def _load(self):
        row = self.db.execute(
            "SELECT context_bytes,vote,decision_digest,decision_bytes,failed_closed,"
            "local_state,decision_observed_ms,last_observed_ms "
            "FROM member_origin WHERE id=1").fetchone()
        if row is None or bytes(row[0]) != self.context_bytes:
            raise ValueError("member outbox origin is missing or changed")
        (_, vote, decision_digest, decision_bytes, failed_closed,
         local_state, decision_observed_ms, last_observed_ms) = row
        if (vote not in (None, "ACCEPT", "REJECT") or
                failed_closed not in (0, 1) or
                (decision_digest is None) != (decision_bytes is None) or
                local_state not in ("PENDING", "TIMELY_COMMIT", "TIMELY_ABORT",
                                    "RECOVERY_REQUIRED", "INTEGRITY_FAILURE") or
                (decision_digest is None) != (decision_observed_ms is None) or
                (decision_observed_ms is not None and
                 (type(decision_observed_ms) is not int or
                  not 0 <= decision_observed_ms <= MAX_SAFE)) or
                (last_observed_ms is not None and
                 (type(last_observed_ms) is not int or
                  not 0 <= last_observed_ms <= MAX_SAFE)) or
                (decision_observed_ms is not None and
                 (last_observed_ms is None or
                  last_observed_ms < decision_observed_ms)) or
                bool(failed_closed) != (local_state == "INTEGRITY_FAILURE") or
                (decision_digest is None and local_state in
                 ("TIMELY_COMMIT", "TIMELY_ABORT")) or
                (local_state == "PENDING" and last_observed_ms is not None and
                 last_observed_ms >= self.terminal_deadline_ms) or
                (local_state == "RECOVERY_REQUIRED" and
                 (last_observed_ms is None or
                  last_observed_ms < self.terminal_deadline_ms))):
            raise ValueError("member outbox origin is malformed")
        if decision_digest is not None:
            if not isinstance(decision_digest, str) or not HEX.fullmatch(decision_digest):
                raise ValueError("stored decision digest is malformed")
            body = _decode_object(bytes(decision_bytes), "stored decision")
            from group_wire import group_decision_digest
            if (_canonical_jcs(body) != bytes(decision_bytes) or
                    group_decision_digest(body) != decision_digest or
                    body.get("groupId") != self.group_id or
                    body.get("intentId") != self.intent_id or
                    body.get("memberSetDigest") != self.member_digest or
                    body.get("planSha256") != self.plan_sha256 or
                    body.get("requestedResources") != self.requested_resources):
                raise ValueError("stored decision is not self-consistent")
            if ((local_state == "TIMELY_COMMIT" and body.get("outcome") != "COMMIT") or
                    (local_state == "TIMELY_ABORT" and body.get("outcome") != "ABORT") or
                    (local_state in ("TIMELY_COMMIT", "TIMELY_ABORT") and
                     decision_observed_ms >= self.terminal_deadline_ms) or
                    local_state == "PENDING" or
                    (local_state == "RECOVERY_REQUIRED" and
                     decision_observed_ms < self.terminal_deadline_ms)):
                raise ValueError("stored local terminal classification is inconsistent")
        cache = MemberReplyCache(**self.cache_args)
        cache.failed_closed = bool(failed_closed)
        for request_type, request_semantic, reply_semantic in self.db.execute(
                "SELECT request_type,request_semantic,reply_semantic "
                "FROM member_operations"):
            if (request_type not in REQUEST_TYPES or
                    not isinstance(request_semantic, str) or
                    not HEX.fullmatch(request_semantic) or
                    not isinstance(reply_semantic, str) or
                    not HEX.fullmatch(reply_semantic)):
                raise ValueError("stored member operation is malformed")
            key = (self.group_id, request_type, self.coordinator_id, self.member_id)
            cache._operations[key] = {"requestSemantic": request_semantic,
                                      "replySemantic": reply_semantic}
        for request_type, ordinal, content_digest, reply_bytes, reply_sha in self.db.execute(
                "SELECT request_type,attempt_ordinal,content_digest,reply_bytes,reply_sha256 "
                "FROM member_replies"):
            data = bytes(reply_bytes)
            if (request_type not in REQUEST_TYPES or
                    type(ordinal) is not int or not 1 <= ordinal <= cache.max_attempts or
                    request_type not in {key[1] for key in cache._operations} or
                    not isinstance(content_digest, str) or not HEX.fullmatch(content_digest) or
                    not isinstance(reply_sha, str) or
                    hashlib.sha256(data).hexdigest() != reply_sha):
                raise ValueError("stored member reply is malformed")
            key = (self.group_id, request_type, self.coordinator_id,
                   self.member_id, ordinal)
            cache._attempts[key] = {"contentDigest": content_digest,
                                    "replyBytes": data}
        return (cache, vote, decision_digest, decision_bytes, local_state,
                decision_observed_ms, last_observed_ms)

    def _save(self, cache, vote, decision_digest, decision_bytes,
              local_state, decision_observed_ms, last_observed_ms):
        for key, semantic in cache._operations.items():
            request_type = key[1]
            row = self.db.execute(
                "SELECT request_semantic,reply_semantic FROM member_operations "
                "WHERE request_type=?", (request_type,)).fetchone()
            expected = (semantic["requestSemantic"], semantic["replySemantic"])
            if row is None:
                self.db.execute("INSERT INTO member_operations VALUES (?,?,?)",
                                (request_type, *expected))
            elif row != expected:
                raise ValueError("durable member operation changed")
        for key, attempt in cache._attempts.items():
            request_type, ordinal = key[1], key[4]
            data = attempt["replyBytes"]
            digest = hashlib.sha256(data).hexdigest()
            row = self.db.execute(
                "SELECT content_digest,reply_bytes,reply_sha256 FROM member_replies "
                "WHERE request_type=? AND attempt_ordinal=?",
                (request_type, ordinal)).fetchone()
            expected = (attempt["contentDigest"], data, digest)
            if row is None:
                self.db.execute("INSERT INTO member_replies VALUES (?,?,?,?,?)",
                                (request_type, ordinal, *expected))
            elif (row[0], bytes(row[1]), row[2]) != expected:
                raise ValueError("durable member reply changed")
        self.db.execute(
            "UPDATE member_origin SET vote=?,decision_digest=?,decision_bytes=?,"
            "failed_closed=?,local_state=?,decision_observed_ms=?,"
            "last_observed_ms=? WHERE id=1",
            (vote, decision_digest, decision_bytes, int(cache.failed_closed),
             local_state, decision_observed_ms, last_observed_ms))

    def _reply(self, request, vote):
        request_type = request["messageType"]
        if request_type == "GROUP_PREPARE":
            body = {"vote": vote, "resourceEpoch": self.resource_epoch,
                    "requestedResourcesDigest": resource_vector_digest(
                        self.requested_resources)}
        else:
            body = {"decisionDigest": request["decisionDigest"]}
        reply = {
            "protocol": "6G-RDINP", "version": "0.6-option-b-candidate",
            "canonicalization": CANONICALIZATION_ID,
            "messageType": REQUEST_TYPES[request_type],
            "groupId": self.group_id, "intentId": self.intent_id,
            "memberSetDigest": self.member_digest,
            "planSha256": self.plan_sha256,
            "senderId": self.member_id, "recipientId": self.coordinator_id,
            "attemptOrdinal": request["attemptOrdinal"], "body": body,
        }
        return _canonical_jcs(seal_message(reply))

    def receive(self, request_bytes, *, authenticated_principal,
                signature_verified, observed_ms, choose_vote=None):
        """Commit the semantic state and reply bytes before returning bytes.

        `choose_vote(request)` is pure and called once on the first PREPARE.
        Both caller-supplied authentication facts must come from a real external
        verifier in any endpoint integration. `observed_ms` is the caller's
        local monotonic receipt time; a clock reset makes this binding fail
        closed until an externally governed recovery process intervenes.
        """
        if (authenticated_principal != self.coordinator_id or
                signature_verified is not True):
            raise ValueError("verified authority identity is required")
        if type(observed_ms) is not int or not 0 <= observed_ms <= MAX_SAFE:
            raise ValueError("invalid local observation time")
        self.db.execute("BEGIN IMMEDIATE")
        cache = None
        committed = False
        try:
            (cache, vote, decision_digest, decision_bytes, local_state,
             decision_observed_ms, last_observed_ms) = self._load()
            if last_observed_ms is not None and observed_ms < last_observed_ms:
                raise ValueError("local observation time moved backwards")
            last_observed_ms = observed_ms
            request = _decode_object(request_bytes, "request")
            request_type = request.get("messageType")
            if request_type not in REQUEST_TYPES:
                raise ValueError("member outbox accepts PREPARE or DECISION only")
            key = _attempt_key(request)
            if (request_type == "GROUP_PREPARE" and
                    observed_ms >= self.terminal_deadline_ms and
                    local_state == "PENDING"):
                local_state = "RECOVERY_REQUIRED"
                if key not in cache._attempts:
                    self._save(cache, vote, decision_digest, decision_bytes,
                               local_state, decision_observed_ms, last_observed_ms)
                    self._before_commit()
                    self.db.execute("COMMIT")
                    committed = True
                    raise ValueError("new PREPARE after local terminal deadline")
            if (request_type == "GROUP_PREPARE" and local_state != "PENDING" and
                    key not in cache._attempts):
                raise ValueError("new PREPARE attempt after local terminal state")

            def build_reply(validated_request):
                nonlocal vote, decision_digest, decision_bytes
                nonlocal local_state, decision_observed_ms
                if request_type == "GROUP_PREPARE":
                    if vote is None:
                        if choose_vote is None:
                            raise ValueError("first PREPARE requires a vote selector")
                        candidate_vote = choose_vote(validated_request)
                        if candidate_vote not in ("ACCEPT", "REJECT"):
                            raise ValueError("vote selector must choose ACCEPT or REJECT")
                        vote = candidate_vote
                else:
                    incoming_digest = validated_request["decisionDigest"]
                    if decision_digest is None:
                        if (validated_request["body"]["outcome"] == "COMMIT" and
                                vote != "ACCEPT"):
                            raise ValueError("COMMIT requires a prior durable ACCEPT vote")
                        decision_digest = incoming_digest
                        decision_bytes = _canonical_jcs(validated_request["body"])
                        decision_observed_ms = observed_ms
                        if (local_state == "PENDING" and
                                observed_ms < self.terminal_deadline_ms):
                            local_state = ("TIMELY_COMMIT" if
                                           validated_request["body"]["outcome"] == "COMMIT"
                                           else "TIMELY_ABORT")
                        else:
                            local_state = "RECOVERY_REQUIRED"
                    elif decision_digest != incoming_digest:
                        cache.failed_closed = True
                        raise ValueError("conflicting authority decisions")
                return self._reply(validated_request, vote)

            reply_bytes = cache.reply_for(request_bytes, build_reply)
            self._save(cache, vote, decision_digest, decision_bytes,
                       local_state, decision_observed_ms, last_observed_ms)
            self._before_commit()
            self.db.execute("COMMIT")
            return reply_bytes
        except Exception:
            if committed:
                raise
            try:
                if cache is not None and cache.failed_closed:
                    local_state = "INTEGRITY_FAILURE"
                    self._save(cache, vote, decision_digest, decision_bytes,
                               local_state, decision_observed_ms, last_observed_ms)
                    self.db.execute("COMMIT")
                else:
                    self.db.execute("ROLLBACK")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
            raise

    def expire_local_deadline(self, now_ms):
        """Persist recovery classification without inferring a group ABORT."""
        if type(now_ms) is not int or not 0 <= now_ms <= MAX_SAFE:
            raise ValueError("invalid local observation time")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            (cache, vote, decision_digest, decision_bytes, local_state,
             decision_observed_ms, last_observed_ms) = self._load()
            if last_observed_ms is not None and now_ms < last_observed_ms:
                raise ValueError("local observation time moved backwards")
            if local_state == "PENDING" and now_ms >= self.terminal_deadline_ms:
                local_state = "RECOVERY_REQUIRED"
            self._save(cache, vote, decision_digest, decision_bytes,
                       local_state, decision_observed_ms, now_ms)
            self._before_commit()
            self.db.execute("COMMIT")
            return local_state
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def inspect(self):
        self.db.execute("BEGIN")
        try:
            (cache, vote, decision_digest, _, local_state,
             decision_observed_ms, last_observed_ms) = self._load()
            result = {"vote": vote, "decisionDigest": decision_digest,
                      "failedClosed": cache.failed_closed,
                      "cachedAttempts": len(cache._attempts),
                      "operationCount": len(cache._operations),
                      "localState": local_state,
                      "decisionObservedMs": decision_observed_ms,
                      "lastObservedMs": last_observed_ms}
            self.db.execute("COMMIT")
            return result
        except Exception:
            self.db.execute("ROLLBACK")
            raise
