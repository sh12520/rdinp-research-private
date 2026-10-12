"""Persistent decision-log reference for RDINP deadline-bounded certified 2PC."""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable

from profile_lifecycle import LifecycleError, iso, utc


Json = Dict[str, Any]


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def certificate_digest(certificate: Json) -> str:
    projected = copy.deepcopy(certificate)
    projected.pop("signature", None)
    projected.pop("certificateDigest", None)
    return digest(projected)


class DistributedDecisionLog:
    def __init__(self, path: str | Path = ":memory:"):
        self.connection = sqlite3.connect(str(path), timeout=10, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA busy_timeout=10000")
        if str(path) != ":memory:":
            self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS distributed_transactions(
            transaction_id TEXT PRIMARY KEY, bundle_digest TEXT NOT NULL,
            participant_set_digest TEXT NOT NULL, participants_json TEXT NOT NULL,
            coordinator_epoch INTEGER NOT NULL, decision_by TEXT NOT NULL,
            terminal_guard TEXT NOT NULL, decision TEXT, certificate_json TEXT
        );
        CREATE TABLE IF NOT EXISTS prepare_votes(
            transaction_id TEXT NOT NULL, participant_id TEXT NOT NULL,
            vote TEXT NOT NULL, prepare_digest TEXT NOT NULL, state TEXT NOT NULL,
            PRIMARY KEY(transaction_id,participant_id)
        );
        """)

    def close(self) -> None:
        self.connection.close()

    def create_transaction(
        self, *, transaction_id: str, bundle_digest: str, participants: Iterable[str],
        coordinator_epoch: int, decision_by: datetime, terminal_guard: datetime,
    ) -> Json:
        ordered = sorted(set(participants))
        if len(ordered) < 2 or coordinator_epoch < 1 or decision_by >= terminal_guard:
            raise LifecycleError("DISTRIBUTED_PROFILE_UNAVAILABLE", "invalid participants, epoch or decision window")
        participant_digest = digest(ordered)
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            existing = self.connection.execute("SELECT * FROM distributed_transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
            identity = (bundle_digest, participant_digest, coordinator_epoch, iso(decision_by), iso(terminal_guard))
            if existing:
                stored = (existing["bundle_digest"], existing["participant_set_digest"], existing["coordinator_epoch"], existing["decision_by"], existing["terminal_guard"])
                if stored != identity:
                    raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "transactionId reused with different immutable fields")
            else:
                self.connection.execute("INSERT INTO distributed_transactions VALUES(?,?,?,?,?,?,?,NULL,NULL)", (
                    transaction_id, bundle_digest, participant_digest, json.dumps(ordered), coordinator_epoch,
                    iso(decision_by), iso(terminal_guard),
                ))
            self.connection.execute("COMMIT")
            return {"transactionId": transaction_id, "participantSetDigest": participant_digest}
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def record_vote(
        self, transaction_id: str, *, participant_id: str, vote: str,
        prepare_digest: str, now: datetime, authenticated: bool = True,
    ) -> None:
        if not authenticated:
            raise LifecycleError("AUTHENTICATION_FAILED", "prepare vote is not authenticated")
        if vote not in {"PREPARED", "NO"} or not prepare_digest:
            raise LifecycleError("SCHEMA_VALIDATION_FAILED", "invalid prepare vote")
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            tx = self.connection.execute("SELECT * FROM distributed_transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
            if tx is None or participant_id not in json.loads(tx["participants_json"]):
                raise LifecycleError("PARTICIPANT_SET_MISMATCH", "vote participant is not pinned")
            if now >= utc(tx["decision_by"]):
                raise LifecycleError("PREPARE_WINDOW_CLOSED", "vote arrived after decisionBy")
            existing = self.connection.execute("SELECT * FROM prepare_votes WHERE transaction_id=? AND participant_id=?", (transaction_id, participant_id)).fetchone()
            if existing and (existing["vote"] != vote or existing["prepare_digest"] != prepare_digest):
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "participant changed its signed vote")
            if not existing:
                self.connection.execute("INSERT INTO prepare_votes VALUES(?,?,?,?,?)", (transaction_id, participant_id, vote, prepare_digest, vote))
            self.connection.execute("COMMIT")
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def _persist_decision(self, tx: sqlite3.Row, decision: str, now: datetime, reason: str) -> Json:
        votes = self.connection.execute("SELECT * FROM prepare_votes WHERE transaction_id=? ORDER BY participant_id", (tx["transaction_id"],)).fetchall()
        certificate = {
            "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "DECISION_CERTIFICATE",
            "transactionId": tx["transaction_id"], "decisionId": str(uuid.uuid4()),
            "bundleDigest": tx["bundle_digest"], "participantSetDigest": tx["participant_set_digest"],
            "decision": decision, "coordinatorEpoch": tx["coordinator_epoch"],
            "decidedAt": iso(now), "decisionBy": tx["decision_by"],
            "terminalGuard": tx["terminal_guard"], "reasonCode": reason,
            "prepareCertificateDigests": [row["prepare_digest"] for row in votes],
        }
        certificate["certificateDigest"] = certificate_digest(certificate)
        certificate["signature"] = {
            "alg": "ES256", "kid": "did:example:decision-authority#test-key",
            "canonicalization": "JCS-RFC8785", "format": "JWS-COMPACT-DETACHED",
            "scope": "RDINP-DISTRIBUTED-DECISION-V0.4-DRAFT",
            "nonce": f"decision-{certificate['decisionId']}", "value": hashlib.sha512(canonical(certificate)).hexdigest(),
        }
        encoded = json.dumps(certificate, ensure_ascii=False, sort_keys=True)
        updated = self.connection.execute(
            "UPDATE distributed_transactions SET decision=?,certificate_json=? WHERE transaction_id=? AND decision IS NULL",
            (decision, encoded, tx["transaction_id"]),
        ).rowcount
        if not updated:
            current = self.connection.execute("SELECT certificate_json FROM distributed_transactions WHERE transaction_id=?", (tx["transaction_id"],)).fetchone()
            return json.loads(current["certificate_json"])
        return certificate

    def decide(self, transaction_id: str, *, now: datetime) -> Json:
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            tx = self.connection.execute("SELECT * FROM distributed_transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
            if tx is None:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "unknown transaction")
            if tx["decision"]:
                certificate = json.loads(tx["certificate_json"])
            elif now >= utc(tx["decision_by"]):
                certificate = self._persist_decision(tx, "ABORT", now, "DECISION_CUTOFF_REACHED")
            else:
                votes = self.connection.execute("SELECT vote FROM prepare_votes WHERE transaction_id=?", (transaction_id,)).fetchall()
                participants = json.loads(tx["participants_json"])
                if any(row["vote"] == "NO" for row in votes):
                    certificate = self._persist_decision(tx, "ABORT", now, "PARTICIPANT_REJECTED")
                elif len(votes) == len(participants) and all(row["vote"] == "PREPARED" for row in votes):
                    certificate = self._persist_decision(tx, "COMMIT", now, "ALL_PARTICIPANTS_PREPARED")
                else:
                    raise LifecycleError("DECISION_NOT_YET_AVAILABLE", "not all pinned participants have voted")
            self.connection.execute("COMMIT")
            return certificate
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def recover(self, transaction_id: str, *, now: datetime) -> Json:
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            tx = self.connection.execute("SELECT * FROM distributed_transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
            if tx is None:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "unknown transaction")
            if tx["decision"]:
                certificate = json.loads(tx["certificate_json"])
            elif now >= utc(tx["decision_by"]):
                certificate = self._persist_decision(tx, "ABORT", now, "PRESUMED_ABORT_AFTER_CUTOFF")
            else:
                raise LifecycleError("DECISION_NOT_YET_AVAILABLE", "recovery cannot presume abort before decisionBy")
            self.connection.execute("COMMIT")
            return certificate
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def apply_certificate(self, transaction_id: str, participant_id: str, certificate: Json, *, authenticated: bool = True) -> str:
        if not authenticated or certificate.get("certificateDigest") != certificate_digest(certificate):
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "decision certificate authentication or digest failed")
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            tx = self.connection.execute("SELECT * FROM distributed_transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
            if tx is None or participant_id not in json.loads(tx["participants_json"]):
                raise LifecycleError("PARTICIPANT_SET_MISMATCH", "participant is not pinned")
            expected = (transaction_id, tx["bundle_digest"], tx["participant_set_digest"], tx["coordinator_epoch"], tx["decision_by"], tx["terminal_guard"])
            actual = (certificate.get("transactionId"), certificate.get("bundleDigest"), certificate.get("participantSetDigest"), certificate.get("coordinatorEpoch"), certificate.get("decisionBy"), certificate.get("terminalGuard"))
            if actual != expected or certificate.get("decision") not in {"COMMIT", "ABORT"}:
                raise LifecycleError("DECISION_CERTIFICATE_INVALID", "certificate does not match pinned transaction")
            local = self.connection.execute("SELECT * FROM prepare_votes WHERE transaction_id=? AND participant_id=?", (transaction_id, participant_id)).fetchone()
            if local is None:
                raise LifecycleError("PARTICIPANT_SET_MISMATCH", "participant has no local vote")
            target = "COMMITTED" if certificate["decision"] == "COMMIT" else "ABORTED"
            if local["state"] in {"COMMITTED", "ABORTED"} and local["state"] != target:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "participant already applied the opposite decision")
            self.connection.execute("UPDATE prepare_votes SET state=? WHERE transaction_id=? AND participant_id=?", (target, transaction_id, participant_id))
            self.connection.execute("COMMIT")
            return target
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def mark_terminal_guard(self, transaction_id: str, participant_id: str, *, now: datetime) -> str:
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            tx = self.connection.execute("SELECT * FROM distributed_transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
            if tx is None or now < utc(tx["terminal_guard"]):
                raise LifecycleError("DECISION_NOT_YET_AVAILABLE", "terminal guard has not been reached")
            row = self.connection.execute("SELECT * FROM prepare_votes WHERE transaction_id=? AND participant_id=?", (transaction_id, participant_id)).fetchone()
            if row is None:
                raise LifecycleError("PARTICIPANT_SET_MISMATCH", "participant has no local vote")
            if row["state"] == "PREPARED":
                self.connection.execute("UPDATE prepare_votes SET state='RECOVERY_REQUIRED' WHERE transaction_id=? AND participant_id=?", (transaction_id, participant_id))
                state = "RECOVERY_REQUIRED"
            else:
                state = row["state"]
            self.connection.execute("COMMIT")
            return state
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def snapshot(self) -> Json:
        return {
            "transactions": [dict(row) for row in self.connection.execute("SELECT * FROM distributed_transactions ORDER BY transaction_id")],
            "votes": [dict(row) for row in self.connection.execute("SELECT * FROM prepare_votes ORDER BY transaction_id,participant_id")],
        }
