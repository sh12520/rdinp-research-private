"""Candidate coordinator ingress gated by a durable local outbound registry.

Registration precedes a caller's attempted send but does not prove that a
datagram was transmitted, delivered, authenticated, or received by a member.
"""

import hashlib
import json

from group_exchange_pair import _decode, audit_exchange_pair
from group_journal import MAX_SAFE
from group_plan import audit_plan
from group_service import GroupAuthorityService
from group_wire import validate_group_message


WAVES = {"GROUP_PREPARE": ("GROUP_VOTE", "prepareByMember"),
         "GROUP_DECISION": ("GROUP_ACK", "decisionByMember")}


class GroupCorrelatedService:
    def __init__(self, journal, coordinator_id, group_id, plan_raw):
        plan = _decode(plan_raw, "plan")
        checked = audit_plan(plan)
        if not checked["valid"]:
            raise ValueError("group plan invalid: " + "; ".join(checked["errors"]))
        binding = journal.group_binding(group_id)
        if (binding["planSha256"] != hashlib.sha256(plan_raw).hexdigest() or
                binding["members"] != plan["members"]):
            raise ValueError("durable group and exact plan bytes differ")
        expected_cutoff = binding["createdMs"] + plan["prepareCutoffMs"]
        expected_lease = binding["createdMs"] + plan["resourceLeaseMs"]
        if (expected_cutoff > MAX_SAFE or expected_lease > MAX_SAFE or
                binding["prepareCutoffMs"] != expected_cutoff or
                binding["leaseDeadlineMs"] != expected_lease):
            raise ValueError("durable group time binding differs from exact plan offsets")
        self.journal = journal
        self.coordinator_id = coordinator_id
        self.group_id = group_id
        self.plan_raw = plan_raw
        self.plan = plan
        self.binding = binding
        self.base = GroupAuthorityService(
            journal, coordinator_id, group_id,
            max(phase[member]["maxAttempts"]
                for phase in (plan["prepareByMember"], plan["decisionByMember"])
                for member in plan["members"]))
        journal.db.execute("""
            CREATE TABLE IF NOT EXISTS coordinator_outbound_attempts (
                group_id TEXT NOT NULL REFERENCES groups(group_id),
                request_type TEXT NOT NULL CHECK (request_type IN
                    ('GROUP_PREPARE','GROUP_DECISION')),
                member_id TEXT NOT NULL,
                attempt_ordinal INTEGER NOT NULL,
                request_raw BLOB NOT NULL,
                registered_send_count INTEGER NOT NULL,
                PRIMARY KEY (group_id,request_type,member_id,attempt_ordinal)
            )
        """)

    def _arguments(self, member_id, wave):
        return dict(coordinator_id=self.coordinator_id,
                    group_id=self.group_id,
                    intent_id=self.binding["intentId"], member_id=member_id,
                    resource_epoch=self.binding["resourceEpoch"],
                    requested_resources=self.binding["requestedResources"])

    def register_before_send(self, request_raw):
        """Persist each planned send, counting even identical same-attempt sends."""
        request = _decode(request_raw, "outbound request")
        wave = request.get("messageType")
        member = request.get("recipientId")
        if wave not in WAVES or member not in self.plan["members"]:
            raise ValueError("outbound request is not a planned member wave")
        if request.get("senderId") != self.coordinator_id:
            raise ValueError("outbound request sender is not coordinator")
        max_attempts = self.plan[WAVES[wave][1]][member]["maxAttempts"]
        validate_group_message(
            request, self.plan["members"], self.coordinator_id,
            group_id=self.group_id, intent_id=self.binding["intentId"],
            plan_sha256=self.binding["planSha256"],
            resource_epoch=self.binding["resourceEpoch"],
            requested_resources=self.binding["requestedResources"],
            max_attempts=max_attempts, schema_path=self.base.schema_path)
        if wave == "GROUP_DECISION":
            durable = self.journal.decision_digest_for(self.group_id)
            if durable is None or request["decisionDigest"] != durable:
                raise ValueError("outbound decision does not match durable authority decision")
        ordinal = request["attemptOrdinal"]
        key = (self.group_id, wave, member, ordinal)
        with self.journal._transaction():
            old = self.journal.db.execute(
                "SELECT request_raw FROM coordinator_outbound_attempts "
                "WHERE group_id=? AND request_type=? AND member_id=? "
                "AND attempt_ordinal=?", key).fetchone()
            if old is not None and bytes(old[0]) != request_raw:
                raise ValueError("same outbound attempt changed exact bytes")
            if old is None:
                last = self.journal.db.execute(
                    "SELECT COALESCE(MAX(attempt_ordinal),0) "
                    "FROM coordinator_outbound_attempts WHERE group_id=? "
                    "AND request_type=? AND member_id=?", key[:3]).fetchone()[0]
                if ordinal != last + 1:
                    raise ValueError("first outbound attempts must be contiguous")
            total = self.journal.db.execute(
                "SELECT COALESCE(SUM(registered_send_count),0) "
                "FROM coordinator_outbound_attempts WHERE group_id=? "
                "AND request_type=? AND member_id=?", key[:3]).fetchone()[0]
            if total >= max_attempts:
                raise ValueError("registered sends exceed per-member wave budget")
            if old is None:
                self.journal.db.execute(
                    "INSERT INTO coordinator_outbound_attempts VALUES (?,?,?,?,?,1)",
                    key + (request_raw,))
            else:
                self.journal.db.execute(
                    "UPDATE coordinator_outbound_attempts "
                    "SET registered_send_count=registered_send_count+1 "
                    "WHERE group_id=? AND request_type=? AND member_id=? "
                    "AND attempt_ordinal=?", key)
        return request_raw

    def _correlated_response(self, response_raw, expected_response_type):
        response = _decode(response_raw, "inbound response")
        if response.get("messageType") != expected_response_type:
            raise ValueError("wrong response type for ingress operation")
        member = response.get("senderId")
        if member not in self.plan["members"]:
            raise ValueError("response sender is outside frozen member set")
        wave = "GROUP_PREPARE" if expected_response_type == "GROUP_VOTE" else "GROUP_DECISION"
        key = (self.group_id, wave, member, response.get("attemptOrdinal"))
        if type(key[3]) is not int:
            raise ValueError("response attempt ordinal must be an integer")
        row = self.journal.db.execute(
            "SELECT request_raw FROM coordinator_outbound_attempts WHERE "
            "group_id=? AND request_type=? AND member_id=? AND attempt_ordinal=?",
            key).fetchone()
        if row is None:
            raise ValueError("response has no registered outbound request attempt")
        result = audit_exchange_pair(
            self.plan_raw, bytes(row[0]), response_raw, **self._arguments(member, wave))
        if not result["valid"]:
            raise ValueError("response/request pair invalid: " + "; ".join(result["errors"]))
        return response, member

    def receive_vote(self, response_raw, authenticated_principal, received_ms):
        response, member = self._correlated_response(response_raw, "GROUP_VOTE")
        if authenticated_principal != member:
            raise ValueError("authenticated principal does not match response member")
        return self.base.receive_vote(response, authenticated_principal, received_ms)

    def receive_ack(self, response_raw, authenticated_principal):
        response, member = self._correlated_response(response_raw, "GROUP_ACK")
        if authenticated_principal != member:
            raise ValueError("authenticated principal does not match response member")
        return self.base.receive_ack(response, authenticated_principal)
