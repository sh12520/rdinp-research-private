"""Executable profile lifecycle and drift-control reference for RDINP V0.4 draft."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import sqlite3
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Deque, Dict, Optional


Json = Dict[str, Any]


class LifecycleError(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    raw = hashlib.sha256(canonical_bytes(value)).digest()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def logical_digest(message: Json) -> str:
    projected = copy.deepcopy(message)
    projected.pop("signature", None)
    return digest(projected)


def calculate_directional_bound_ms(guarantee_profile: Json, direction: str) -> int:
    """Return the post-signature transport/receive bound B*R + D + P + 2*epsilon."""
    if direction not in {"IR", "RI"}:
        raise LifecycleError("INVALID_DIRECTION", "direction must be IR or RI")
    return (
        int(guarantee_profile[f"maxConsecutiveLosses{direction}"])
        * int(guarantee_profile[f"retryIntervalMs{direction}"])
        + int(guarantee_profile[f"maxOneWayDelayMs{direction}"])
        + int(guarantee_profile[f"maxReceiverProcessingTimeMs{direction}"])
        + 2 * int(guarantee_profile["maxClockSkewMs"])
    )


def validate_security_profile(guarantee_profile: Json) -> None:
    """Validate the security parameters that participate in deterministic admission."""
    required = (
        "securityProfileId", "signatureFormat", "signatureAlgorithm",
        "cryptoTimingEvidenceId", "keyResolutionMode",
        "maxSenderSecurityProcessingTimeMsIR", "maxSenderSecurityProcessingTimeMsRI",
        "maxCanonicalMessageBytesIR", "maxCanonicalMessageBytesRI",
    )
    missing = [name for name in required if name not in guarantee_profile]
    if missing:
        raise LifecycleError(
            "CRYPTO_PROFILE_UNAVAILABLE",
            f"guarantee Profile lacks security-bound fields: {', '.join(missing)}",
        )
    if guarantee_profile["keyResolutionMode"] != "PRELOADED_OR_BOUNDED":
        raise LifecycleError(
            "CRYPTO_PROFILE_UNAVAILABLE",
            "deterministic admission requires preloaded or separately bounded key resolution",
        )
    allowed_profiles = {
        "RDINP-JWS-ES256-JCS-2026A": ("JWS-COMPACT-DETACHED", "ES256"),
        "RDINP-JWS-ED25519-JCS-2026A": ("JWS-COMPACT-DETACHED", "Ed25519"),
        "RDINP-COSE-ES256-JCS-2026A": ("COSE-SIGN1-DETACHED", "ES256"),
        "RDINP-COSE-ED25519-JCS-2026A": ("COSE-SIGN1-DETACHED", "Ed25519"),
    }
    expected = allowed_profiles.get(guarantee_profile["securityProfileId"])
    actual = (guarantee_profile["signatureFormat"], guarantee_profile["signatureAlgorithm"])
    if expected is None or actual != expected:
        raise LifecycleError(
            "CRYPTO_PROFILE_UNAVAILABLE",
            "securityProfileId, signatureFormat and signatureAlgorithm are inconsistent",
        )
    if not str(guarantee_profile["cryptoTimingEvidenceId"]).strip():
        raise LifecycleError("CRYPTO_PROFILE_UNAVAILABLE", "crypto timing evidence identifier is empty")
    for direction in ("IR", "RI"):
        if int(guarantee_profile[f"maxSenderSecurityProcessingTimeMs{direction}"]) < 0:
            raise LifecycleError("CRYPTO_PROFILE_UNAVAILABLE", "security processing bound must be non-negative")
        if int(guarantee_profile[f"maxCanonicalMessageBytes{direction}"]) < 1:
            raise LifecycleError("CRYPTO_PROFILE_UNAVAILABLE", "canonical message-size bound must be positive")


def calculate_secure_directional_bound_ms(guarantee_profile: Json, direction: str) -> int:
    """Return S + B*R + D + P + 2*epsilon from signing start to receive processing end."""
    validate_security_profile(guarantee_profile)
    return (
        int(guarantee_profile[f"maxSenderSecurityProcessingTimeMs{direction}"])
        + calculate_directional_bound_ms(guarantee_profile, direction)
    )


def validate_canonical_message_size(guarantee_profile: Json, direction: str, size_bytes: int) -> None:
    """Reject before signing/sending when the canonical unsigned message exceeds M_X."""
    validate_security_profile(guarantee_profile)
    if direction not in {"IR", "RI"}:
        raise LifecycleError("INVALID_DIRECTION", "direction must be IR or RI")
    if size_bytes < 0:
        raise LifecycleError("MESSAGE_SIZE_LIMIT_EXCEEDED", "canonical message size cannot be negative")
    maximum = int(guarantee_profile[f"maxCanonicalMessageBytes{direction}"])
    if size_bytes > maximum:
        raise LifecycleError(
            "MESSAGE_SIZE_LIMIT_EXCEEDED",
            f"canonical unsigned message is {size_bytes} bytes; Profile limit is {maximum} bytes",
        )


def remaining_path_bound_evidence(guarantee_profile: Json, direction: str = "IR") -> Json:
    """Produce signed-OFFER evidence for the persisted receive window."""
    return {
        "formula": "B_X_R_PLUS_D_PLUS_P_PLUS_2E",
        "direction": "INITIATOR_TO_RESPONDER" if direction == "IR" else "RESPONDER_TO_INITIATOR",
        "maxConsecutiveLosses": int(guarantee_profile[f"maxConsecutiveLosses{direction}"]),
        "retryIntervalMs": int(guarantee_profile[f"retryIntervalMs{direction}"]),
        "maxOneWayDelayMs": int(guarantee_profile[f"maxOneWayDelayMs{direction}"]),
        "maxReceiverProcessingTimeMs": int(
            guarantee_profile[f"maxReceiverProcessingTimeMs{direction}"]
        ),
        "maxClockSkewMs": int(guarantee_profile["maxClockSkewMs"]),
        "calculatedBoundMs": calculate_directional_bound_ms(guarantee_profile, direction),
        "secureFormula": "S_X_PLUS_B_X_R_PLUS_D_PLUS_P_PLUS_2E",
        "maxSenderSecurityProcessingTimeMs": int(
            guarantee_profile[f"maxSenderSecurityProcessingTimeMs{direction}"]
        ),
        "maxCanonicalMessageBytes": int(guarantee_profile[f"maxCanonicalMessageBytes{direction}"]),
        "securityProfileId": guarantee_profile["securityProfileId"],
        "signatureFormat": guarantee_profile["signatureFormat"],
        "signatureAlgorithm": guarantee_profile["signatureAlgorithm"],
        "cryptoTimingEvidenceId": guarantee_profile["cryptoTimingEvidenceId"],
        "keyResolutionMode": guarantee_profile["keyResolutionMode"],
        "calculatedSecureBoundMs": calculate_secure_directional_bound_ms(guarantee_profile, direction),
        "assuranceClass": guarantee_profile["assuranceClass"],
    }


def dev_signature(sender_id: str, message_id: str) -> Json:
    raw = hashlib.sha512(f"{sender_id}|{message_id}|RDINP-V0.4-DRAFT".encode()).digest()
    return {
        "alg": "ES256",
        "kid": f"{sender_id}#profile-manager-test-key",
        "canonicalization": "JCS-RFC8785",
        "format": "JWS-COMPACT-DETACHED",
        "scope": "RDINP-PROFILE-CONTROL-V0.4-DRAFT",
        "nonce": f"nonce-{message_id}",
        "value": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="),
    }


def make_control_message(
    *,
    message_type: str,
    profile_id: str,
    profile_version: int,
    control_sequence: int,
    sender_id: str,
    recipient_id: str,
    created_at: datetime,
    effective_at: datetime,
    expires_at: datetime,
    payload: Json,
    previous_profile_digest: Optional[str],
    message_id: Optional[str] = None,
) -> Json:
    message_id = message_id or str(uuid.uuid4())
    result = {
        "protocol": "6G-RDINP",
        "version": "0.4-draft",
        "messageType": message_type,
        "messageId": message_id,
        "profileId": profile_id,
        "profileVersion": profile_version,
        "controlSequence": control_sequence,
        "sender": {
            "agentId": sender_id,
            "role": "PROFILE_CONSUMER" if message_type == "PROFILE_ACK" else "PROFILE_MANAGER",
        },
        "recipient": {
            "agentId": recipient_id,
            "role": "PROFILE_MANAGER" if message_type == "PROFILE_ACK" else "PROFILE_CONSUMER",
        },
        "createdAt": iso(created_at),
        "effectiveAt": iso(effective_at),
        "expiresAt": iso(expires_at),
        "idempotencyKey": f"{profile_id}:{message_type}:{control_sequence}",
        "previousProfileDigest": previous_profile_digest,
        "payloadDigest": digest(payload),
        "payload": payload,
    }
    result["signature"] = dev_signature(sender_id, message_id)
    return result


def make_update(
    *,
    profile_id: str,
    version: int,
    sequence: int,
    previous_digest: Optional[str],
    selected_loss_bound: int,
    now: datetime,
    valid_until: datetime,
    assurance_class: str = "LOWER_LAYER_DETERMINISTIC",
    eligible: bool = True,
    max_security_processing_ms_ir: int = 2,
    max_security_processing_ms_ri: int = 2,
    max_canonical_message_bytes_ir: int = 4096,
    max_canonical_message_bytes_ri: int = 4096,
    security_profile_id: str = "RDINP-JWS-ES256-JCS-2026A",
    signature_format: str = "JWS-COMPACT-DETACHED",
    signature_algorithm: str = "ES256",
    crypto_timing_evidence_id: str = "day25-local-wcet-envelope-v1",
) -> Json:
    guarantee_profile = {
        "maxConsecutiveLossesIR": selected_loss_bound,
        "maxConsecutiveLossesRI": selected_loss_bound,
        "maxOneWayDelayMsIR": 20,
        "maxOneWayDelayMsRI": 25,
        "retryIntervalMsIR": 25,
        "retryIntervalMsRI": 30,
        "maxReceiverProcessingTimeMsIR": 10,
        "maxReceiverProcessingTimeMsRI": 12,
        "maxClockSkewMs": 1,
        "maxSenderSecurityProcessingTimeMsIR": max_security_processing_ms_ir,
        "maxSenderSecurityProcessingTimeMsRI": max_security_processing_ms_ri,
        "maxCanonicalMessageBytesIR": max_canonical_message_bytes_ir,
        "maxCanonicalMessageBytesRI": max_canonical_message_bytes_ri,
        "securityProfileId": security_profile_id,
        "signatureFormat": signature_format,
        "signatureAlgorithm": signature_algorithm,
        "cryptoTimingEvidenceId": crypto_timing_evidence_id,
        "keyResolutionMode": "PRELOADED_OR_BOUNDED",
        "assuranceClass": assurance_class,
        "eligibleForDeterministicAdmission": eligible,
        "validUntil": iso(valid_until),
    }
    profile_digest = digest(guarantee_profile)
    payload = {
        "previousProfileVersion": None if version == 1 else version - 1,
        "profileDigest": profile_digest,
        "activationPolicy": "NEW_NEGOTIATIONS_ONLY",
        "guaranteeProfile": guarantee_profile,
        "calibrationEvidence": {
            "calibrationEvidenceId": str(uuid.uuid4()),
            "assuranceClass": assurance_class,
            "eligibleForDeterministicAdmission": eligible,
            "validUntil": iso(valid_until),
            "lowerLayerContractId": "slice-contract-001" if assurance_class == "LOWER_LAYER_DETERMINISTIC" else None,
        },
    }
    return make_control_message(
        message_type="PROFILE_UPDATE",
        profile_id=profile_id,
        profile_version=version,
        control_sequence=sequence,
        sender_id="did:example:profile-manager",
        recipient_id="did:example:resource-01",
        created_at=now,
        effective_at=now,
        expires_at=valid_until,
        payload=payload,
        previous_profile_digest=previous_digest,
    )


def make_revoke(
    *,
    profile_id: str,
    version: int,
    sequence: int,
    profile_digest: str,
    scope: str,
    now: datetime,
    reason: str = "CHANNEL_MODEL_DRIFT",
) -> Json:
    payload = {
        "revokedProfileDigest": profile_digest,
        "scope": scope,
        "reasonCode": reason,
        "observedAt": iso(now),
        "driftEvidenceDigest": digest({"profileId": profile_id, "version": version, "reason": reason}),
    }
    return make_control_message(
        message_type="PROFILE_REVOKE",
        profile_id=profile_id,
        profile_version=version,
        control_sequence=sequence,
        sender_id="did:example:profile-manager",
        recipient_id="did:example:resource-01",
        created_at=now,
        effective_at=now,
        expires_at=now + timedelta(minutes=1),
        payload=payload,
        previous_profile_digest=profile_digest,
    )


class BurstDriftDetector:
    """Advisory detector: it emits alerts but has no authority to revoke profiles."""

    def __init__(self, profile_id: str, profile_version: int, selected_bound: int, window_packets: int = 128):
        self.profile_id = profile_id
        self.profile_version = profile_version
        self.selected_bound = selected_bound
        self.window_packets = window_packets
        self.window: Deque[bool] = deque(maxlen=window_packets)
        self.current_run = 0
        self.max_observed_run = 0
        self.alerted = False

    def observe(self, lost: bool, now: datetime) -> Optional[Json]:
        self.window.append(lost)
        self.current_run = self.current_run + 1 if lost else 0
        self.max_observed_run = max(self.max_observed_run, self.current_run)
        if self.current_run > self.selected_bound and not self.alerted:
            self.alerted = True
            evidence = {
                "eventType": "PROFILE_DRIFT_ALERT",
                "profileId": self.profile_id,
                "profileVersion": self.profile_version,
                "observedAt": iso(now),
                "selectedLossBound": self.selected_bound,
                "observedConsecutiveLosses": self.current_run,
                "windowPackets": self.window_packets,
                "advisoryOnly": True,
            }
            evidence["evidenceDigest"] = digest(evidence)
            return evidence
        return None


class ProfileRegistry:
    def __init__(
        self,
        path: Path | str,
        capacity: float = 100.0,
        lower_layer_contracts: Optional[set[str]] = None,
        failpoint: Optional[str] = None,
        crash_hook: Optional[Callable[[str], None]] = None,
    ):
        self.path = str(path)
        self.lower_layer_contracts = (
            {"slice-contract-001"}
            if lower_layer_contracts is None
            else set(lower_layer_contracts)
        )
        self.failpoint = failpoint
        self.crash_hook = crash_hook
        self.connection = sqlite3.connect(self.path, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema(capacity)

    def close(self) -> None:
        self.connection.close()

    def _create_schema(self, capacity: float) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS profile_heads(
                profile_id TEXT PRIMARY KEY,
                current_version INTEGER NOT NULL,
                current_digest TEXT NOT NULL,
                last_control_sequence INTEGER NOT NULL,
                admission_open INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS profiles(
                profile_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                profile_digest TEXT NOT NULL,
                status TEXT NOT NULL,
                assurance_class TEXT NOT NULL,
                eligible_deterministic INTEGER NOT NULL,
                effective_at TEXT NOT NULL,
                valid_until TEXT NOT NULL,
                profile_json TEXT NOT NULL,
                PRIMARY KEY(profile_id,version)
            );
            CREATE TABLE IF NOT EXISTS negotiations(
                negotiation_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                pinned_version INTEGER NOT NULL,
                pinned_digest TEXT NOT NULL,
                deadline TEXT NOT NULL,
                commit_by TEXT,
                reservation_until TEXT,
                pending_revoke_scope TEXT,
                remaining_path_bound_ms INTEGER,
                amount REAL NOT NULL,
                state TEXT NOT NULL,
                commit_persisted INTEGER NOT NULL,
                FOREIGN KEY(profile_id,pinned_version) REFERENCES profiles(profile_id,version)
            );
            CREATE TABLE IF NOT EXISTS resource_ledger(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                capacity REAL NOT NULL,
                tentative REAL NOT NULL,
                committed REAL NOT NULL,
                CHECK(tentative >= 0 AND committed >= 0 AND tentative + committed <= capacity)
            );
            CREATE TABLE IF NOT EXISTS control_cache(
                message_id TEXT PRIMARY KEY,
                logical_digest TEXT NOT NULL,
                response_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log(
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                event_json TEXT NOT NULL
            );
            """
        )
        negotiation_columns = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(negotiations)")
        }
        for column in ("commit_by", "reservation_until", "pending_revoke_scope", "remaining_path_bound_ms"):
            if column not in negotiation_columns:
                column_type = "INTEGER" if column == "remaining_path_bound_ms" else "TEXT"
                self.connection.execute(f"ALTER TABLE negotiations ADD COLUMN {column} {column_type}")
        self.connection.execute(
            "UPDATE negotiations SET commit_by=deadline WHERE commit_by IS NULL"
        )
        self.connection.execute(
            "UPDATE negotiations SET reservation_until=deadline WHERE reservation_until IS NULL"
        )
        self.connection.execute(
            "INSERT OR IGNORE INTO resource_ledger(singleton,capacity,tentative,committed) VALUES(1,?,?,?)",
            (capacity, 0.0, 0.0),
        )

    def _begin(self) -> None:
        self.connection.execute("BEGIN IMMEDIATE")

    def _hit(self, name: str) -> None:
        if self.failpoint == name and self.crash_hook is not None:
            self.crash_hook(name)

    def _audit(self, event_type: str, event: Json) -> None:
        self.connection.execute(
            "INSERT INTO audit_log(event_type,event_json) VALUES(?,?)",
            (event_type, json.dumps(event, sort_keys=True)),
        )

    def _cached(self, message: Json) -> Optional[Json]:
        row = self.connection.execute(
            "SELECT logical_digest,response_json FROM control_cache WHERE message_id=?",
            (message["messageId"],),
        ).fetchone()
        if row is None:
            return None
        if row["logical_digest"] != logical_digest(message):
            raise LifecycleError("VERSION_CONFLICT", "messageId was reused with different content")
        response = json.loads(row["response_json"])
        response["payload"]["duplicate"] = True
        return response

    def _cache(self, message: Json, response: Json) -> None:
        self.connection.execute(
            "INSERT INTO control_cache(message_id,logical_digest,response_json) VALUES(?,?,?)",
            (message["messageId"], logical_digest(message), json.dumps(response, sort_keys=True)),
        )

    def _ack(self, request: Json, status: str, now: datetime, reason: Optional[str] = None) -> Json:
        head = self.connection.execute(
            "SELECT * FROM profile_heads WHERE profile_id=?", (request["profileId"],)
        ).fetchone()
        payload = {
            "requestMessageId": request["messageId"],
            "status": status,
            "duplicate": False,
            "currentVersion": head["current_version"] if head else None,
            "currentProfileDigest": head["current_digest"] if head else None,
            "reasonCode": reason,
        }
        return make_control_message(
            message_type="PROFILE_ACK",
            profile_id=request["profileId"],
            profile_version=head["current_version"] if head else request["profileVersion"],
            control_sequence=request["controlSequence"],
            sender_id=request["recipient"]["agentId"],
            recipient_id=request["sender"]["agentId"],
            created_at=now,
            effective_at=now,
            expires_at=utc(request["expiresAt"]),
            payload=payload,
            previous_profile_digest=request["payloadDigest"],
        )

    def _validate_common(self, message: Json, now: datetime, authenticated: bool) -> None:
        if not authenticated:
            raise LifecycleError("AUTHENTICATION_FAILED", "control message rejected before state mutation")
        if message["protocol"] != "6G-RDINP" or message["version"] != "0.4-draft":
            raise LifecycleError("VERSION_CONFLICT", "unsupported profile-control version")
        if message["payloadDigest"] != digest(message["payload"]):
            raise LifecycleError("DIGEST_MISMATCH", "payload digest mismatch")
        created_at = utc(message["createdAt"])
        effective_at = utc(message["effectiveAt"])
        expires_at = utc(message["expiresAt"])
        if created_at > effective_at or effective_at >= expires_at:
            raise LifecycleError("TEMPORAL_ORDER_INVALID", "expected createdAt <= effectiveAt < expiresAt")
        if now < effective_at:
            raise LifecycleError("PROFILE_NOT_YET_EFFECTIVE", "control is not yet effective")
        if now > expires_at:
            raise LifecycleError("PROFILE_CONTROL_EXPIRED", "control message expired")

    def handle_update(self, message: Json, *, now: datetime, authenticated: bool = True) -> Json:
        self._begin()
        try:
            self._validate_common(message, now, authenticated)
            cached = self._cached(message)
            if cached is not None:
                self.connection.execute("COMMIT")
                return cached
            if message["messageType"] != "PROFILE_UPDATE":
                raise LifecycleError("UNEXPECTED_MESSAGE", "expected PROFILE_UPDATE")
            head = self.connection.execute(
                "SELECT * FROM profile_heads WHERE profile_id=?", (message["profileId"],)
            ).fetchone()
            expected_version = 1 if head is None else head["current_version"] + 1
            if message["profileVersion"] != expected_version:
                raise LifecycleError("PROFILE_VERSION_NON_MONOTONIC", "profileVersion must increment by exactly one")
            if head is not None:
                if message["controlSequence"] <= head["last_control_sequence"]:
                    raise LifecycleError("CONTROL_REPLAY", "controlSequence is not monotonic")
                if message["previousProfileDigest"] != head["current_digest"]:
                    raise LifecycleError("CAUSAL_REFERENCE_MISMATCH", "previous profile digest does not match head")
            elif message["previousProfileDigest"] is not None:
                raise LifecycleError("CAUSAL_REFERENCE_MISMATCH", "initial profile must not cite a previous digest")
            self._hit("profile_update_after_validation")
            profile = message["payload"]["guaranteeProfile"]
            if message["payload"]["profileDigest"] != digest(profile):
                raise LifecycleError("DIGEST_MISMATCH", "profileDigest does not match guaranteeProfile")
            validate_security_profile(profile)
            evidence = message["payload"]["calibrationEvidence"]
            assurance = evidence["assuranceClass"]
            eligible = bool(evidence["eligibleForDeterministicAdmission"])
            if (
                profile["assuranceClass"] != assurance
                or bool(profile["eligibleForDeterministicAdmission"]) != eligible
                or utc(profile["validUntil"]) != utc(evidence["validUntil"])
            ):
                raise LifecycleError(
                    "ASSURANCE_CLASS_CONFLICT",
                    "guarantee profile and calibration evidence are inconsistent",
                )
            if assurance == "EMPIRICAL_PROBABILISTIC" and eligible:
                raise LifecycleError("ASSURANCE_CLASS_CONFLICT", "empirical evidence cannot enable deterministic admission")
            if assurance == "LOWER_LAYER_DETERMINISTIC":
                contract_id = evidence.get("lowerLayerContractId")
                if not contract_id or contract_id not in self.lower_layer_contracts:
                    raise LifecycleError(
                        "LOWER_LAYER_CONTRACT_UNAVAILABLE",
                        "deterministic profile lacks an active lower-layer contract",
                    )
            if head is not None:
                self.connection.execute(
                    "UPDATE profiles SET status='SUPERSEDED' WHERE profile_id=? AND version=?",
                    (message["profileId"], head["current_version"]),
                )
            self.connection.execute(
                "INSERT INTO profiles VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    message["profileId"], message["profileVersion"], message["payload"]["profileDigest"],
                    "ACTIVE", assurance, int(eligible), message["effectiveAt"], profile["validUntil"],
                    json.dumps(profile, sort_keys=True),
                ),
            )
            self.connection.execute(
                "INSERT INTO profile_heads VALUES(?,?,?,?,1) ON CONFLICT(profile_id) DO UPDATE SET current_version=excluded.current_version,current_digest=excluded.current_digest,last_control_sequence=excluded.last_control_sequence,admission_open=1",
                (message["profileId"], message["profileVersion"], message["payload"]["profileDigest"], message["controlSequence"]),
            )
            self._hit("profile_update_after_state_write")
            self._audit("PROFILE_UPDATE_APPLIED", {"messageId": message["messageId"], "version": message["profileVersion"]})
            response = self._ack(message, "APPLIED", now)
            self._cache(message, response)
            self._hit("profile_update_before_commit")
            self.connection.execute("COMMIT")
            self._hit("profile_update_after_commit")
            return response
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def handle_revoke(self, message: Json, *, now: datetime, authenticated: bool = True) -> Json:
        self._begin()
        try:
            self._validate_common(message, now, authenticated)
            cached = self._cached(message)
            if cached is not None:
                self.connection.execute("COMMIT")
                return cached
            if message["messageType"] != "PROFILE_REVOKE":
                raise LifecycleError("UNEXPECTED_MESSAGE", "expected PROFILE_REVOKE")
            head = self.connection.execute(
                "SELECT * FROM profile_heads WHERE profile_id=?", (message["profileId"],)
            ).fetchone()
            if head is None:
                raise LifecycleError("PROFILE_UNKNOWN", "cannot revoke an unknown profile")
            if message["controlSequence"] <= head["last_control_sequence"]:
                raise LifecycleError("CONTROL_REPLAY", "controlSequence is not monotonic")
            if message["profileVersion"] != head["current_version"]:
                raise LifecycleError("PROFILE_VERSION_NON_MONOTONIC", "revoke must target the current profile version")
            if message["payload"]["revokedProfileDigest"] != head["current_digest"]:
                raise LifecycleError("CAUSAL_REFERENCE_MISMATCH", "revoke digest does not match the current profile")
            self._hit("profile_revoke_after_validation")
            scope = message["payload"]["scope"]
            self.connection.execute(
                "UPDATE profiles SET status='REVOKED' WHERE profile_id=? AND version=?",
                (message["profileId"], message["profileVersion"]),
            )
            self.connection.execute(
                "UPDATE profile_heads SET last_control_sequence=?,admission_open=0 WHERE profile_id=?",
                (message["controlSequence"], message["profileId"]),
            )
            if scope in {"ALL_NON_COMMITTED", "EMERGENCY_ALL"}:
                rows = self.connection.execute(
                    "SELECT * FROM negotiations WHERE profile_id=? AND pinned_version=? AND commit_persisted=0 AND state='RESERVED'",
                    (message["profileId"], message["profileVersion"]),
                ).fetchall()
                released = 0.0
                for row in rows:
                    reservation_until = utc(row["reservation_until"] or row["deadline"])
                    if now > reservation_until:
                        released += row["amount"]
                        self.connection.execute(
                            "UPDATE negotiations SET state='REJECTED',pending_revoke_scope=? WHERE negotiation_id=?",
                            (scope, row["negotiation_id"]),
                        )
                    else:
                        self.connection.execute(
                            "UPDATE negotiations SET state='REVOKE_PENDING',pending_revoke_scope=? WHERE negotiation_id=?",
                            (scope, row["negotiation_id"]),
                        )
                if released:
                    self.connection.execute(
                        "UPDATE resource_ledger SET tentative=tentative-? WHERE singleton=1", (released,)
                    )
            if scope == "EMERGENCY_ALL":
                self.connection.execute(
                    "UPDATE negotiations SET state='RECOVERY_REQUIRED' WHERE profile_id=? AND pinned_version=? AND commit_persisted=1",
                    (message["profileId"], message["profileVersion"]),
                )
            self._hit("profile_revoke_after_state_write")
            self._audit("PROFILE_REVOKE_APPLIED", {"messageId": message["messageId"], "scope": scope})
            response = self._ack(message, "APPLIED", now)
            self._cache(message, response)
            self._hit("profile_revoke_before_commit")
            self.connection.execute("COMMIT")
            self._hit("profile_revoke_after_commit")
            return response
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def admit(
        self,
        negotiation_id: str,
        profile_id: str,
        *,
        deadline: datetime,
        amount: float,
        requested_assurance: str = "DETERMINISTIC",
        now: datetime,
        commit_by: Optional[datetime] = None,
        reservation_until: Optional[datetime] = None,
    ) -> Json:
        self._begin()
        try:
            head = self.connection.execute(
                "SELECT * FROM profile_heads WHERE profile_id=?", (profile_id,)
            ).fetchone()
            if head is None or not head["admission_open"]:
                raise LifecycleError("PROFILE_REVOKED", "profile is unavailable for new admissions")
            profile = self.connection.execute(
                "SELECT * FROM profiles WHERE profile_id=? AND version=?",
                (profile_id, head["current_version"]),
            ).fetchone()
            if now < utc(profile["effective_at"]):
                raise LifecycleError("PROFILE_NOT_YET_EFFECTIVE", "profile is not active")
            if deadline > utc(profile["valid_until"]):
                raise LifecycleError("PROFILE_VALIDITY_TOO_SHORT", "negotiation deadline exceeds profile validity")
            if requested_assurance == "DETERMINISTIC" and not profile["eligible_deterministic"]:
                raise LifecycleError("DETERMINISTIC_ASSURANCE_UNAVAILABLE", "profile is empirical-only")
            guarantee_profile = json.loads(profile["profile_json"])
            remaining_path_bound_ms = calculate_secure_directional_bound_ms(guarantee_profile, "IR")
            terminal_path_bound_ms = calculate_secure_directional_bound_ms(guarantee_profile, "RI")
            latest_reservation_until = deadline - timedelta(milliseconds=terminal_path_bound_ms)
            if commit_by is None and reservation_until is None:
                reservation_until = latest_reservation_until
                commit_by = reservation_until - timedelta(milliseconds=remaining_path_bound_ms)
            elif commit_by is None:
                commit_by = reservation_until - timedelta(milliseconds=remaining_path_bound_ms)
            elif reservation_until is None:
                reservation_until = commit_by + timedelta(milliseconds=remaining_path_bound_ms)
            if not (now <= commit_by <= reservation_until <= deadline):
                raise LifecycleError(
                    "TEMPORAL_ORDER_INVALID",
                    "expected now <= commitBy <= reservationUntil <= deadline",
                )
            if reservation_until < commit_by + timedelta(milliseconds=remaining_path_bound_ms):
                raise LifecycleError(
                    "RESERVATION_WINDOW_INVALID",
                    "reservationUntil does not cover the pinned IR remaining-path bound",
                )
            if reservation_until > latest_reservation_until:
                raise LifecycleError(
                    "RESERVATION_WINDOW_INVALID",
                    "reservationUntil leaves insufficient time for the terminal RI path",
                )
            ledger = self.connection.execute("SELECT * FROM resource_ledger WHERE singleton=1").fetchone()
            if ledger["capacity"] - ledger["tentative"] - ledger["committed"] < amount:
                raise LifecycleError("RESOURCE_INFEASIBLE", "insufficient capacity")
            self.connection.execute(
                "INSERT INTO negotiations(negotiation_id,profile_id,pinned_version,pinned_digest,deadline,commit_by,reservation_until,pending_revoke_scope,remaining_path_bound_ms,amount,state,commit_persisted) VALUES(?,?,?,?,?,?,?,?,?,?,?,0)",
                (
                    negotiation_id, profile_id, profile["version"], profile["profile_digest"],
                    iso(deadline), iso(commit_by), iso(reservation_until), None,
                    remaining_path_bound_ms, amount, "RESERVED",
                ),
            )
            self.connection.execute("UPDATE resource_ledger SET tentative=tentative+? WHERE singleton=1", (amount,))
            self._audit("NEGOTIATION_ADMITTED", {"negotiationId": negotiation_id, "profileVersion": profile["version"]})
            self.connection.execute("COMMIT")
            return {
                "negotiationId": negotiation_id,
                "pinnedVersion": profile["version"],
                "pinnedDigest": profile["profile_digest"],
                "commitBy": iso(commit_by),
                "reservationUntil": iso(reservation_until),
                "remainingPathBound": remaining_path_bound_evidence(guarantee_profile, "IR"),
            }
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def commit(
        self,
        negotiation_id: str,
        *,
        now: Optional[datetime] = None,
        signed_at: Optional[datetime] = None,
    ) -> None:
        self._begin()
        try:
            row = self.connection.execute(
                "SELECT * FROM negotiations WHERE negotiation_id=?", (negotiation_id,)
            ).fetchone()
            if row is None or row["state"] not in {"RESERVED", "REVOKE_PENDING"}:
                raise LifecycleError("TERMINAL_DECISION_CONFLICT", "only a live reservation may commit")
            if signed_at is not None and signed_at > utc(row["commit_by"] or row["deadline"]):
                raise LifecycleError("COMMIT_WINDOW_CLOSED", "COMMIT was signed after commitBy")
            if now is not None and now > utc(row["reservation_until"] or row["deadline"]):
                raise LifecycleError("COMMIT_WINDOW_CLOSED", "COMMIT arrived after reservationUntil")
            next_state = (
                "RECOVERY_REQUIRED"
                if row["state"] == "REVOKE_PENDING" and row["pending_revoke_scope"] == "EMERGENCY_ALL"
                else "CONFIRMED"
            )
            self.connection.execute(
                "UPDATE resource_ledger SET tentative=tentative-?,committed=committed+? WHERE singleton=1",
                (row["amount"], row["amount"]),
            )
            self._hit("profile_commit_after_ledger_write")
            self.connection.execute(
                "UPDATE negotiations SET state=?,commit_persisted=1 WHERE negotiation_id=?",
                (next_state, negotiation_id),
            )
            self._audit("NEGOTIATION_COMMITTED", {"negotiationId": negotiation_id, "state": next_state})
            self._hit("profile_commit_before_commit")
            self.connection.execute("COMMIT")
            self._hit("profile_commit_after_commit")
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def expire_pending(self, *, now: datetime) -> Json:
        """Release revoke-pending reservations only after their receive window closes."""
        self._begin()
        try:
            rows = self.connection.execute(
                "SELECT * FROM negotiations WHERE state='REVOKE_PENDING' AND commit_persisted=0"
            ).fetchall()
            expired = [
                row for row in rows
                if now > utc(row["reservation_until"] or row["deadline"])
            ]
            released = sum(row["amount"] for row in expired)
            for row in expired:
                self.connection.execute(
                    "UPDATE negotiations SET state='REJECTED' WHERE negotiation_id=?",
                    (row["negotiation_id"],),
                )
            self._hit("profile_expire_after_state_write")
            if released:
                self.connection.execute(
                    "UPDATE resource_ledger SET tentative=tentative-? WHERE singleton=1",
                    (released,),
                )
                self._audit(
                    "REVOKE_PENDING_EXPIRED",
                    {
                        "negotiationIds": [row["negotiation_id"] for row in expired],
                        "released": released,
                        "expiredAt": iso(now),
                    },
                )
            self._hit("profile_expire_before_commit")
            self.connection.execute("COMMIT")
            self._hit("profile_expire_after_commit")
            return {
                "expiredNegotiations": len(expired),
                "releasedTentative": released,
            }
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def record_drift_alert(self, alert: Json, *, authenticated_manager_action: bool = False) -> None:
        self._audit("PROFILE_DRIFT_ALERT", alert)
        if authenticated_manager_action:
            raise LifecycleError("UNEXPECTED_MESSAGE", "drift alerts cannot directly mutate lifecycle state")

    def snapshot(self) -> Json:
        head_rows = [dict(row) for row in self.connection.execute("SELECT * FROM profile_heads ORDER BY profile_id")]
        profiles = [dict(row) for row in self.connection.execute("SELECT profile_id,version,profile_digest,status,assurance_class,eligible_deterministic FROM profiles ORDER BY profile_id,version")]
        negotiations = [dict(row) for row in self.connection.execute("SELECT negotiation_id,pinned_version,pinned_digest,deadline,commit_by,reservation_until,pending_revoke_scope,remaining_path_bound_ms,state,commit_persisted,amount FROM negotiations ORDER BY negotiation_id")]
        ledger = dict(self.connection.execute("SELECT * FROM resource_ledger WHERE singleton=1").fetchone())
        audit = [dict(row) for row in self.connection.execute("SELECT audit_id,event_type,event_json FROM audit_log ORDER BY audit_id")]
        return {"heads": head_rows, "profiles": profiles, "negotiations": negotiations, "ledger": ledger, "audit": audit}
