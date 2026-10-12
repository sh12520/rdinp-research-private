"""Minimal executable reference for 6G-RDINP V0.3.

The module demonstrates state transitions, timing guards, idempotency and the
three responder transactions.  Signature values are deterministic test
placeholders; production JCS and asymmetric cryptography are deliberately out
of scope for this day-9 artifact.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple


Json = Dict[str, Any]


class ProtocolError(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def canonical_bytes(value: Any) -> bytes:
    """Development canonical form; not a complete RFC 8785 implementation."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = hashlib.sha256(canonical_bytes(value)).digest()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def dev_signature(agent_id: str, nonce: str) -> Json:
    raw = hashlib.sha512(f"{agent_id}|{nonce}|RDINP-V0.3-TEST-ONLY".encode("utf-8")).digest()
    return {
        "alg": "ES256",
        "kid": f"{agent_id}#test-key-1",
        "canonicalization": "JCS-RFC8785",
        "scope": "RDINP-LOGICAL-MESSAGE-V0.3",
        "nonce": nonce,
        "value": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
    }


def message_digest(message: Json) -> str:
    projected = copy.deepcopy(message)
    projected.pop("signature", None)
    return digest(projected)


def calculate_bounds(profile: Json) -> Tuple[int, int]:
    skew = int(profile["maxClockSkewMs"])

    def one(direction: Json) -> int:
        return (
            int(direction["maxConsecutiveLosses"]) * int(direction["retryIntervalMs"])
            + int(direction["maxOneWayDelayMs"])
            + int(direction["maxReceiverProcessingTimeMs"])
            + 2 * skew
        )

    return one(profile["initiatorToResponder"]), one(profile["responderToInitiator"])


def validate_admission(message: Json) -> Tuple[int, int]:
    profile = message["payload"]["guaranteeProfile"]
    expected_profile_digest = digest(profile)
    if message["payload"]["timingProfileDigest"] != expected_profile_digest:
        raise ProtocolError("TIMING_PROFILE_MISMATCH", "PROPOSE timingProfileDigest does not match the profile")

    hir, hri = calculate_bounds(profile)
    pairs = int(profile["maxRounds"]) + int(profile["maxRecoveryExchanges"]) + 1
    required_time = pairs * (hir + hri)
    available_time = int((utc(message["deadline"]) - utc(message["createdAt"])).total_seconds() * 1000)
    required_logical = 2 * pairs
    required_ir = pairs * (int(profile["initiatorToResponder"]["maxConsecutiveLosses"]) + 1)
    required_ri = pairs * (int(profile["responderToInitiator"]["maxConsecutiveLosses"]) + 1)
    if available_time < required_time:
        raise ProtocolError("DEADLINE_UNSATISFIABLE", "deadline does not cover the declared worst-case path")
    if int(profile["maxLogicalMessages"]) < required_logical:
        raise ProtocolError("MESSAGE_BUDGET_EXCEEDED", "logical-message budget is too small")
    if int(profile["maxTransmissionsIR"]) < required_ir or int(profile["maxTransmissionsRI"]) < required_ri:
        raise ProtocolError("MESSAGE_BUDGET_EXCEEDED", "directional transmission budget is too small")
    if int(profile["maxTotalTransmissions"]) < required_ir + required_ri:
        raise ProtocolError("MESSAGE_BUDGET_EXCEEDED", "total transmission budget is too small")
    return hir, hri


def make_envelope(
    *,
    message_type: str,
    negotiation_id: str,
    intent_id: str,
    sender_id: str,
    sender_role: str,
    recipient_id: str,
    recipient_role: str,
    sequence: int,
    round_number: int,
    created_at: datetime,
    expires_at: datetime,
    deadline: datetime,
    idempotency_key: str,
    previous_digest: Optional[str],
    payload: Json,
    message_id: Optional[str] = None,
) -> Json:
    result: Json = {
        "protocol": "6G-RDINP",
        "version": "0.3",
        "messageType": message_type,
        "messageId": message_id or str(uuid.uuid4()),
        "negotiationId": negotiation_id,
        "intentId": intent_id,
        "sender": {"agentId": sender_id, "role": sender_role},
        "recipient": {"agentId": recipient_id, "role": recipient_role},
        "senderSequence": sequence,
        "roundNumber": round_number,
        "createdAt": iso(created_at),
        "expiresAt": iso(expires_at),
        "deadline": iso(deadline),
        "idempotencyKey": idempotency_key,
        "previousMessageDigest": previous_digest,
        "payloadDigest": digest(payload),
        "payload": payload,
    }
    result["signature"] = dev_signature(sender_id, f"nonce-{result['messageId']}")
    return result


