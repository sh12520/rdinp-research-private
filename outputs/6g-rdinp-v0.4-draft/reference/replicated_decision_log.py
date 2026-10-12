"""Three-replica executable contract for an RDINP single-decision log.

This is a deterministic promise/accept/learn model for research fault injection,
not a production consensus implementation.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from distributed_bundle_commit import canonical, certificate_digest
from profile_lifecycle import LifecycleError


Json = Dict[str, Any]
QUORUM = 2


class ReplicationInterrupted(RuntimeError):
    def __init__(self, phase: str, acknowledgements: int):
        super().__init__(f"replication interrupted after {acknowledgements} {phase} acknowledgements")
        self.phase = phase
        self.acknowledgements = acknowledgements


@dataclass(frozen=True)
class AcceptedValue:
    ballot: int
    certificate: Json


@dataclass(frozen=True)
class EpochLease:
    transaction_id: str
    ballot: int
    promised_by: tuple[str, ...]
    inherited: Optional[Json]


class ReplicaNode:
    def __init__(self, replica_id: str, path: Path):
        self.replica_id = replica_id
        self.path = path
        self.connection = sqlite3.connect(str(path), timeout=10, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA busy_timeout=10000")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS promises(
            transaction_id TEXT PRIMARY KEY,
            promised_ballot INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS accepted_values(
            transaction_id TEXT PRIMARY KEY,
            accepted_ballot INTEGER NOT NULL,
            certificate_digest TEXT NOT NULL,
            certificate_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS learned_values(
            transaction_id TEXT PRIMARY KEY,
            certificate_digest TEXT NOT NULL,
            certificate_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS learn_evidence(
            transaction_id TEXT PRIMARY KEY,
            accepted_by_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS accept_receipts(
            transaction_id TEXT PRIMARY KEY,
            accepted_ballot INTEGER NOT NULL,
            certificate_digest TEXT NOT NULL,
            receipt_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS learn_receipts(
            transaction_id TEXT PRIMARY KEY,
            receipts_json TEXT NOT NULL
        );
        """)

    def close(self) -> None:
        self.connection.close()

    def max_ballot(self, transaction_id: str) -> int:
        promised = self.connection.execute(
            "SELECT promised_ballot FROM promises WHERE transaction_id=?", (transaction_id,)
        ).fetchone()
        accepted = self.connection.execute(
            "SELECT accepted_ballot FROM accepted_values WHERE transaction_id=?", (transaction_id,)
        ).fetchone()
        return max(promised[0] if promised else 0, accepted[0] if accepted else 0)

    def promise(self, transaction_id: str, ballot: int) -> Optional[AcceptedValue]:
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            row = self.connection.execute(
                "SELECT promised_ballot FROM promises WHERE transaction_id=?", (transaction_id,)
            ).fetchone()
            if row and ballot < row[0]:
                raise LifecycleError("COORDINATOR_EPOCH_FENCED", "ballot is lower than the durable promise")
            self.connection.execute(
                "INSERT INTO promises(transaction_id,promised_ballot) VALUES(?,?) "
                "ON CONFLICT(transaction_id) DO UPDATE SET promised_ballot=excluded.promised_ballot",
                (transaction_id, ballot),
            )
            accepted = self.connection.execute(
                "SELECT accepted_ballot,certificate_json FROM accepted_values WHERE transaction_id=?",
                (transaction_id,),
            ).fetchone()
            self.connection.execute("COMMIT")
            return AcceptedValue(accepted[0], json.loads(accepted[1])) if accepted else None
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def accept(self, transaction_id: str, ballot: int, certificate: Json, receipt: Optional[Json] = None) -> bool:
        encoded = json.dumps(certificate, ensure_ascii=False, sort_keys=True)
        cert_digest = certificate["certificateDigest"]
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            promised = self.connection.execute(
                "SELECT promised_ballot FROM promises WHERE transaction_id=?", (transaction_id,)
            ).fetchone()
            if promised and ballot < promised[0]:
                self.connection.execute("ROLLBACK")
                return False
            same_ballot = self.connection.execute(
                "SELECT certificate_digest FROM accepted_values WHERE transaction_id=? AND accepted_ballot=?",
                (transaction_id, ballot),
            ).fetchone()
            if same_ballot and same_ballot[0] != cert_digest:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "one ballot cannot accept two values")
            self.connection.execute(
                "INSERT INTO promises(transaction_id,promised_ballot) VALUES(?,?) "
                "ON CONFLICT(transaction_id) DO UPDATE SET promised_ballot=MAX(promised_ballot,excluded.promised_ballot)",
                (transaction_id, ballot),
            )
            self.connection.execute(
                "INSERT INTO accepted_values VALUES(?,?,?,?) "
                "ON CONFLICT(transaction_id) DO UPDATE SET accepted_ballot=excluded.accepted_ballot, "
                "certificate_digest=excluded.certificate_digest,certificate_json=excluded.certificate_json",
                (transaction_id, ballot, cert_digest, encoded),
            )
            if receipt is not None:
                receipt_row = self.connection.execute(
                    "SELECT accepted_ballot,certificate_digest FROM accept_receipts WHERE transaction_id=?",
                    (transaction_id,),
                ).fetchone()
                if receipt_row is None or (receipt_row[0], receipt_row[1]) != (ballot, cert_digest):
                    self.connection.execute(
                        "INSERT INTO accept_receipts VALUES(?,?,?,?) "
                        "ON CONFLICT(transaction_id) DO UPDATE SET accepted_ballot=excluded.accepted_ballot, "
                        "certificate_digest=excluded.certificate_digest,receipt_json=excluded.receipt_json",
                        (transaction_id, ballot, cert_digest, json.dumps(receipt, ensure_ascii=False, sort_keys=True)),
                    )
            self.connection.execute("COMMIT")
            return True
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def accept_receipt(self, transaction_id: str) -> Optional[Json]:
        row = self.connection.execute(
            "SELECT receipt_json FROM accept_receipts WHERE transaction_id=?", (transaction_id,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def learn(
        self, transaction_id: str, certificate: Json, accepted_by: Iterable[str],
        accept_receipts: Optional[Iterable[Json]] = None,
    ) -> None:
        encoded = json.dumps(certificate, ensure_ascii=False, sort_keys=True)
        cert_digest = certificate["certificateDigest"]
        evidence = sorted(set(accepted_by))
        if len(evidence) < QUORUM:
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "LEARN requires a durable accept quorum")
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            existing = self.connection.execute(
                "SELECT certificate_digest FROM learned_values WHERE transaction_id=?", (transaction_id,)
            ).fetchone()
            if existing and existing[0] != cert_digest:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "replica already learned another decision")
            self.connection.execute(
                "INSERT OR IGNORE INTO learned_values VALUES(?,?,?)",
                (transaction_id, cert_digest, encoded),
            )
            self.connection.execute(
                "INSERT OR IGNORE INTO learn_evidence VALUES(?,?)",
                (transaction_id, json.dumps(evidence)),
            )
            if accept_receipts is not None:
                receipts = sorted(
                    (copy.deepcopy(item) for item in accept_receipts),
                    key=lambda item: item["replicaId"],
                )
                self.connection.execute(
                    "INSERT OR IGNORE INTO learn_receipts VALUES(?,?)",
                    (transaction_id, json.dumps(receipts, ensure_ascii=False, sort_keys=True)),
                )
            self.connection.execute("COMMIT")
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def accepted(self, transaction_id: str) -> Optional[AcceptedValue]:
        row = self.connection.execute(
            "SELECT accepted_ballot,certificate_json FROM accepted_values WHERE transaction_id=?",
            (transaction_id,),
        ).fetchone()
        return AcceptedValue(row[0], json.loads(row[1])) if row else None

    def learned(self, transaction_id: str) -> Optional[Json]:
        row = self.connection.execute(
            "SELECT certificate_json FROM learned_values WHERE transaction_id=?", (transaction_id,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def learned_evidence(self, transaction_id: str) -> tuple[str, ...]:
        row = self.connection.execute(
            "SELECT accepted_by_json FROM learn_evidence WHERE transaction_id=?", (transaction_id,)
        ).fetchone()
        return tuple(json.loads(row[0])) if row else ()

    def learned_receipts(self, transaction_id: str) -> list[Json]:
        row = self.connection.execute(
            "SELECT receipts_json FROM learn_receipts WHERE transaction_id=?", (transaction_id,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def snapshot(self) -> Json:
        return {
            "replicaId": self.replica_id,
            "promises": [dict(row) for row in self.connection.execute("SELECT * FROM promises ORDER BY transaction_id")],
            "accepted": [dict(row) for row in self.connection.execute("SELECT * FROM accepted_values ORDER BY transaction_id")],
            "learned": [dict(row) for row in self.connection.execute("SELECT * FROM learned_values ORDER BY transaction_id")],
            "learnEvidence": [dict(row) for row in self.connection.execute("SELECT * FROM learn_evidence ORDER BY transaction_id")],
            "acceptReceipts": [dict(row) for row in self.connection.execute("SELECT * FROM accept_receipts ORDER BY transaction_id")],
            "learnReceipts": [dict(row) for row in self.connection.execute("SELECT * FROM learn_receipts ORDER BY transaction_id")],
        }


class ReplicatedDecisionLog:
    def __init__(self, directory: str | Path, replica_ids: Iterable[str] = ("r1", "r2", "r3")):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        ordered = tuple(sorted(set(replica_ids)))
        if len(ordered) != 3:
            raise ValueError("the Day29 model requires exactly three replicas")
        self.nodes = {replica_id: ReplicaNode(replica_id, self.directory / f"{replica_id}.sqlite") for replica_id in ordered}
        self.online = set(ordered)
        self.replica_set_digest = hashlib.sha256(canonical(list(ordered))).hexdigest()
        self._lock = threading.RLock()

    def close(self) -> None:
        for node in self.nodes.values():
            node.close()

    def set_online(self, replica_ids: Iterable[str]) -> None:
        requested = set(replica_ids)
        if not requested.issubset(self.nodes):
            raise ValueError("unknown replica")
        self.online = requested

    def _require_quorum(self) -> list[ReplicaNode]:
        available = [self.nodes[name] for name in sorted(self.online)]
        if len(available) < QUORUM:
            raise LifecycleError("DECISION_LOG_QUORUM_UNAVAILABLE", "fewer than two replicas are reachable")
        return available

    def begin_epoch(self, transaction_id: str) -> EpochLease:
        with self._lock:
            available = self._require_quorum()
            ballot = max(node.max_ballot(transaction_id) for node in available) + 1
            promised = []
            accepted = []
            for node in available:
                try:
                    value = node.promise(transaction_id, ballot)
                    promised.append(node.replica_id)
                    if value:
                        accepted.append(value)
                except LifecycleError as exc:
                    if exc.code != "COORDINATOR_EPOCH_FENCED":
                        raise
            if len(promised) < QUORUM:
                raise LifecycleError("COORDINATOR_EPOCH_FENCED", "ballot failed to obtain a promise quorum")
            inherited = None
            if accepted:
                highest = max(value.ballot for value in accepted)
                candidates = {
                    value.certificate["certificateDigest"]: value.certificate
                    for value in accepted if value.ballot == highest
                }
                if len(candidates) != 1:
                    raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "replicas expose conflicting values at one ballot")
                inherited = next(iter(candidates.values()))
            return EpochLease(transaction_id, ballot, tuple(promised), inherited)

    @staticmethod
    def _validate_certificate(transaction_id: str, certificate: Json) -> None:
        if certificate.get("transactionId") != transaction_id:
            raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "certificate belongs to another transaction")
        if certificate.get("decision") not in {"COMMIT", "ABORT"}:
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "certificate has no valid decision")
        if certificate.get("certificateDigest") != certificate_digest(certificate):
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "certificate digest does not verify")

    def propose(
        self, lease: EpochLease, certificate: Json, *,
        fail_after_accepts: Optional[int] = None,
        fail_after_learns: Optional[int] = None,
    ) -> Json:
        with self._lock:
            available = self._require_quorum()
            candidate = copy.deepcopy(lease.inherited or certificate)
            self._validate_certificate(lease.transaction_id, candidate)
            accepted_by = []
            for node in available:
                if node.accept(lease.transaction_id, lease.ballot, candidate):
                    accepted_by.append(node.replica_id)
                    if fail_after_accepts == len(accepted_by):
                        raise ReplicationInterrupted("ACCEPT", len(accepted_by))
            if len(accepted_by) < QUORUM:
                raise LifecycleError("COORDINATOR_EPOCH_FENCED", "stale ballot could not obtain an accept quorum")

            learned_by = []
            for node in available:
                node.learn(lease.transaction_id, candidate, accepted_by)
                learned_by.append(node.replica_id)
                if fail_after_learns == len(learned_by):
                    raise ReplicationInterrupted("LEARN", len(learned_by))
            return self.make_record(lease, candidate, accepted_by)

    def recover(self, transaction_id: str, abort_certificate: Json, **faults: Any) -> Json:
        lease = self.begin_epoch(transaction_id)
        return self.propose(lease, abort_certificate, **faults)

    def read_chosen(self, transaction_id: str) -> Optional[Json]:
        with self._lock:
            available = self._require_quorum()
            learned = [node.learned(transaction_id) for node in available]
            learned = [value for value in learned if value]
            if learned:
                values = {value["certificateDigest"]: value for value in learned}
                if len(values) != 1:
                    raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "reachable replicas learned different decisions")
                return next(iter(values.values()))
            accepted = [node.accepted(transaction_id) for node in available]
            counts: Dict[str, list[Json]] = {}
            for value in accepted:
                if value:
                    counts.setdefault(value.certificate["certificateDigest"], []).append(value.certificate)
            chosen = [values[0] for values in counts.values() if len(values) >= QUORUM]
            if len(chosen) > 1:
                raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "two accept quorums expose different decisions")
            return chosen[0] if chosen else None

    def make_record(self, lease: EpochLease, certificate: Json, accepted_by: Iterable[str]) -> Json:
        return {
            "protocol": "6G-RDINP", "version": "0.4-draft",
            "messageType": "REPLICATED_DECISION_RECORD",
            "transactionId": lease.transaction_id,
            "replicaSetDigest": self.replica_set_digest,
            "ballot": lease.ballot, "status": "CHOSEN",
            "decision": certificate["decision"], "decisionId": certificate["decisionId"],
            "certificateDigest": certificate["certificateDigest"],
            "acceptedBy": sorted(accepted_by), "quorumSize": QUORUM,
        }

    def assert_safety(self, transaction_id: str) -> None:
        groups: Dict[str, int] = {}
        learned_digests = set()
        for node in self.nodes.values():
            accepted = node.accepted(transaction_id)
            if accepted:
                key = accepted.certificate["certificateDigest"]
                groups[key] = groups.get(key, 0) + 1
            learned = node.learned(transaction_id)
            if learned:
                learned_digests.add(learned["certificateDigest"])
        chosen = {digest for digest, count in groups.items() if count >= QUORUM} | learned_digests
        if len(chosen) > 1:
            raise AssertionError(f"multiple chosen decision digests: {sorted(chosen)}")

    def snapshot(self) -> Json:
        return {
            "replicaSetDigest": self.replica_set_digest,
            "online": sorted(self.online),
            "nodes": [self.nodes[name].snapshot() for name in sorted(self.nodes)],
        }
