"""Deterministic virtual-time fault injector for the RDINP V0.3 reference.

Transport attempts are deliberately kept outside the signed logical message.
Every retransmission therefore carries the same messageId, payloadDigest and
canonical bytes; only this simulator's event metadata changes.
"""

from __future__ import annotations

import copy
import random
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import sys

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT / "reference"))

from rdinp_reference import (  # noqa: E402
    InitiatorSession,
    ProtocolError,
    ResponderStore,
    canonical_bytes,
    default_profile,
    iso,
    message_digest,
    utc,
)


Json = Dict[str, Any]
Receiver = Callable[[Json, datetime], Any]
BASE_TIME = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


@dataclass
class DeliveryResult:
    delivered: bool
    completed_at: datetime
    response: Any = None
    attempts: int = 0
    assumption_violated: bool = False


@dataclass
class FaultInjector:
    profile: Json
    scenario: Json
    rng: random.Random = field(init=False)
    events: List[Json] = field(default_factory=list)
    logical_ids: set = field(default_factory=set)
    physical_tx: Dict[str, int] = field(default_factory=lambda: {"IR": 0, "RI": 0})
    wire_bytes: Dict[str, int] = field(default_factory=lambda: {"IR": 0, "RI": 0})
    lost_packets: int = 0
    duplicate_deliveries: int = 0
    authentication_drops: int = 0
    stale_replays: int = 0
    assumption_violated: bool = False

    def __post_init__(self) -> None:
        self.rng = random.Random(int(self.scenario.get("seed", 1)))

    def _direction_profile(self, direction: str) -> Json:
        key = "initiatorToResponder" if direction == "IR" else "responderToInitiator"
        return self.profile[key]

    def _delay_ms(self, direction: str) -> int:
        maximum = int(self._direction_profile(direction)["maxOneWayDelayMs"])
        if self.scenario.get("delayMode", "maximum") == "maximum":
            return maximum
        return self.rng.randint(0, maximum)

    def transmit(
        self,
        message: Json,
        direction: str,
        send_at: datetime,
        receiver: Receiver,
    ) -> DeliveryResult:
        """Transmit one immutable logical message under a directional loss bound."""
        dprofile = self._direction_profile(direction)
        bound = int(dprofile["maxConsecutiveLosses"])
        retry_ms = int(dprofile["retryIntervalMs"])
        processing_ms = int(dprofile["maxReceiverProcessingTimeMs"])
        skew_ms = 2 * int(self.profile["maxClockSkewMs"])
        requested_losses = int(self.scenario.get("losses", {}).get(message["messageType"], 0))
        duplicates = int(self.scenario.get("duplicates", {}).get(message["messageType"], 0))
        frame_bytes = len(canonical_bytes(message))
        logical_digest = message_digest(message)
        self.logical_ids.add(message["messageId"])

        last_time = send_at
        for attempt in range(1, bound + 2):
            attempt_at = send_at + timedelta(milliseconds=(attempt - 1) * retry_ms)
            self.physical_tx[direction] += 1
            self.wire_bytes[direction] += frame_bytes
            lost = attempt <= requested_losses
            self.events.append(
                {
                    "event": "TRANSMIT_ATTEMPT",
                    "time": iso(attempt_at),
                    "direction": direction,
                    "messageType": message["messageType"],
                    "messageId": message["messageId"],
                    "payloadDigest": message["payloadDigest"],
                    "logicalDigest": logical_digest,
                    "attempt": attempt,
                    "bytes": frame_bytes,
                    "result": "LOST" if lost else "DELIVERED",
                }
            )
            if lost:
                self.lost_packets += 1
                last_time = attempt_at
                continue

            completed_at = attempt_at + timedelta(
                milliseconds=self._delay_ms(direction) + processing_ms + skew_ms
            )
            response = receiver(copy.deepcopy(message), completed_at)
            self.events.append(
                {
                    "event": "RECEIVER_COMPLETED",
                    "time": iso(completed_at),
                    "direction": direction,
                    "messageType": message["messageType"],
                    "messageId": message["messageId"],
                }
            )
            for duplicate_index in range(1, duplicates + 1):
                self.duplicate_deliveries += 1
                self.wire_bytes[direction] += frame_bytes
                duplicate_at = completed_at + timedelta(microseconds=duplicate_index)
                duplicate_response = receiver(copy.deepcopy(message), duplicate_at)
                self.events.append(
                    {
                        "event": "DUPLICATE_DELIVERY",
                        "time": iso(duplicate_at),
                        "direction": direction,
                        "messageType": message["messageType"],
                        "messageId": message["messageId"],
                        "idempotent": duplicate_response is not None,
                    }
                )
            return DeliveryResult(True, completed_at, response, attempt)

        violated = requested_losses > bound
        self.assumption_violated = self.assumption_violated or violated
        self.events.append(
            {
                "event": "DELIVERY_FAILED",
                "time": iso(last_time),
                "direction": direction,
                "messageType": message["messageType"],
                "messageId": message["messageId"],
                "declaredLossBound": bound,
                "configuredInitialLosses": requested_losses,
                "assumptionViolated": violated,
            }
        )
        return DeliveryResult(False, last_time, attempts=bound + 1, assumption_violated=violated)

    def inject_unauthenticated(self, message: Json, direction: str, at: datetime) -> None:
        tampered = copy.deepcopy(message)
        tampered["signature"]["value"] = "invalid-signature"
        self.authentication_drops += 1
        self.events.append(
            {
                "event": "AUTHENTICATION_DROP",
                "time": iso(at),
                "direction": direction,
                "messageType": tampered["messageType"],
                "messageId": tampered["messageId"],
                "reason": "signature verification failed before protocol dispatch",
            }
        )

    def replay_stale(self, message: Json, at: datetime, terminal_state: str) -> None:
        self.stale_replays += 1
        self.events.append(
            {
                "event": "STALE_REPLAY_DROPPED",
                "time": iso(at),
                "messageType": message["messageType"],
                "messageId": message["messageId"],
                "terminalState": terminal_state,
                "reason": "terminal state is absorbing",
            }
        )


