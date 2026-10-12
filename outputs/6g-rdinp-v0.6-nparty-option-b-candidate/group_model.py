"""Single-authority N-party option-B reference model; not a network runtime.

Inputs are assumed to have been authenticated elsewhere. This model checks
immutable group decisions and effects, not signatures, concurrent groups,
durable storage, clock qualification or wireless delivery.
"""

import copy
import hashlib
import json
import re

from jcs_integer_profile import canonicalize


ID = re.compile(r"[A-Za-z0-9._-]{1,128}\Z")
MAX_SAFE = 9007199254740991
DECISION_DOMAIN = b"6G-RDINP:GROUP-DECISION:0.6-OPTION-B-CANDIDATE\x00"
MEMBER_DOMAIN = b"6G-RDINP:MEMBER-SET:0.6-OPTION-B-CANDIDATE\x00"


def _canonical_jcs(value):
    """Versioned RFC 8785 integer-profile canonical bytes."""
    return canonicalize(value)


def member_set_digest(members):
    if not isinstance(members, (list, tuple)) or not 3 <= len(members) <= 16:
        raise ValueError("member set must contain 3..16 agents")
    if any(not isinstance(member, str) or not ID.fullmatch(member)
           for member in members) or len(set(members)) != len(members):
        raise ValueError("member IDs must be unique, bounded ASCII identifiers")
    return hashlib.sha256(MEMBER_DOMAIN + _canonical_jcs(sorted(members))).hexdigest()


