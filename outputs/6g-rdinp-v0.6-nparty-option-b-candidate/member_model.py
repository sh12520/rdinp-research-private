"""Unapproved member-side group-decision model; no network or crypto runtime.

The caller must authenticate the authority and verify its signature before
passing a decision here. This model checks the decision's local binding,
digest, immutable replay and deadline classification only.
"""

import copy
import hashlib

from group_model import DECISION_DOMAIN, ID, _canonical_jcs, member_set_digest


DECISION_FIELDS = {"groupId", "intentId", "memberSetDigest", "planSha256",
                   "resourceEpoch", "requestedResources", "outcome", "reason"}
RESOURCE_FIELDS = {"cpuMilli", "bandwidthKbps"}
REASONS = {
    "COMMIT": {"ALL_ACCEPTED_AND_FEASIBLE"},
    "ABORT": {"VOTE_CONFLICT", "MEMBER_REJECTED", "INCOMPLETE_VOTES",
              "RESOURCE_EPOCH_CHANGED", "RESERVATION_EXPIRED", "RESOURCE_INFEASIBLE"},
}


class GroupMemberModel:
    def __init__(self, member_id, group_id, intent_id, members, requested,
                 resource_epoch, plan_sha256, terminal_deadline_ms):
        frozen_member_digest = member_set_digest(members)
        if (not isinstance(member_id, str) or not ID.fullmatch(member_id) or
                member_id not in members):
            raise ValueError("member must belong to the fixed group")
        if not isinstance(group_id, str) or not ID.fullmatch(group_id):
            raise ValueError("invalid group ID")
        if not isinstance(intent_id, str) or not ID.fullmatch(intent_id):
            raise ValueError("invalid intent ID")
        self.member_set_digest = frozen_member_digest
        if (not isinstance(requested, dict) or set(requested) != RESOURCE_FIELDS or
                any(type(value) is not int or not 1 <= value <= 9007199254740991
                    for value in requested.values())):
            raise ValueError("invalid closed requested resource vector")
        if (type(resource_epoch) is not int or resource_epoch < 1 or
                not isinstance(plan_sha256, str) or len(plan_sha256) != 64 or
                any(char not in "0123456789abcdef" for char in plan_sha256) or
                type(terminal_deadline_ms) is not int or terminal_deadline_ms < 1):
            raise ValueError("invalid epoch, plan digest or deadline")
        self.member_id = member_id
        self.group_id = group_id
        self.intent_id = intent_id
        self.requested = dict(requested)
        self.resource_epoch = resource_epoch
        self.plan_sha256 = plan_sha256
        self.terminal_deadline_ms = terminal_deadline_ms
        self.local_state = "PENDING"
        self.authoritative_decision = None
        self.decision_digest = None

    def expire_local_deadline(self, now_ms):
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError("invalid local time")
        if now_ms >= self.terminal_deadline_ms and self.local_state == "PENDING":
            self.local_state = "RECOVERY_REQUIRED"
        return self.local_state

    def accept_verified_decision(self, decision, decision_digest, now_ms):
        """Accept only after *external* authority authentication/signature check.

        The digest here detects local envelope/body mismatch. It is not a
        signature or proof of other members' votes or actual resource effects.
        """
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError("invalid local time")
        if not isinstance(decision, dict) or set(decision) != DECISION_FIELDS:
            raise ValueError("closed group decision required")
        if (any(not isinstance(decision[key], str) for key in
                ("groupId", "intentId", "memberSetDigest", "planSha256",
                 "outcome", "reason")) or
                not isinstance(decision["requestedResources"], dict) or
                set(decision["requestedResources"]) != RESOURCE_FIELDS or
                any(type(value) is not int or not 1 <= value <= 9007199254740991
                    for value in decision["requestedResources"].values()) or
                type(decision["resourceEpoch"]) is not int):
            raise ValueError("invalid typed group decision")
        if (not isinstance(decision_digest, str) or len(decision_digest) != 64 or
                any(char not in "0123456789abcdef" for char in decision_digest) or
                hashlib.sha256(DECISION_DOMAIN + _canonical_jcs(decision)).hexdigest()
                != decision_digest):
            raise ValueError("group decision digest mismatch")
        expected = {"groupId": self.group_id, "intentId": self.intent_id,
                    "memberSetDigest": self.member_set_digest,
                    "planSha256": self.plan_sha256,
                    "requestedResources": self.requested}
        if any(decision[key] != value for key, value in expected.items()):
            raise ValueError("group decision does not bind the local intent")
        outcome, reason, epoch = (decision["outcome"], decision["reason"],
                                  decision["resourceEpoch"])
        if (outcome not in REASONS or reason not in REASONS[outcome] or
                type(epoch) is not int or epoch < self.resource_epoch or
                (outcome == "COMMIT" and epoch != self.resource_epoch) or
                (reason == "RESOURCE_EPOCH_CHANGED" and epoch <= self.resource_epoch)):
            raise ValueError("invalid outcome, reason or resource epoch")
        if self.decision_digest is not None:
            if self.decision_digest != decision_digest:
                self.local_state = "INTEGRITY_FAILURE"
                raise ValueError("conflicting authority decisions; fail closed")
            return self.local_state
        self.authoritative_decision = copy.deepcopy(decision)
        self.decision_digest = decision_digest
        if now_ms >= self.terminal_deadline_ms or self.local_state == "RECOVERY_REQUIRED":
            self.local_state = "RECOVERY_REQUIRED"
        else:
            self.local_state = "TIMELY_COMMIT" if outcome == "COMMIT" else "TIMELY_ABORT"
        return self.local_state