def _responder_receiver(store: ResponderStore, kind: str) -> Receiver:
    method = {
        "PROPOSE": store.handle_propose,
        "COMMIT": store.handle_commit,
        "ABORT_REQUEST": store.handle_abort,
    }[kind]

    def receive(message: Json, now: datetime) -> Json:
        return method(message, now=now)

    return receive


def _offer_receiver(message: Json, now: datetime) -> Json:
    if message["messageType"] != "OFFER":
        raise ProtocolError("UNEXPECTED_MESSAGE", "expected OFFER")
    return {"accepted": True, "at": iso(now)}


def _terminal_receiver(initiator: InitiatorSession) -> Receiver:
    accepted_ids: set = set()

    def receive(message: Json, now: datetime) -> Json:
        if message["messageId"] in accepted_ids:
            return {"accepted": True, "duplicate": True, "at": iso(now)}
        initiator.accept_terminal(message)
        accepted_ids.add(message["messageId"])
        return {"accepted": True, "duplicate": False, "at": iso(now)}

    return receive


def _state_from_snapshot(snapshot: Json, negotiation_id: str) -> Tuple[str, str, bool]:
    negotiation = next(
        (row for row in snapshot["negotiations"] if row["negotiation_id"] == negotiation_id),
        None,
    )
    r_state = negotiation["r_state"] if negotiation else "NO_RECORD"
    ledger_state = negotiation["ledger_state"] if negotiation else "NONE"
    oversold = any(
        float(row["tentative"]) + float(row["committed"]) > float(row["capacity"])
        for row in snapshot["resources"]
    )
    return r_state, ledger_state, oversold