class GroupCoordinatorModel:
    def __init__(self, group_id, intent_id, members, requested, physical,
                 resource_epoch, created_ms, prepare_cutoff_ms,
                 lease_deadline_ms, plan_sha256):
        if not isinstance(group_id, str) or not ID.fullmatch(group_id):
            raise ValueError("invalid group ID")
        if not isinstance(intent_id, str) or not ID.fullmatch(intent_id):
            raise ValueError("invalid intent ID")
        self.member_set_digest = member_set_digest(members)
        self.members = tuple(sorted(members))
        if not isinstance(plan_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", plan_sha256):
            raise ValueError("invalid plan digest")
        for vector in (requested, physical):
            if (not isinstance(vector, dict) or set(vector) != {"cpuMilli", "bandwidthKbps"} or
                    any(type(value) is not int or not 0 <= value <= 9007199254740991
                        for value in vector.values())):
                raise ValueError("invalid closed resource vector")
        if any(value <= 0 for value in requested.values()):
            raise ValueError("requested resources must be positive")
        if (type(resource_epoch) is not int or not 1 <= resource_epoch <= MAX_SAFE or
                type(created_ms) is not int or not 0 <= created_ms < MAX_SAFE or
                type(prepare_cutoff_ms) is not int or
                not created_ms < prepare_cutoff_ms <= MAX_SAFE or
                type(lease_deadline_ms) is not int or
                not prepare_cutoff_ms < lease_deadline_ms <= MAX_SAFE):
            raise ValueError("invalid epoch or group/cutoff/lease time contract")
        self.group_id = group_id
        self.intent_id = intent_id
        self.requested = dict(requested)
        self.physical = dict(physical)
        self.admission = dict(physical)
        self.initial_epoch = resource_epoch
        self.current_epoch = resource_epoch
        self.created_ms = created_ms
        self.prepare_cutoff_ms = prepare_cutoff_ms
        self.lease_deadline_ms = lease_deadline_ms
        self.plan_sha256 = plan_sha256
        self.votes = {}
        self.vote_conflict = False
        self.latest_vote_conflict_ms = None
        self.decision = None
        self.decision_digest = None
        self.commit_effects = 0
        self.acks = set()

    def vote(self, verified_member, value, received_ms):
        if verified_member not in self.members or value not in ("ACCEPT", "REJECT"):
            raise ValueError("unregistered member or vote")
        if type(received_ms) is not int or not 0 <= received_ms <= MAX_SAFE:
            raise ValueError("invalid vote receive timestamp")
        if received_ms < self.created_ms:
            raise ValueError("vote timestamp precedes group creation")
        previous = self.votes.get(verified_member)
        if self.decision is not None:
            if previous is not None and previous[0] == value:
                return value
            raise ValueError("decision is immutable; late or conflicting vote")
        if previous is not None and previous[0] != value:
            self.vote_conflict = True
            self.latest_vote_conflict_ms = max(
                received_ms,
                self.latest_vote_conflict_ms
                if self.latest_vote_conflict_ms is not None else received_ms)
            raise ValueError("conflicting signed vote; fail closed")
        if previous is None:
            self.votes[verified_member] = (value, received_ms)
        return value

    def update_admission(self, epoch, capacity):
        if self.decision is not None:
            raise ValueError("model does not change admission after decision")
        if type(epoch) is not int or not self.current_epoch < epoch <= MAX_SAFE:
            raise ValueError("resource epoch must advance within safe integer range")
        if (not isinstance(capacity, dict) or set(capacity) != set(self.physical) or
                any(type(value) is not int or value < 0 or value > self.physical[key]
                    for key, value in capacity.items())):
            raise ValueError("admission cannot exceed protected physical capacity")
        self.current_epoch = epoch
        self.admission = dict(capacity)

    def finalize(self, now_ms):
        if type(now_ms) is not int or not 0 <= now_ms <= MAX_SAFE:
            raise ValueError("invalid local time")
        if self.decision is not None:
            return copy.deepcopy(self.decision)
        if now_ms < self.created_ms:
            raise ValueError("finalization time precedes group creation")
        if (self.latest_vote_conflict_ms is not None and
                now_ms < self.latest_vote_conflict_ms):
            raise ValueError("finalization time precedes a recorded vote conflict")
        if any(received_ms > now_ms for _, received_ms in self.votes.values()):
            raise ValueError("finalization time precedes a recorded vote")
        if self.vote_conflict:
            outcome, reason = "ABORT", "VOTE_CONFLICT"
        elif any(vote == "REJECT" for vote, _ in self.votes.values()):
            outcome, reason = "ABORT", "MEMBER_REJECTED"
        elif (len(self.votes) != len(self.members) or
              any(received_ms >= self.prepare_cutoff_ms
                  for _, received_ms in self.votes.values())):
            if now_ms < self.prepare_cutoff_ms:
                return None
            outcome, reason = "ABORT", "INCOMPLETE_VOTES"
        elif self.current_epoch != self.initial_epoch:
            outcome, reason = "ABORT", "RESOURCE_EPOCH_CHANGED"
        elif now_ms >= self.lease_deadline_ms:
            outcome, reason = "ABORT", "RESERVATION_EXPIRED"
        elif any(self.requested[key] > self.admission[key] for key in self.requested):
            outcome, reason = "ABORT", "RESOURCE_INFEASIBLE"
        else:
            outcome, reason = "COMMIT", "ALL_ACCEPTED_AND_FEASIBLE"
            self.commit_effects += 1
        self.decision = {
            "groupId": self.group_id, "intentId": self.intent_id,
            "memberSetDigest": self.member_set_digest,
            "planSha256": self.plan_sha256,
            "resourceEpoch": self.current_epoch,
            "requestedResources": dict(self.requested),
            "outcome": outcome, "reason": reason,
        }
        self.decision_digest = hashlib.sha256(
            DECISION_DOMAIN + _canonical_jcs(self.decision)).hexdigest()
        return copy.deepcopy(self.decision)

    def acknowledge(self, verified_member, decision_digest):
        if verified_member not in self.members or self.decision is None:
            raise ValueError("no registered member or no durable decision")
        if decision_digest != self.decision_digest:
            raise ValueError("ACK does not bind immutable group decision")
        self.acks.add(verified_member)
        return len(self.acks) == len(self.members)

    def all_acked(self):
        return self.decision is not None and len(self.acks) == len(self.members)

