#!/usr/bin/env python3
"""Deterministic executable reference for the Day60 composition semantics.

This is not the kernel experiment.  It is the Phase-B1 executable state
machine used to lock application/resource behavior before namespace wiring.
"""

from __future__ import print_function

import hashlib
import json

from composition_oracle import expected_trial


ZERO = {"cpuMilli": 0, "bandwidthKbps": 0}
REQUESTED = {"cpuMilli": 3000, "bandwidthKbps": 12000}


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _copy_vector(value):
    return {"cpuMilli": value["cpuMilli"], "bandwidthKbps": value["bandwidthKbps"]}


class CompositionRuntime(object):
    def __init__(self, plan):
        self.plan = dict(plan)
        self.events = []
        self.logical_ns = 0
        self.current_epoch = 1
        self.state = "AVAILABLE"
        self.tentative = _copy_vector(ZERO)
        self.committed = _copy_vector(ZERO)
        self.intent_effect_count = 0
        self.commit_effect_count = 0
        self.reject_effect_count = 0
        self.release_effect_count = 0
        self.epoch_transition_count = 0
        self.server_observed = False
        self.cached_intent = None
        self.cached_terminal = None
        self.pcap_records = 0

    def emit(self, event, **values):
        self.logical_ns += 1
        row = {
            "sequence": len(self.events) + 1,
            "logicalNs": self.logical_ns,
            "event": event,
            "trialId": self.plan["trialId"],
        }
        row.update(values)
        self.events.append(row)
        return row

    def transition_epoch(self, phase):
        if self.current_epoch != 1:
            raise ValueError("resource epoch may change exactly once")
        self.current_epoch = 2
        self.epoch_transition_count += 1
        self.emit("RESOURCE_EPOCH_UPDATED", phase=phase, resourceEpoch=2)

    def handle_intent(self, replay):
        self.server_observed = True
        self.emit("SERVER_INTENT_RECEIVED", replay=replay)
        if self.cached_intent is not None:
            self.emit(
                "DUPLICATE_INTENT_REPLAY",
                decisionDigest=self.cached_intent["decisionDigest"],
            )
            return self.cached_intent

        self.intent_effect_count += 1
        if self.plan["epochChangePosition"] == "BEFORE_RESERVE":
            core = {
                "trialId": self.plan["trialId"],
                "terminalState": "RESOURCE_REJECTED",
                "reason": "RESOURCE_EPOCH_CHANGED_INFEASIBLE",
                "resourceEpoch": self.current_epoch,
                "reservationId": None,
            }
            self.cached_intent = {
                "messageType": "RESOURCE_REJECT",
                "terminalState": core["terminalState"],
                "reason": core["reason"],
                "evaluatedResourceEpoch": self.current_epoch,
                "currentResourceEpoch": self.current_epoch,
                "reservationId": None,
                "decisionDigest": digest(core),
            }
            self.state = "REJECTED"
            self.reject_effect_count += 1
            self.emit(
                "RESOURCE_REJECTED",
                reason=core["reason"],
                resourceEpoch=self.current_epoch,
                decisionDigest=self.cached_intent["decisionDigest"],
            )
            return self.cached_intent

        reservation_id = "res-" + self.plan["trialId"]
        core = {
            "trialId": self.plan["trialId"],
            "resourceEpoch": self.current_epoch,
            "reservationId": reservation_id,
            "fencingToken": 1,
            "reservedResources": REQUESTED,
        }
        self.cached_intent = {
            "messageType": "RESOURCE_OFFER",
            "terminalState": None,
            "reason": None,
            "evaluatedResourceEpoch": self.current_epoch,
            "currentResourceEpoch": self.current_epoch,
            "reservationId": reservation_id,
            "fencingToken": 1,
            "decisionDigest": digest(core),
        }
        self.state = "RESERVED"
        self.tentative = _copy_vector(REQUESTED)
        self.emit(
            "RESERVATION_CREATED",
            resourceEpoch=1,
            reservationId=reservation_id,
            decisionDigest=self.cached_intent["decisionDigest"],
        )
        self.transition_epoch("AFTER_RESERVE")
        self.state = "REVOKE_PENDING"
        self.emit(
            "REVOKE_PENDING",
            reservationId=reservation_id,
            reservationEpoch=1,
            currentResourceEpoch=2,
        )
        return self.cached_intent

    def handle_commit(self, replay):
        self.emit("SERVER_COMMIT_RECEIVED", replay=replay)
        if self.cached_intent is None or self.cached_intent["messageType"] != "RESOURCE_OFFER":
            raise ValueError("commit without an offer")
        if self.cached_terminal is not None:
            self.emit(
                "DUPLICATE_COMMIT_REPLAY",
                decisionDigest=self.cached_terminal["decisionDigest"],
            )
            return self.cached_terminal

        self.commit_effect_count += 1
        self.tentative = _copy_vector(ZERO)
        self.committed = _copy_vector(REQUESTED)
        self.state = "CONFIRMED"
        self.cached_terminal = {
            "messageType": "TERMINAL_RECEIPT",
            "terminalState": "RESOURCE_COMMITTED",
            "reason": "COMMIT_APPLIED",
            "evaluatedResourceEpoch": 1,
            "currentResourceEpoch": self.current_epoch,
            "reservationId": self.cached_intent["reservationId"],
            "decisionDigest": self.cached_intent["decisionDigest"],
        }
        self.emit(
            "COMMIT_APPLIED",
            reservationId=self.cached_intent["reservationId"],
            decisionDigest=self.cached_intent["decisionDigest"],
        )
        return self.cached_terminal

    def expire_reservation(self):
        if self.state not in ("RESERVED", "REVOKE_PENDING"):
            raise ValueError("no reservation is available to expire")
        self.tentative = _copy_vector(ZERO)
        self.state = "EXPIRED"
        self.release_effect_count += 1
        self.emit(
            "RESERVATION_EXPIRED",
            reservationId=self.cached_intent["reservationId"],
            currentResourceEpoch=self.current_epoch,
        )

    def account_attempt(self, attempt, dropped):
        direction = self.plan["lossDirection"]
        if direction == "REQUEST":
            if dropped:
                self.pcap_records += 1
                self.emit("REQUEST_DROPPED", attempt=attempt)
                return None
            self.pcap_records += 2
            response = self.handle_intent(replay=self.cached_intent is not None)
            self.pcap_records += 2
            self.emit("INTENT_RESPONSE_DELIVERED", attempt=attempt, messageType=response["messageType"])
            return response

        self.pcap_records += 2
        response = self.handle_intent(replay=self.cached_intent is not None)
        if dropped:
            self.pcap_records += 1
            self.emit("RESPONSE_DROPPED", attempt=attempt, messageType=response["messageType"])
            return None
        self.pcap_records += 2
        self.emit("INTENT_RESPONSE_DELIVERED", attempt=attempt, messageType=response["messageType"])
        return response

    def run(self):
        self.emit("TRIAL_STARTED", contractCase=self.plan["contractCase"])
        if self.plan["epochChangePosition"] == "BEFORE_RESERVE":
            self.transition_epoch("BEFORE_RESERVE")

        response = None
        drop_count = self.plan["dropCount"]
        for attempt in range(1, self.plan["maxAttempts"] + 1):
            self.emit("CLIENT_INTENT_ATTEMPT", attempt=attempt)
            response = self.account_attempt(attempt, attempt <= drop_count)
            if response is not None:
                break

        if response is None:
            terminal = "ASSUMPTION_BOUND_EXCEEDED"
            reason = "LOSS_BOUND_EXCEEDED"
            self.emit(
                "CLIENT_TERMINAL",
                terminalState=terminal,
                reason=reason,
                atMs=self.plan["responseGuardMs"],
            )
            if self.state in ("RESERVED", "REVOKE_PENDING"):
                self.expire_reservation()
        else:
            # One deliberate identical intent replay, after the calibrated
            # burst token bucket has been exhausted.
            self.pcap_records += 4
            replay_response = self.handle_intent(replay=True)
            if replay_response != response:
                raise ValueError("intent replay changed the cached response")
            self.emit(
                "CLIENT_INTENT_REPLAY_ACCEPTED",
                decisionDigest=response["decisionDigest"],
            )

            if response["messageType"] == "RESOURCE_REJECT":
                terminal = "RESOURCE_REJECTED"
                reason = response["reason"]
                self.emit(
                    "CLIENT_TERMINAL",
                    terminalState=terminal,
                    reason=reason,
                    decisionDigest=response["decisionDigest"],
                )
            else:
                first_terminal = self.handle_commit(replay=False)
                self.pcap_records += 4
                duplicate_terminal = self.handle_commit(replay=True)
                self.pcap_records += 4
                if first_terminal != duplicate_terminal:
                    raise ValueError("commit replay changed the terminal receipt")
                terminal = first_terminal["terminalState"]
                reason = first_terminal["reason"]
                self.emit(
                    "CLIENT_TERMINAL",
                    terminalState=terminal,
                    reason=reason,
                    decisionDigest=first_terminal["decisionDigest"],
                )

        return self.result(terminal, reason)

    def result(self, terminal, reason):
        return {
            "trialId": self.plan["trialId"],
            "terminalState": terminal,
            "reason": reason,
            "resourceState": self.state,
            "currentResourceEpoch": self.current_epoch,
            "tentative": _copy_vector(self.tentative),
            "committed": _copy_vector(self.committed),
            "intentEffectCount": self.intent_effect_count,
            "commitEffectCount": self.commit_effect_count,
            "rejectEffectCount": self.reject_effect_count,
            "releaseEffectCount": self.release_effect_count,
            "epochTransitionCount": self.epoch_transition_count,
            "serverObserved": self.server_observed,
            "pcapPacketCount": self.pcap_records,
            "terminalAtOrBeforeMs": self.plan["terminalDeadlineMs"],
            "events": self.events,
        }