def run_scenario(
    scenario: Json,
    database_path: Optional[Path] = None,
    profile_override: Optional[Json] = None,
) -> Json:
    """Run one scenario with no wall-clock sleeping and return metrics plus trace."""
    profile = copy.deepcopy(profile_override) if profile_override is not None else default_profile()
    injector = FaultInjector(profile, scenario)
    base = BASE_TIME
    deadline = base + timedelta(milliseconds=int(scenario.get("deadlineMs", 1000)))
    resource_id = "edge-gpu-01"
    requested = float(scenario.get("requestedAmount", 10))
    capacity = float(scenario.get("initialCapacity", 100))
    temp_handle = None
    if database_path is None:
        temp_handle = tempfile.NamedTemporaryFile(prefix="rdinp-", suffix=".sqlite", delete=False)
        temp_handle.close()
        database_path = Path(temp_handle.name)

    store = ResponderStore(database_path)
    store.add_resource(resource_id, capacity)
    initiator = InitiatorSession.create("did:example:initiator-01", store.agent_id)
    current = base
    actual_outcome = "RECOVERY_REQUIRED"
    terminal_shared = False
    error_code: Optional[str] = None
    offer: Optional[Json] = None

    try:
        propose = initiator.propose(
            now=base,
            deadline=deadline,
            amount=requested,
            resource_id=resource_id,
            profile_override=profile,
        )

        if scenario.get("unauthenticatedInjection"):
            injector.inject_unauthenticated(propose, "IR", base)

        if "capacityBeforeOffer" in scenario:
            store.try_update_capacity(resource_id, float(scenario["capacityBeforeOffer"]))
            injector.events.append(
                {
                    "event": "CAPACITY_UPDATED",
                    "time": iso(base),
                    "resourceId": resource_id,
                    "capacity": float(scenario["capacityBeforeOffer"]),
                    "phase": "BEFORE_OFFER",
                }
            )

        delivery = injector.transmit(
            propose, "IR", current, _responder_receiver(store, "PROPOSE")
        )
        if not delivery.delivered:
            raise ProtocolError("ASSUMPTION_VIOLATED", "PROPOSE exceeded the declared loss bound")
        current = delivery.completed_at
        response = delivery.response["responseMessage"]

        if response["messageType"] == "TERMINATE":
            terminal = injector.transmit(response, "RI", current, _terminal_receiver(initiator))
            if not terminal.delivered:
                raise ProtocolError("ASSUMPTION_VIOLATED", "TERMINATE exceeded the declared loss bound")
            current = terminal.completed_at
            actual_outcome = initiator.state
            terminal_shared = True
        else:
            offer = response
            offered = injector.transmit(offer, "RI", current, _offer_receiver)
            if not offered.delivered:
                raise ProtocolError("ASSUMPTION_VIOLATED", "OFFER exceeded the declared loss bound")
            current = offered.completed_at

            if "capacityAfterOffer" in scenario:
                accepted = store.try_update_capacity(resource_id, float(scenario["capacityAfterOffer"]))
                injector.events.append(
                    {
                        "event": "CAPACITY_UPDATE_ATTEMPT",
                        "time": iso(current),
                        "resourceId": resource_id,
                        "capacity": float(scenario["capacityAfterOffer"]),
                        "phase": "AFTER_OFFER",
                        "accepted": accepted,
                    }
                )
                if not accepted:
                    injector.assumption_violated = True
                    initiator.state = "RECOVERY_REQUIRED"
                    store.mark_recovery_required(initiator.negotiation_id)
                    raise ProtocolError(
                        "RESOURCE_GUARANTEE_BREACH",
                        "capacity fell below the isolated tentative allocation",
                    )

            if scenario.get("action", "commit") == "abort":
                request = initiator.abort(offer, now=current)
                request_kind = "ABORT_REQUEST"
            else:
                request = initiator.commit(offer, now=current)
                request_kind = "COMMIT"

            request_delivery = injector.transmit(
                request, "IR", current, _responder_receiver(store, request_kind)
            )
            if not request_delivery.delivered:
                raise ProtocolError("ASSUMPTION_VIOLATED", f"{request_kind} exceeded the declared loss bound")
            current = request_delivery.completed_at
            terminal_message = request_delivery.response["responseMessage"]
            terminal = injector.transmit(
                terminal_message, "RI", current, _terminal_receiver(initiator)
            )
            if not terminal.delivered:
                raise ProtocolError("ASSUMPTION_VIOLATED", "terminal response exceeded the declared loss bound")
            current = terminal.completed_at
            actual_outcome = initiator.state
            terminal_shared = True

            if scenario.get("staleOfferAfterTerminal"):
                injector.replay_stale(offer, current + timedelta(milliseconds=1), initiator.state)

    except ProtocolError as exc:
        error_code = exc.code
        if exc.code in {"ASSUMPTION_VIOLATED", "RESOURCE_GUARANTEE_BREACH"}:
            injector.assumption_violated = True
            initiator.state = "RECOVERY_REQUIRED"
            store.mark_recovery_required(initiator.negotiation_id)
            actual_outcome = "RECOVERY_REQUIRED"
            current = deadline
        else:
            actual_outcome = initiator.state

    snapshot = store.snapshot()
    r_state, ledger_state, oversold = _state_from_snapshot(snapshot, initiator.negotiation_id)
    deadline_met = terminal_shared and current <= deadline
    metrics = {
        "scenario": scenario["name"],
        "expectedOutcome": scenario["expectedOutcome"],
        "actualOutcome": actual_outcome,
        "passed": actual_outcome == scenario["expectedOutcome"],
        "deadlineMet": deadline_met,
        "elapsedMs": int((current - base).total_seconds() * 1000),
        "iState": initiator.state,
        "rState": r_state,
        "ledgerState": ledger_state,
        "logicalMessages": len(injector.logical_ids),
        "physicalTxIR": injector.physical_tx["IR"],
        "physicalTxRI": injector.physical_tx["RI"],
        "physicalTxTotal": sum(injector.physical_tx.values()),
        "wireBytesIR": injector.wire_bytes["IR"],
        "wireBytesRI": injector.wire_bytes["RI"],
        "wireBytesTotal": sum(injector.wire_bytes.values()),
        "lostPackets": injector.lost_packets,
        "duplicateDeliveries": injector.duplicate_deliveries,
        "authenticationDrops": injector.authentication_drops,
        "staleReplays": injector.stale_replays,
        "assumptionViolated": injector.assumption_violated,
        "oversold": oversold,
        "errorCode": error_code,
    }
    result = {"metrics": metrics, "trace": injector.events, "snapshot": snapshot}
    store.close()
    if temp_handle is not None:
        try:
            Path(temp_handle.name).unlink()
        except OSError:
            pass
    return result
