"""Event-level validation of the Day46 replicated-resource timing formula."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from replicated_resource_timing import calculate_bounds


SCENARIOS = (
    "E01_NORMAL_ZERO_LOSS",
    "E02_NORMAL_BOUNDARY_LOSS",
    "E03_COORDINATOR_RECOVERY_ZERO_LOSS",
    "E04_COORDINATOR_RECOVERY_BOUNDARY",
    "E05_RESOURCE_RECOVERY_ZERO_LOSS",
    "E06_RESOURCE_RECOVERY_BOUNDARY",
    "E07_PROOF_ACK_LOSS_BOUNDARY",
    "E08_PROOF_MIXED_LOSS_BOUNDARY",
    "E09_PROOF_B_PLUS_ONE_BREACH",
    "E10_CLOSED_DEADLINE_RESOURCE_RECOVERY",
)


@dataclass
class Timeline:
    at_ms: int = 0
    events: list[dict] = field(default_factory=list)
    data_losses: int = 0
    ack_losses: int = 0
    message_legs: int = 0
    proof_deliveries: int = 0

    def advance(self, phase: str, event_type: str, duration_ms: int, detail: str = "") -> None:
        if duration_ms < 0:
            raise ValueError("event duration must be non-negative")
        start = self.at_ms
        self.at_ms += duration_ms
        self.events.append({
            "sequence": len(self.events) + 1, "phase": phase,
            "eventType": event_type, "startAtMs": start,
            "durationMs": duration_ms, "atMs": self.at_ms, "detail": detail,
        })


def _hop(timeline: Timeline, profile: dict, phase: str, losses: int) -> None:
    timeline.message_legs += 1
    timeline.advance(phase, "SECURITY_PROCESS", profile["maxSecurityProcessingMs"])
    for attempt in range(losses):
        timeline.data_losses += 1
        timeline.advance(phase, "WIRELESS_RETRY_TIMEOUT", profile["retryIntervalMs"], f"loss={attempt + 1}")
    timeline.advance(phase, "PROPAGATION", profile["maxOneWayDelayMs"])
    timeline.advance(phase, "MESSAGE_PROCESS", profile["maxProcessingMs"])
    timeline.advance(phase, "CLOCK_MARGIN", 2 * profile["clockErrorMs"])


def _proof(timeline: Timeline, profile: dict, label: str, losses: int, loss_kind: str) -> bool:
    """Return False when a B+1 assumption breach terminates the delivery."""
    timeline.proof_deliveries += 1
    timeline.advance(label, "PROOF_ENCODE", profile["certifiedEncodeMs"])
    bound = profile["boundedConsecutiveLosses"]
    for fragment in range(profile["proofFragments"]):
        for attempt in range(losses):
            kind = loss_kind
            if loss_kind == "MIXED":
                kind = "DATA" if attempt % 2 == 0 else "ACK"
            if kind == "ACK":
                timeline.ack_losses += 1
                event = "PROOF_ACK_RETRY_TIMEOUT"
            else:
                timeline.data_losses += 1
                event = "PROOF_DATA_RETRY_TIMEOUT"
            timeline.advance(label, event, profile["retryIntervalMs"], f"fragment={fragment}; loss={attempt + 1}")
            if attempt + 1 > bound:
                timeline.advance(label, "ASSUMPTION_BOUND_EXCEEDED", 0, f"fragment={fragment}; observed={attempt + 1}; bound={bound}")
                return False
        timeline.advance(label, "FRAGMENT_DATA_PROPAGATION", profile["maxOneWayDelayMs"], f"fragment={fragment}")
        timeline.advance(label, "FRAGMENT_DATA_PROCESS", profile["maxProcessingMs"], f"fragment={fragment}")
        timeline.advance(label, "FRAGMENT_SECURITY_PROCESS", profile["maxSecurityProcessingMs"], f"fragment={fragment}")
        timeline.advance(label, "FRAGMENT_ACK_PROPAGATION", profile["maxOneWayDelayMs"], f"fragment={fragment}")
        timeline.advance(label, "FRAGMENT_ACK_PROCESS", profile["maxProcessingMs"], f"fragment={fragment}")
        timeline.advance(label, "FRAGMENT_CLOCK_MARGIN", 2 * profile["clockErrorMs"], f"fragment={fragment}")
    timeline.advance(label, "PROOF_REASSEMBLY", profile["maxReassemblyMs"])
    timeline.advance(label, "PROOF_VERIFY", profile["certifiedVerifyMs"])
    timeline.advance(label, "PROOF_PERSIST", profile["certifiedPersistMs"])
    return True


def _initial_three_rounds(timeline: Timeline, profile: dict, losses: int) -> None:
    for phase in (
        "PROMISE_REQUEST", "PROMISE_RESPONSE", "RESOURCE_PREPARE_REQUEST",
        "RESOURCE_PREPARE_RESPONSE", "ACCEPT_REQUEST", "ACCEPT_RECEIPT_RESPONSE",
    ):
        _hop(timeline, profile, phase, losses)


def _normal(timeline: Timeline, profile: dict, hop_losses: int, proof_losses: int, proof_kind: str) -> bool:
    _initial_three_rounds(timeline, profile, hop_losses)
    if not _proof(timeline, profile, "QUORUM_PROOF_DELIVERY", proof_losses, proof_kind):
        return False
    _hop(timeline, profile, "TERMINAL_ACK", hop_losses)
    return True


def _coordinator_recovery(timeline: Timeline, profile: dict, losses: int) -> None:
    _initial_three_rounds(timeline, profile, losses)
    timeline.advance("COORDINATOR_RECOVERY", "COORDINATOR_CRASH", 0, "after CHOSEN")
    timeline.advance("COORDINATOR_RECOVERY", "COORDINATOR_RESTART", profile["restartBoundMs"])
    for phase in ("RECOVERY_PROMISE_REQUEST", "RECOVERY_PROMISE_RESPONSE",
                  "RECOVERY_ACCEPT_REQUEST", "RECOVERY_ACCEPT_RESPONSE"):
        _hop(timeline, profile, phase, losses)
    _proof(timeline, profile, "RECOVERED_QUORUM_PROOF_DELIVERY", losses, "DATA")
    _hop(timeline, profile, "TERMINAL_ACK", losses)


def _resource_recovery(timeline: Timeline, profile: dict, losses: int) -> None:
    _initial_three_rounds(timeline, profile, losses)
    _proof(timeline, profile, "INITIAL_QUORUM_PROOF_DELIVERY", losses, "DATA")
    _hop(timeline, profile, "LOST_TERMINAL_ACK_WINDOW", losses)
    timeline.advance("RESOURCE_RECOVERY", "RESOURCE_CRASH", 0, "after durable apply; response unavailable")
    timeline.advance("RESOURCE_RECOVERY", "RESOURCE_RESTART", profile["restartBoundMs"])
    _proof(timeline, profile, "REPLAYED_QUORUM_PROOF_DELIVERY", losses, "DATA")
    _hop(timeline, profile, "REPLAY_TERMINAL_ACK", losses)


def simulate(profile: dict, scenario: str, source_profile_id: str = "UNBOUND") -> dict:
    if scenario not in SCENARIOS:
        raise ValueError(f"unsupported event scenario: {scenario}")
    bounds = calculate_bounds(profile)
    b = profile["boundedConsecutiveLosses"]
    timeline = Timeline()
    path = "NORMAL"
    in_contract = True
    status = "COMMITTED"

    if scenario == "E01_NORMAL_ZERO_LOSS":
        _normal(timeline, profile, 0, 0, "DATA")
    elif scenario == "E02_NORMAL_BOUNDARY_LOSS":
        _normal(timeline, profile, b, b, "DATA")
    elif scenario == "E03_COORDINATOR_RECOVERY_ZERO_LOSS":
        path = "COORDINATOR_RECOVERY"; _coordinator_recovery(timeline, profile, 0)
    elif scenario == "E04_COORDINATOR_RECOVERY_BOUNDARY":
        path = "COORDINATOR_RECOVERY"; _coordinator_recovery(timeline, profile, b)
    elif scenario == "E05_RESOURCE_RECOVERY_ZERO_LOSS":
        path = "RESOURCE_RECOVERY"; _resource_recovery(timeline, profile, 0)
    elif scenario in {"E06_RESOURCE_RECOVERY_BOUNDARY", "E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"}:
        path = "RESOURCE_RECOVERY"; _resource_recovery(timeline, profile, b)
    elif scenario == "E07_PROOF_ACK_LOSS_BOUNDARY":
        _normal(timeline, profile, b, b, "ACK")
    elif scenario == "E08_PROOF_MIXED_LOSS_BOUNDARY":
        _normal(timeline, profile, b, b, "MIXED")
    else:
        _initial_three_rounds(timeline, profile, b)
        completed = _proof(timeline, profile, "QUORUM_PROOF_DELIVERY", b + 1, "DATA")
        if completed:
            raise AssertionError("B+1 trajectory unexpectedly completed")
        in_contract = False
        status = "ASSUMPTION_BOUND_EXCEEDED"

    path_bound = {
        "NORMAL": bounds.normal_ms,
        "COORDINATOR_RECOVERY": bounds.coordinator_recovery_ms,
        "RESOURCE_RECOVERY": bounds.resource_recovery_ms,
    }[path]
    durations_sum = sum(event["durationMs"] for event in timeline.events)
    monotone = all(
        event["sequence"] == index + 1
        and event["startAtMs"] <= event["atMs"]
        and (index == 0 or event["startAtMs"] == timeline.events[index - 1]["atMs"])
        for index, event in enumerate(timeline.events)
    )
    completed = status == "COMMITTED"
    exact_boundary = scenario == "E10_CLOSED_DEADLINE_RESOURCE_RECOVERY"
    resource_states = {
        "radio.tx": "COMMITTED" if completed else "PREPARED",
        "agent.buffer": "COMMITTED" if completed else "PREPARED",
    }
    no_false_completion = (
        (status == "COMMITTED" and set(resource_states.values()) == {"COMMITTED"})
        or (status != "COMMITTED" and "COMMITTED" not in resource_states.values())
    )
    trace_id = hashlib.sha256(
        json.dumps([profile["profileId"], source_profile_id, scenario], separators=(",", ":")).encode()
    ).hexdigest()[:24]
    return {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "REPLICATED_RESOURCE_EVENT_TRACE", "traceId": trace_id,
        "profileId": profile["profileId"], "sourceProfileId": source_profile_id,
        "scenario": scenario, "path": path, "inContract": in_contract,
        "status": status, "terminalAtMs": timeline.at_ms,
        "pathBoundMs": path_bound, "certifiedDeadlineMs": bounds.certified_deadline_ms,
        "slackToPathBoundMs": path_bound - timeline.at_ms,
        "slackToCertifiedDeadlineMs": bounds.certified_deadline_ms - timeline.at_ms,
        "messageLegs": timeline.message_legs, "proofDeliveries": timeline.proof_deliveries,
        "proofFragmentsPerDelivery": profile["proofFragments"],
        "dataLosses": timeline.data_losses, "ackLosses": timeline.ack_losses,
        "eventCount": len(timeline.events),
        "resourceStates": resource_states,
        "invariants": {
            "eventOrderMonotone": monotone,
            "componentAccountingExact": durations_sum == timeline.at_ms,
            "withinAnalyticalPathBound": (timeline.at_ms <= path_bound) if in_contract else False,
            "withinCertifiedDeadline": timeline.at_ms <= bounds.certified_deadline_ms,
            "closedBoundaryHonored": (timeline.at_ms == bounds.certified_deadline_ms) if exact_boundary else True,
            "noFalseCompletion": no_false_completion,
        },
        "events": timeline.events,
    }