def default_profile() -> Json:
    profile = {
        "timingProfileId": "profile-reference-01",
        "initiatorToResponder": {
            "maxOneWayDelayMs": 20,
            "maxConsecutiveLosses": 2,
            "retryIntervalMs": 25,
            "maxReceiverProcessingTimeMs": 10,
        },
        "responderToInitiator": {
            "maxOneWayDelayMs": 25,
            "maxConsecutiveLosses": 1,
            "retryIntervalMs": 30,
            "maxReceiverProcessingTimeMs": 12,
        },
        "maxClockSkewMs": 1,
        "maxRounds": 1,
        "maxRecoveryExchanges": 0,
        "maxLogicalMessages": 4,
        "maxTransmissionsIR": 6,
        "maxTransmissionsRI": 4,
        "maxTotalTransmissions": 10,
        "maxMessageBytes": 8192,
        "securityProfile": "JCS-JWS-AUTHENTICATED-V1",
        "resourceGuaranteeModel": "LOWER_BOUND_WITH_RESERVATION",
    }
    return profile


@dataclass
class InitiatorSession:
    agent_id: str
    responder_id: str
    negotiation_id: str
    intent_id: str
    proposal_id: str
    state: str = "CREATED"
    commit_persisted: bool = False
    latest_offer: Optional[Json] = None
    profile: Optional[Json] = None

    @classmethod
    def create(cls, agent_id: str, responder_id: str) -> "InitiatorSession":
        return cls(
            agent_id=agent_id,
            responder_id=responder_id,
            negotiation_id=str(uuid.uuid4()),
            intent_id=str(uuid.uuid4()),
            proposal_id=str(uuid.uuid4()),
        )

    def propose(
        self,
        *,
        now: datetime,
        deadline: datetime,
        amount: float,
        resource_id: str,
        profile_override: Optional[Json] = None,
    ) -> Json:
        if self.state != "CREATED":
            raise ProtocolError("UNEXPECTED_MESSAGE", "PROPOSE is only valid from CREATED")
        profile = copy.deepcopy(profile_override) if profile_override is not None else default_profile()
        payload = {
            "proposal": {
                "proposalId": self.proposal_id,
                "intentVersion": 1,
                "intent": {
                    "objective": "Reserve deterministic edge-compute capacity.",
                    "executionWindow": {
                        "notBefore": iso(deadline + timedelta(seconds=1)),
                        "notAfter": iso(deadline + timedelta(seconds=10)),
                    },
                    "hardConstraints": [
                        {
                            "constraintId": "compute-minimum",
                            "resourceType": "COMPUTE",
                            "resourceId": resource_id,
                            "metric": "COMPUTE_CAPACITY",
                            "operator": "GTE",
                            "lowerBound": {"value": amount, "unit": "TOPS"},
                            "hard": True,
                        }
                    ],
                },
                "validUntil": iso(deadline),
            },
            "guaranteeProfile": profile,
            "timingProfileDigest": digest(profile),
        }
        hir, hri = calculate_bounds(profile)
        message = make_envelope(
            message_type="PROPOSE",
            negotiation_id=self.negotiation_id,
            intent_id=self.intent_id,
            sender_id=self.agent_id,
            sender_role="INITIATOR",
            recipient_id=self.responder_id,
            recipient_role="RESPONDER",
            sequence=0,
            round_number=1,
            created_at=now,
            expires_at=min(deadline, now + timedelta(milliseconds=hir + hri)),
            deadline=deadline,
            idempotency_key=f"{self.negotiation_id}:propose:1",
            previous_digest=None,
            payload=payload,
        )
        validate_admission(message)
        self.profile = copy.deepcopy(profile)
        self.state = "WAIT_RESPONSE"
        return message

    def commit(self, offer: Json, *, now: datetime) -> Json:
        if self.state != "WAIT_RESPONSE" or offer["messageType"] != "OFFER":
            raise ProtocolError("UNEXPECTED_MESSAGE", "COMMIT requires an OFFER while waiting for a response")
        if self.profile is None:
            raise ProtocolError("PROFILE_MISMATCH", "initiator has no persisted timing profile")
        profile = self.profile
        hir, _ = calculate_bounds(profile)
        commit_by = utc(offer["payload"]["commitBy"])
        reservation_until = utc(offer["payload"]["reservation"]["validUntil"])
        if now > commit_by or now + timedelta(milliseconds=hir) > reservation_until:
            raise ProtocolError("COMMIT_WINDOW_CLOSED", "COMMIT cannot be guaranteed to arrive before reservation expiry")
        payload = {
            "offerMessageId": offer["messageId"],
            "offerDigest": offer["payloadDigest"],
            "proposalId": offer["payload"]["acceptedProposalId"],
            "reservationId": offer["payload"]["reservation"]["reservationId"],
            "fencingToken": offer["payload"]["reservation"]["fencingToken"],
            "intentDigest": offer["payload"]["intentDigest"],
            "timingProfileDigest": offer["payload"]["timingProfileDigest"],
            "signedAt": iso(now),
        }
        message = make_envelope(
            message_type="COMMIT",
            negotiation_id=self.negotiation_id,
            intent_id=self.intent_id,
            sender_id=self.agent_id,
            sender_role="INITIATOR",
            recipient_id=self.responder_id,
            recipient_role="RESPONDER",
            sequence=1,
            round_number=1,
            created_at=now,
            expires_at=reservation_until,
            deadline=utc(offer["deadline"]),
            idempotency_key=f"{self.negotiation_id}:commit:1",
            previous_digest=offer["payloadDigest"],
            payload=payload,
        )
        self.commit_persisted = True
        self.state = "COMMITTING"
        self.latest_offer = copy.deepcopy(offer)
        return message

    def abort(self, offer: Json, *, now: datetime, reason: str = "PEER_ABORTED") -> Json:
        if self.commit_persisted:
            raise ProtocolError("COMMIT_CONFLICT", "ABORT is forbidden after COMMIT persistence")
        payload = {"requestId": str(uuid.uuid4()), "reasonCode": reason}
        message = make_envelope(
            message_type="ABORT_REQUEST",
            negotiation_id=self.negotiation_id,
            intent_id=self.intent_id,
            sender_id=self.agent_id,
            sender_role="INITIATOR",
            recipient_id=self.responder_id,
            recipient_role="RESPONDER",
            sequence=1,
            round_number=1,
            created_at=now,
            expires_at=utc(offer["payload"]["reservation"]["validUntil"]),
            deadline=utc(offer["deadline"]),
            idempotency_key=f"{self.negotiation_id}:abort:1",
            previous_digest=offer["payloadDigest"],
            payload=payload,
        )
        self.state = "WAIT_TERMINAL"
        return message

    def accept_terminal(self, message: Json) -> None:
        if message["messageType"] == "COMMIT_ACK" and self.state == "COMMITTING":
            self.state = "CONFIRMED"
            return
        if message["messageType"] == "TERMINATE" and not self.commit_persisted:
            self.state = message["payload"]["decision"]["outcome"]
            return
        raise ProtocolError("TERMINAL_DECISION_CONFLICT", "terminal response conflicts with initiator state")