def validate_result(plan, result):
    errors = []
    expected = expected_trial(
        plan["B"],
        plan["epochChangePosition"],
        plan["lossDirection"],
        plan["contractCase"],
        plan["replicate"],
        plan["clientPort"],
    )
    for field in ("trialId", "expectedOutcome", "expectedReason", "expectedPcapPacketCount"):
        if plan.get(field) != expected[field]:
            errors.append("plan-oracle:{0}".format(field))

    if result.get("terminalState") != plan["expectedOutcome"]:
        errors.append("terminal-state")
    if result.get("reason") != plan["expectedReason"]:
        errors.append("terminal-reason")
    if result.get("pcapPacketCount") != plan["expectedPcapPacketCount"]:
        errors.append("pcap-packet-count")
    expected_observed = plan["serverObservationRequired"] == "true"
    if result.get("serverObserved") != expected_observed:
        errors.append("server-observation")
    expected_transition = plan["expectedEpochTransition"] == "true"
    if (result.get("epochTransitionCount") == 1) != expected_transition:
        errors.append("epoch-transition")
    if result.get("epochTransitionCount") not in (0, 1):
        errors.append("epoch-transition-count")

    effect = plan["expectedResourceEffect"]
    expected_counts = {
        "NONE": (0, 0, 0, 0),
        "REJECT_ONCE": (1, 0, 1, 0),
        "RESERVE_COMMIT_ONCE": (1, 1, 0, 0),
        "RESERVE_EXPIRE_ONCE": (1, 0, 0, 1),
    }[effect]
    observed_counts = (
        result.get("intentEffectCount"),
        result.get("commitEffectCount"),
        result.get("rejectEffectCount"),
        result.get("releaseEffectCount"),
    )
    if observed_counts != expected_counts:
        errors.append("resource-effect-counts")

    if result.get("tentative") != ZERO:
        errors.append("orphan-tentative-resource")
    should_commit = effect == "RESERVE_COMMIT_ONCE"
    if should_commit and result.get("committed") != REQUESTED:
        errors.append("missing-committed-resource")
    if not should_commit and result.get("committed") != ZERO:
        errors.append("unexpected-committed-resource")
    if result.get("terminalAtOrBeforeMs", 10 ** 9) > plan["terminalDeadlineMs"]:
        errors.append("terminal-deadline")
    return errors


def execute_trial(plan):
    runtime = CompositionRuntime(plan)
    result = runtime.run()
    result["errors"] = validate_result(plan, result)
    result["valid"] = not result["errors"]
    return result

