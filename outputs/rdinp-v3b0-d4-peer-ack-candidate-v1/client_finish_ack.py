#!/usr/bin/env python3
"""Non-binding client-side observer for the D4 FINISH-ACK candidate.

This small model covers only receipt/correlation of a collision-rejected
B0_TRIAL_FINISH_ACK. It does not modify or import production protocol enums.
"""

from copy import deepcopy


SEMANTIC_FIELDS = (
    "protocol",
    "version",
    "type",
    "trialFinishRequestId",
    "accepted",
    "reason",
    "observedProbeAttempts",
    "observedLifecycleEvaluations",
)


class CandidateAckObserver(object):
    """Track one immutable FINISH operation under a fixed local deadline."""

    def __init__(self, request_id, sent_attempts, deadline_ns, validator):
        if not isinstance(request_id, str) or len(request_id) != 64:
            raise ValueError("request_id must be a 64-character string")
        if (not isinstance(deadline_ns, int) or isinstance(deadline_ns, bool) or
                deadline_ns <= 0):
            raise ValueError("deadline_ns must be a positive integer")
        attempts = set(sent_attempts)
        if not attempts or any(
                not isinstance(value, int) or isinstance(value, bool) or
                not 1 <= value <= 9 for value in attempts):
            raise ValueError("sent_attempts must be non-empty integers in 1..9")

        self.request_id = request_id
        self.sent_attempts = attempts
        self.deadline_ns = deadline_ns
        self.validator = validator
        self.now_ns = 0
        self.local_terminal = None
        self.peer_terminal = None
        self.semantic_ack = None
        self.late_peer_evidence = None
        self.evidence_valid = True

    def advance_to(self, now_ns):
        if (not isinstance(now_ns, int) or isinstance(now_ns, bool) or
                now_ns < self.now_ns):
            raise ValueError("now_ns must be a nondecreasing integer")
        self.now_ns = now_ns
        if self.local_terminal is None and now_ns >= self.deadline_ns:
            self.local_terminal = "PEER_OUTCOME_UNCONFIRMED"
            return "LOCAL_DEADLINE_UNCONFIRMED"
        return "NO_DEADLINE_TRANSITION"

    def observe_ack(self, ack, received_ns):
        self.advance_to(received_ns)

        if list(self.validator.iter_errors(ack)):
            self.evidence_valid = False
            return "MALFORMED_CANDIDATE_ACK"

        if (ack["trialFinishRequestId"] != self.request_id or
                ack["responseToAttempt"] not in self.sent_attempts):
            return "UNCORRELATED_ACK"

        semantic = dict((key, deepcopy(ack[key])) for key in SEMANTIC_FIELDS)
        if self.local_terminal == "PEER_OUTCOME_UNCONFIRMED":
            if self.late_peer_evidence is not None:
                if semantic == self.late_peer_evidence:
                    return "IDEMPOTENT_LATE_ACK_REPLAY"
                self.evidence_valid = False
                return "LATE_ACK_SEMANTIC_CONFLICT"
            self.late_peer_evidence = semantic
            return "LATE_CORRELATED_ACK_EVIDENCE_ONLY"

        if self.semantic_ack is not None:
            if semantic == self.semantic_ack:
                return "IDEMPOTENT_TERMINAL_ACK_REPLAY"
            self.evidence_valid = False
            return "TERMINAL_ACK_SEMANTIC_CONFLICT"

        self.semantic_ack = semantic
        self.peer_terminal = semantic["reason"]
        self.local_terminal = "PEER_CONFIRMED_PROBE_COLLISION"
        return "FIRST_CORRELATED_COLLISION_ACK"

