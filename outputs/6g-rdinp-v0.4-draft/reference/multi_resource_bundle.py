"""SQLite reference ledger for atomic all-or-nothing resource bundles."""

from __future__ import annotations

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


class AtomicBundleLedger:
    def __init__(self, path: str | Path = ":memory:"):
        self.connection = sqlite3.connect(str(path), timeout=10, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA busy_timeout=10000")
        if str(path) != ":memory:":
            self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS resources(
            resource_id TEXT PRIMARY KEY, version INTEGER NOT NULL, unit TEXT NOT NULL,
            capacity_lower REAL NOT NULL, tentative REAL NOT NULL DEFAULT 0,
            committed REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS bundle_reservations(
            reservation_id TEXT PRIMARY KEY, negotiation_id TEXT NOT NULL,
            idempotency_key TEXT NOT NULL UNIQUE, bundle_digest TEXT NOT NULL,
            snapshot_digest TEXT NOT NULL, fencing_token TEXT NOT NULL,
            valid_until TEXT NOT NULL, state TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS bundle_items(
            reservation_id TEXT NOT NULL, resource_id TEXT NOT NULL,
            resource_version INTEGER NOT NULL, amount REAL NOT NULL, unit TEXT NOT NULL,
            PRIMARY KEY(reservation_id, resource_id),
            FOREIGN KEY(reservation_id) REFERENCES bundle_reservations(reservation_id)
        );
        """)

    def close(self) -> None:
        self.connection.close()

    def add_resource(self, resource_id: str, *, version: int, unit: str, capacity_lower: float) -> None:
        if not resource_id or version < 1 or not unit or capacity_lower < 0:
            raise LifecycleError("RESOURCE_VECTOR_INVALID", "invalid resource declaration")
        self.connection.execute(
            "INSERT INTO resources VALUES(?,?,?,?,0,0) ON CONFLICT(resource_id) DO UPDATE SET version=excluded.version,unit=excluded.unit,capacity_lower=excluded.capacity_lower",
            (resource_id, version, unit, capacity_lower),
        )

    def _rows(self, resource_ids: Iterable[str]) -> list[sqlite3.Row]:
        ids = sorted(resource_ids)
        marks = ",".join("?" for _ in ids)
        return self.connection.execute(f"SELECT * FROM resources WHERE resource_id IN ({marks}) ORDER BY resource_id", ids).fetchall()

    @staticmethod
    def snapshot_digest(rows: Iterable[sqlite3.Row]) -> str:
        return digest([{
            "resourceId": row["resource_id"], "resourceVersion": row["version"],
            "unit": row["unit"], "capacityLowerBound": row["capacity_lower"],
        } for row in rows])

    def current_snapshot_digest(self, resource_ids: Iterable[str]) -> str:
        ids = sorted(resource_ids)
        rows = self._rows(ids)
        if len(rows) != len(ids):
            raise LifecycleError("RESOURCE_VECTOR_INVALID", "one or more resources are unknown")
        return self.snapshot_digest(rows)

    @staticmethod
    def _normalize(items: Iterable[Json]) -> list[Json]:
        normalized = sorted(({
            "resourceId": str(item["resourceId"]),
            "resourceVersion": int(item["resourceVersion"]),
            "amount": float(item["amount"]),
            "unit": str(item["unit"]),
        } for item in items), key=lambda item: item["resourceId"])
        if len(normalized) < 2 or len({item["resourceId"] for item in normalized}) != len(normalized):
            raise LifecycleError("RESOURCE_VECTOR_INVALID", "bundle requires at least two unique resourceId values")
        if any(not item["resourceId"] or item["resourceVersion"] < 1 or item["amount"] <= 0 or not item["unit"] for item in normalized):
            raise LifecycleError("RESOURCE_VECTOR_INVALID", "invalid bundle item")
        return normalized

    def _receipt(self, reservation_id: str) -> Json:
        head = self.connection.execute("SELECT * FROM bundle_reservations WHERE reservation_id=?", (reservation_id,)).fetchone()
        items = self.connection.execute(
            "SELECT i.*,r.capacity_lower FROM bundle_items i JOIN resources r USING(resource_id) WHERE reservation_id=? ORDER BY resource_id",
            (reservation_id,),
        ).fetchall()
        return {
            "reservationId": head["reservation_id"], "negotiationId": head["negotiation_id"],
            "fencingToken": head["fencing_token"], "status": head["state"],
            "validUntil": head["valid_until"], "resourceSnapshotDigest": head["snapshot_digest"],
            "bundleDigest": head["bundle_digest"], "atomicity": "ALL_OR_NOTHING",
            "lockOrder": "LEXICOGRAPHIC_RESOURCE_ID",
            "items": [{
                "resourceId": row["resource_id"], "resourceVersion": row["resource_version"],
                "amount": row["amount"], "unit": row["unit"],
                "capacityLowerBound": row["capacity_lower"],
            } for row in items],
        }

    def reserve_bundle(
        self, *, negotiation_id: str, idempotency_key: str, items: Iterable[Json],
        expected_snapshot_digest: str, valid_until: datetime,
    ) -> Json:
        normalized = self._normalize(items)
        content_digest = digest(normalized)
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            existing = self.connection.execute(
                "SELECT * FROM bundle_reservations WHERE idempotency_key=?", (idempotency_key,)
            ).fetchone()
            if existing:
                if existing["bundle_digest"] != content_digest or existing["negotiation_id"] != negotiation_id:
                    raise LifecycleError("BUNDLE_ATOMICITY_CONFLICT", "idempotency key reused with different bundle")
                receipt = self._receipt(existing["reservation_id"])
                self.connection.execute("COMMIT")
                return receipt
            rows = self._rows(item["resourceId"] for item in normalized)
            if len(rows) != len(normalized):
                raise LifecycleError("RESOURCE_VECTOR_INVALID", "one or more resources are unknown")
            snapshot = self.snapshot_digest(rows)
            if snapshot != expected_snapshot_digest:
                raise LifecycleError("RESOURCE_VERSION_CONFLICT", "resource snapshot digest is stale")
            lookup = {row["resource_id"]: row for row in rows}
            for item in normalized:
                row = lookup[item["resourceId"]]
                if item["resourceVersion"] != row["version"] or item["unit"] != row["unit"]:
                    raise LifecycleError("RESOURCE_VERSION_CONFLICT", "resource version or unit mismatch")
                if row["committed"] + row["tentative"] + item["amount"] > row["capacity_lower"]:
                    raise LifecycleError("BUNDLE_RESOURCE_INFEASIBLE", "at least one resource dimension is infeasible")
            reservation_id = str(uuid.uuid4())
            fencing_token = str(uuid.uuid4())
            self.connection.execute(
                "INSERT INTO bundle_reservations VALUES(?,?,?,?,?,?,?,?)",
                (reservation_id, negotiation_id, idempotency_key, content_digest, snapshot, fencing_token, iso(valid_until), "TENTATIVE"),
            )
            for item in normalized:
                self.connection.execute("INSERT INTO bundle_items VALUES(?,?,?,?,?)", (
                    reservation_id, item["resourceId"], item["resourceVersion"], item["amount"], item["unit"],
                ))
                self.connection.execute("UPDATE resources SET tentative=tentative+? WHERE resource_id=?", (item["amount"], item["resourceId"]))
            self.connection.execute("COMMIT")
            return self._receipt(reservation_id)
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def commit_bundle(self, reservation_id: str, *, fencing_token: str, now: datetime) -> Json:
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            head = self.connection.execute("SELECT * FROM bundle_reservations WHERE reservation_id=?", (reservation_id,)).fetchone()
            if head is None:
                raise LifecycleError("BUNDLE_ATOMICITY_CONFLICT", "unknown reservation")
            if head["fencing_token"] != fencing_token:
                raise LifecycleError("BUNDLE_ATOMICITY_CONFLICT", "fencing token mismatch")
            if head["state"] == "COMMITTED":
                self.connection.execute("COMMIT")
                return self._receipt(reservation_id)
            if head["state"] != "TENTATIVE" or now > utc(head["valid_until"]):
                raise LifecycleError("COMMIT_WINDOW_CLOSED", "bundle reservation is not commit-eligible")
            items = self.connection.execute("SELECT * FROM bundle_items WHERE reservation_id=? ORDER BY resource_id", (reservation_id,)).fetchall()
            for item in items:
                self.connection.execute(
                    "UPDATE resources SET tentative=tentative-?,committed=committed+? WHERE resource_id=?",
                    (item["amount"], item["amount"], item["resource_id"]),
                )
            self.connection.execute("UPDATE bundle_reservations SET state='COMMITTED' WHERE reservation_id=?", (reservation_id,))
            self.connection.execute("COMMIT")
            return self._receipt(reservation_id)
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def expire_bundle(self, reservation_id: str, *, now: datetime) -> Json:
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            head = self.connection.execute("SELECT * FROM bundle_reservations WHERE reservation_id=?", (reservation_id,)).fetchone()
            if head is None:
                raise LifecycleError("BUNDLE_ATOMICITY_CONFLICT", "unknown reservation")
            if head["state"] == "TENTATIVE" and now >= utc(head["valid_until"]):
                items = self.connection.execute("SELECT * FROM bundle_items WHERE reservation_id=?", (reservation_id,)).fetchall()
                for item in items:
                    self.connection.execute("UPDATE resources SET tentative=tentative-? WHERE resource_id=?", (item["amount"], item["resource_id"]))
                self.connection.execute("UPDATE bundle_reservations SET state='EXPIRED' WHERE reservation_id=?", (reservation_id,))
            self.connection.execute("COMMIT")
            return self._receipt(reservation_id)
        except Exception:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def snapshot(self) -> Json:
        return {
            "resources": [dict(row) for row in self.connection.execute("SELECT * FROM resources ORDER BY resource_id")],
            "bundles": [dict(row) for row in self.connection.execute("SELECT * FROM bundle_reservations ORDER BY reservation_id")],
            "items": [dict(row) for row in self.connection.execute("SELECT * FROM bundle_items ORDER BY reservation_id,resource_id")],
        }