class ResponderStore:
    def __init__(
        self,
        path: Path | str,
        agent_id: str = "did:example:resource-01",
        failpoint: Optional[str] = None,
        crash_hook: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.path = str(path)
        self.agent_id = agent_id
        self.failpoint = failpoint
        self.crash_hook = crash_hook
        self.connection = sqlite3.connect(self.path, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema()

    def close(self) -> None:
        self.connection.close()

    def _create_schema(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS resources (
                resource_id TEXT PRIMARY KEY,
                resource_type TEXT NOT NULL,
                metric TEXT NOT NULL,
                unit TEXT NOT NULL,
                capacity REAL NOT NULL CHECK(capacity >= 0),
                tentative REAL NOT NULL DEFAULT 0 CHECK(tentative >= 0),
                committed REAL NOT NULL DEFAULT 0 CHECK(committed >= 0),
                CHECK(tentative + committed <= capacity)
            );
            CREATE TABLE IF NOT EXISTS negotiations (
                negotiation_id TEXT PRIMARY KEY,
                intent_id TEXT NOT NULL,
                initiator_id TEXT NOT NULL,
                r_state TEXT NOT NULL,
                ledger_state TEXT NOT NULL,
                deadline TEXT NOT NULL,
                profile_json TEXT NOT NULL,
                profile_digest TEXT NOT NULL,
                proposal_id TEXT NOT NULL,
                offer_message_id TEXT,
                offer_payload_digest TEXT,
                reservation_id TEXT,
                commit_by TEXT,
                reservation_until TEXT,
                terminal_kind TEXT,
                terminal_response_json TEXT,
                commit_digest TEXT
            );
            CREATE TABLE IF NOT EXISTS reservations (
                reservation_id TEXT PRIMARY KEY,
                negotiation_id TEXT NOT NULL UNIQUE REFERENCES negotiations(negotiation_id),
                resource_id TEXT NOT NULL REFERENCES resources(resource_id),
                amount REAL NOT NULL CHECK(amount > 0),
                unit TEXT NOT NULL,
                fencing_token TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                valid_until TEXT NOT NULL,
                lease_valid_until TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS idempotency (
                actor TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                payload_digest TEXT NOT NULL,
                response_json TEXT NOT NULL,
                PRIMARY KEY(actor, idempotency_key)
            );
            """
        )

    def add_resource(self, resource_id: str, capacity: float, unit: str = "TOPS") -> None:
        self.connection.execute(
            "INSERT OR REPLACE INTO resources(resource_id, resource_type, metric, unit, capacity, tentative, committed) VALUES(?,?,?,?,?,?,?)",
            (resource_id, "COMPUTE", "COMPUTE_CAPACITY", unit, capacity, 0.0, 0.0),
        )

    def snapshot(self) -> Json:
        resources = [dict(row) for row in self.connection.execute("SELECT * FROM resources ORDER BY resource_id")]
        negotiations = [dict(row) for row in self.connection.execute("SELECT negotiation_id,r_state,ledger_state,terminal_kind FROM negotiations ORDER BY negotiation_id")]
        reservations = [dict(row) for row in self.connection.execute("SELECT reservation_id,negotiation_id,resource_id,amount,status FROM reservations ORDER BY reservation_id")]
        return {"resources": resources, "negotiations": negotiations, "reservations": reservations}

    def try_update_capacity(self, resource_id: str, new_capacity: float) -> bool:
        """Apply an exogenous capacity change without violating committed/tentative isolation."""
        self._begin()
        try:
            row = self.connection.execute(
                "SELECT tentative,committed FROM resources WHERE resource_id=?", (resource_id,)
            ).fetchone()
            if row is None:
                raise ProtocolError("RESOURCE_INFEASIBLE", "unknown resource")
            if new_capacity < row["tentative"] + row["committed"]:
                self.connection.execute("ROLLBACK")
                return False
            self.connection.execute(
                "UPDATE resources SET capacity=? WHERE resource_id=?", (new_capacity, resource_id)
            )
            self.connection.execute("COMMIT")
            return True
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def mark_recovery_required(self, negotiation_id: str) -> None:
        self.connection.execute(
            "UPDATE negotiations SET r_state='RECOVERY_REQUIRED' WHERE negotiation_id=? AND r_state NOT IN ('CONFIRMED','ABORTED','REJECTED')",
            (negotiation_id,),
        )

    def _begin(self) -> None:
        self.connection.execute("BEGIN IMMEDIATE")

    def _hit(self, name: str) -> None:
        if self.failpoint == name and self.crash_hook is not None:
            self.crash_hook(name)

    def _cached(self, actor: str, message: Json) -> Optional[Json]:
        row = self.connection.execute(
            "SELECT payload_digest,response_json FROM idempotency WHERE actor=? AND idempotency_key=?",
            (actor, message["idempotencyKey"]),
        ).fetchone()
        if row is None:
            return None
        if row["payload_digest"] != message["payloadDigest"]:
            raise ProtocolError("VERSION_CONFLICT", "idempotency key was reused with a different payload digest")
        response = json.loads(row["response_json"])
        response["duplicate"] = True
        return response

    def _cache(self, actor: str, message: Json, receipt: Json) -> None:
        self.connection.execute(
            "INSERT INTO idempotency(actor,idempotency_key,payload_digest,response_json) VALUES(?,?,?,?)",
            (actor, message["idempotencyKey"], message["payloadDigest"], json.dumps(receipt, sort_keys=True)),
        )

    def handle_propose(self, message: Json, *, now: datetime) -> Json:
        self._begin()
        try:
            cached = self._cached("R", message)
            if cached is not None:
                self.connection.execute("COMMIT")
                return cached
            if message["messageType"] != "PROPOSE":
                raise ProtocolError("UNEXPECTED_MESSAGE", "TX-OFFER requires PROPOSE")
            hir, hri = validate_admission(message)
            profile = message["payload"]["guaranteeProfile"]
            deadline = utc(message["deadline"])
            commit_by = deadline - timedelta(milliseconds=hir + hri)
            reservation_until = deadline - timedelta(milliseconds=hri)
            if now + timedelta(milliseconds=hri) > commit_by:
                raise ProtocolError("DEADLINE_UNSATISFIABLE", "there is no time left to deliver a usable OFFER")

            proposal = message["payload"]["proposal"]
            constraint = proposal["intent"]["hardConstraints"][0]
            resource_id = constraint["resourceId"]
            amount = float(constraint["lowerBound"]["value"])
            unit = constraint["lowerBound"]["unit"]
            resource = self.connection.execute("SELECT * FROM resources WHERE resource_id=?", (resource_id,)).fetchone()
            if resource is None or resource["capacity"] - resource["tentative"] - resource["committed"] < amount:
                response = self._tx_fail_without_reservation(message, now, "RESOURCE_INFEASIBLE")
                self._cache("R", message, response)
                self.connection.execute("COMMIT")
                return response

            reservation_id = str(uuid.uuid4())
            fencing_token = f"fence-{uuid.uuid4()}"
            offer_id = str(uuid.uuid4())
            profile_digest = message["payload"]["timingProfileDigest"]
            intent_digest = digest(proposal["intent"])
            reservation = {
                "reservationId": reservation_id,
                "proposalId": proposal["proposalId"],
                "resourceVersion": f"rv-{resource_id}-1",
                "fencingToken": fencing_token,
                "status": "TENTATIVE",
                "createdAt": iso(now),
                "validUntil": iso(reservation_until),
                "leaseValidUntil": proposal["intent"]["executionWindow"]["notAfter"],
                "allocations": [
                    {
                        "resourceId": resource_id,
                        "resourceType": resource["resource_type"],
                        "metric": resource["metric"],
                        "amount": {"value": amount, "unit": unit},
                    }
                ],
            }
            offer_payload = {
                "acceptedProposalId": proposal["proposalId"],
                "intentDigest": intent_digest,
                "resourceSnapshot": {
                    "resourceVersion": f"rv-{resource_id}-1",
                    "observedAt": iso(now),
                    "validUntil": iso(min(commit_by, now + timedelta(milliseconds=hri))),
                    "guaranteedUntil": iso(reservation_until),
                    "entries": [
                        {
                            "resourceId": resource_id,
                            "resourceType": resource["resource_type"],
                            "metric": resource["metric"],
                            "capacity": {"value": resource["capacity"], "unit": resource["unit"]},
                            "committed": {"value": resource["committed"], "unit": resource["unit"]},
                            "tentative": {"value": resource["tentative"] + amount, "unit": resource["unit"]},
                            "guaranteedAvailable": {
                                "value": resource["capacity"] - resource["committed"] - resource["tentative"] - amount,
                                "unit": resource["unit"],
                            },
                        }
                    ],
                },
                "reservation": reservation,
                "commitBy": iso(commit_by),
                "timingProfileDigest": profile_digest,
            }
            offer = make_envelope(
                message_type="OFFER",
                negotiation_id=message["negotiationId"],
                intent_id=message["intentId"],
                sender_id=self.agent_id,
                sender_role="RESPONDER",
                recipient_id=message["sender"]["agentId"],
                recipient_role="INITIATOR",
                sequence=0,
                round_number=message["roundNumber"],
                created_at=now,
                expires_at=commit_by,
                deadline=deadline,
                idempotency_key=f"{message['negotiationId']}:offer:1",
                previous_digest=message["payloadDigest"],
                payload=offer_payload,
                message_id=offer_id,
            )
            self.connection.execute(
                "INSERT INTO negotiations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    message["negotiationId"], message["intentId"], message["sender"]["agentId"],
                    "RESERVED", "TENTATIVE", message["deadline"], json.dumps(profile, sort_keys=True),
                    profile_digest, proposal["proposalId"], offer_id, offer["payloadDigest"], reservation_id,
                    iso(commit_by), iso(reservation_until), None, None, None,
                ),
            )
            self.connection.execute(
                "INSERT INTO reservations VALUES(?,?,?,?,?,?,?,?,?,?)",
                (reservation_id, message["negotiationId"], resource_id, amount, unit, fencing_token,
                 "TENTATIVE", iso(now), iso(reservation_until), reservation["leaseValidUntil"]),
            )
            self.connection.execute("UPDATE resources SET tentative=tentative+? WHERE resource_id=?", (amount, resource_id))
            receipt = {"accepted": True, "duplicate": False, "responseMessage": offer}
            self._cache("R", message, receipt)
            self.connection.execute("COMMIT")
            return receipt
        except Exception:
            self.connection.execute("ROLLBACK")
            raise

    def _tx_fail_without_reservation(self, message: Json, now: datetime, reason: str) -> Json:
        profile_digest = message["payload"]["timingProfileDigest"]
        decision = {
            "decisionId": str(uuid.uuid4()),
            "outcome": "REJECTED",
            "decisionDigest": digest({"negotiationId": message["negotiationId"], "reason": reason}),
            "reasonCode": reason,
            "decidedBy": self.agent_id,
            "decidedAt": iso(now),
            "resourceDisposition": "NONE",
            "timingProfileDigest": profile_digest,
            "proposalId": message["payload"]["proposal"]["proposalId"],
        }
        response = make_envelope(
            message_type="TERMINATE",
            negotiation_id=message["negotiationId"], intent_id=message["intentId"],
            sender_id=self.agent_id, sender_role="RESPONDER",
            recipient_id=message["sender"]["agentId"], recipient_role="INITIATOR",
            sequence=0, round_number=message["roundNumber"], created_at=now,
            expires_at=utc(message["deadline"]), deadline=utc(message["deadline"]),
            idempotency_key=f"{message['negotiationId']}:terminate:1",
            previous_digest=message["payloadDigest"], payload={"decision": decision},
        )
        proposal_id = message["payload"]["proposal"]["proposalId"]
        self.connection.execute(
            "INSERT INTO negotiations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (message["negotiationId"], message["intentId"], message["sender"]["agentId"],
             "REJECTED", "NONE", message["deadline"], json.dumps(message["payload"]["guaranteeProfile"], sort_keys=True),
             profile_digest, proposal_id, None, None, None, None, None, "TERMINATE", json.dumps(response, sort_keys=True), None),
        )
        return {"accepted": True, "duplicate": False, "responseMessage": response}

    def handle_commit(self, message: Json, *, now: datetime) -> Json:
        self._begin()
        try:
            cached = self._cached("R", message)
            if cached is not None:
                self.connection.execute("COMMIT")
                return cached
            if message["messageType"] != "COMMIT":
                raise ProtocolError("UNEXPECTED_MESSAGE", "TX-COMMIT requires COMMIT")
            negotiation = self.connection.execute("SELECT * FROM negotiations WHERE negotiation_id=?", (message["negotiationId"],)).fetchone()
            if negotiation is None:
                raise ProtocolError("CAUSAL_REFERENCE_MISMATCH", "unknown negotiation")
            if negotiation["terminal_kind"] == "COMMIT_ACK" and negotiation["commit_digest"] == message["payloadDigest"]:
                response = {"accepted": True, "duplicate": True, "responseMessage": json.loads(negotiation["terminal_response_json"])}
                self._cache("R", message, response)
                self.connection.execute("COMMIT")
                return response
            if negotiation["r_state"] != "RESERVED":
                raise ProtocolError("TERMINAL_DECISION_CONFLICT", "negotiation is no longer RESERVED")
            payload = message["payload"]
            if payload["offerMessageId"] != negotiation["offer_message_id"] or payload["offerDigest"] != negotiation["offer_payload_digest"]:
                raise ProtocolError("CAUSAL_REFERENCE_MISMATCH", "COMMIT does not bind the persisted OFFER")
            if payload["reservationId"] != negotiation["reservation_id"] or payload["timingProfileDigest"] != negotiation["profile_digest"]:
                raise ProtocolError("TIMING_PROFILE_MISMATCH", "COMMIT reservation or timing profile does not match")
            reservation = self.connection.execute("SELECT * FROM reservations WHERE reservation_id=?", (negotiation["reservation_id"],)).fetchone()
            if payload["fencingToken"] != reservation["fencing_token"]:
                raise ProtocolError("RESERVATION_CONFLICT", "fencing token mismatch")
            profile = json.loads(negotiation["profile_json"])
            hir, hri = calculate_bounds(profile)
            signed_at = utc(payload["signedAt"])
            commit_by = utc(negotiation["commit_by"])
            reservation_until = utc(negotiation["reservation_until"])
            if signed_at > commit_by or signed_at + timedelta(milliseconds=hir) > reservation_until or now > reservation_until:
                raise ProtocolError("COMMIT_WINDOW_CLOSED", "COMMIT is outside the persisted reservation window")

            self._hit("rdinp_commit_after_validation")
            self.connection.execute(
                "UPDATE resources SET tentative=tentative-?, committed=committed+? WHERE resource_id=?",
                (reservation["amount"], reservation["amount"], reservation["resource_id"]),
            )
            self._hit("rdinp_commit_after_ledger_write")
            self.connection.execute("UPDATE reservations SET status='COMMITTED' WHERE reservation_id=?", (reservation["reservation_id"],))
            committed_reservation = {
                "reservationId": reservation["reservation_id"],
                "proposalId": negotiation["proposal_id"],
                "resourceVersion": f"rv-{reservation['resource_id']}-1",
                "fencingToken": reservation["fencing_token"],
                "status": "COMMITTED",
                "createdAt": reservation["created_at"],
                "validUntil": reservation["valid_until"],
                "leaseValidUntil": reservation["lease_valid_until"],
                "allocations": [{
                    "resourceId": reservation["resource_id"], "resourceType": "COMPUTE",
                    "metric": "COMPUTE_CAPACITY", "amount": {"value": reservation["amount"], "unit": reservation["unit"]},
                }],
            }
            decision_digest = digest({"negotiationId": message["negotiationId"], "outcome": "CONFIRMED", "commit": message["payloadDigest"]})
            responder_sig = dev_signature(self.agent_id, f"nonce-cert-{message['messageId']}")
            certificate = {
                "certificateId": str(uuid.uuid4()), "negotiationId": message["negotiationId"],
                "intentId": message["intentId"], "proposalId": negotiation["proposal_id"],
                "reservationId": reservation["reservation_id"], "resourceVersion": f"rv-{reservation['resource_id']}-1",
                "intentDigest": payload["intentDigest"], "offerDigest": payload["offerDigest"],
                "commitDigest": message["payloadDigest"], "decisionDigest": decision_digest,
                "timingProfileDigest": negotiation["profile_digest"], "issuedAt": iso(now),
                "participantSignatures": [
                    {"agentId": message["sender"]["agentId"], "role": "INITIATOR", "messageDigest": message["payloadDigest"], "signature": message["signature"]},
                    {"agentId": self.agent_id, "role": "RESPONDER", "messageDigest": decision_digest, "signature": responder_sig},
                ],
            }
            ack_payload = {"commitMessageId": message["messageId"], "decision": "CONFIRMED", "reservation": committed_reservation, "certificate": certificate}
            ack = make_envelope(
                message_type="COMMIT_ACK", negotiation_id=message["negotiationId"], intent_id=message["intentId"],
                sender_id=self.agent_id, sender_role="RESPONDER", recipient_id=message["sender"]["agentId"], recipient_role="INITIATOR",
                sequence=1, round_number=message["roundNumber"], created_at=now,
                expires_at=utc(negotiation["deadline"]), deadline=utc(negotiation["deadline"]),
                idempotency_key=f"{message['negotiationId']}:ack:1", previous_digest=message["payloadDigest"], payload=ack_payload,
            )
            ack_for_storage = copy.deepcopy(ack)
            self.connection.execute(
                "UPDATE negotiations SET r_state='CONFIRMED',ledger_state='COMMITTED',terminal_kind='COMMIT_ACK',terminal_response_json=?,commit_digest=? WHERE negotiation_id=?",
                (json.dumps(ack_for_storage, sort_keys=True), message["payloadDigest"], message["negotiationId"]),
            )
            receipt = {"accepted": True, "duplicate": False, "responseMessage": ack}
            self._cache("R", message, receipt)
            self._hit("rdinp_commit_before_commit")
            self.connection.execute("COMMIT")
            self._hit("rdinp_commit_after_commit")
            return receipt
        except Exception:
            self.connection.execute("ROLLBACK")
            raise

    def handle_abort(self, message: Json, *, now: datetime) -> Json:
        self._begin()
        try:
            cached = self._cached("R", message)
            if cached is not None:
                self.connection.execute("COMMIT")
                return cached
            if message["messageType"] != "ABORT_REQUEST":
                raise ProtocolError("UNEXPECTED_MESSAGE", "TX-FAIL requires ABORT_REQUEST")
            negotiation = self.connection.execute("SELECT * FROM negotiations WHERE negotiation_id=?", (message["negotiationId"],)).fetchone()
            if negotiation is None or negotiation["r_state"] != "RESERVED":
                raise ProtocolError("TERMINAL_DECISION_CONFLICT", "only a RESERVED negotiation may abort")
            reservation = self.connection.execute("SELECT * FROM reservations WHERE reservation_id=?", (negotiation["reservation_id"],)).fetchone()
            self.connection.execute("UPDATE resources SET tentative=tentative-? WHERE resource_id=?", (reservation["amount"], reservation["resource_id"]))
            self.connection.execute("UPDATE reservations SET status='RELEASED' WHERE reservation_id=?", (reservation["reservation_id"],))
            decision = {
                "decisionId": str(uuid.uuid4()), "outcome": "ABORTED",
                "decisionDigest": digest({"negotiationId": message["negotiationId"], "outcome": "ABORTED"}),
                "reasonCode": message["payload"]["reasonCode"], "decidedBy": self.agent_id,
                "decidedAt": iso(now), "proposalId": negotiation["proposal_id"],
                "reservationId": reservation["reservation_id"], "resourceDisposition": "RELEASED",
                "timingProfileDigest": negotiation["profile_digest"],
            }
            terminate = make_envelope(
                message_type="TERMINATE", negotiation_id=message["negotiationId"], intent_id=message["intentId"],
                sender_id=self.agent_id, sender_role="RESPONDER", recipient_id=message["sender"]["agentId"], recipient_role="INITIATOR",
                sequence=1, round_number=message["roundNumber"], created_at=now,
                expires_at=utc(negotiation["deadline"]), deadline=utc(negotiation["deadline"]),
                idempotency_key=f"{message['negotiationId']}:terminate:1", previous_digest=message["payloadDigest"],
                payload={"abortRequestId": message["payload"]["requestId"], "decision": decision},
            )
            self.connection.execute(
                "UPDATE negotiations SET r_state='ABORTED',ledger_state='RELEASED',terminal_kind='TERMINATE',terminal_response_json=? WHERE negotiation_id=?",
                (json.dumps(terminate, sort_keys=True), message["negotiationId"]),
            )
            receipt = {"accepted": True, "duplicate": False, "responseMessage": terminate}
            self._cache("R", message, receipt)
            self.connection.execute("COMMIT")
            return receipt
        except Exception:
            self.connection.execute("ROLLBACK")
            raise


def without_internal_context(message: Json) -> Json:
    result = copy.deepcopy(message)
    result.pop("_contextProfile", None)
    return result
