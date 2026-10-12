"""Transactional single-negotiation resource ledger, stdlib/Python >=3.6.

The epoch-2 change limits NEW admission; protected epoch-1 capacity stays
available for an existing reservation. This is not physical capacity failure.
"""
import hashlib
import json
import sqlite3
import time

from timing import VERSION, contract

REQUESTED = {"cpuMilli": 3000, "bandwidthKbps": 12000}
PROTECTED = {"cpuMilli": 4000, "bandwidthKbps": 20000}
REDUCED = {"cpuMilli": 2000, "bandwidthKbps": 10000}
ZERO = {"cpuMilli": 0, "bandwidthKbps": 0}


def now_ns():
    return int(time.monotonic() * 1000000000)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


class Ledger(object):
    def __init__(self, path, trial_id, position, bound, clock=now_ns):
        if position not in ("BEFORE_RESERVE", "AFTER_RESERVE"):
            raise ValueError("unknown epoch position")
        self.clock = clock
        self.trial_id = trial_id
        self.position = position
        self.timing = contract(bound)
        self.db = sqlite3.connect(str(path), isolation_level=None)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA journal_mode=DELETE")
        self.db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS receipts (operation TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, response TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, at_ns INTEGER NOT NULL, event TEXT NOT NULL, details TEXT NOT NULL)")
        initial = {
            "trialId": trial_id, "position": position, "B": bound,
            "state": "AVAILABLE", "resourceEpoch": 1,
            "tentative": dict(ZERO), "committed": dict(ZERO),
            "admissionCapacity": dict(PROTECTED), "protectedCapacity": dict(PROTECTED),
            "intentEffects": 0, "commitEffects": 0, "releaseEffects": 0,
            "epochTransitions": 0, "leaseUntilNs": None, "decisionDigest": None,
        }
        self.db.execute("BEGIN IMMEDIATE")
        try:
            old = self.db.execute("SELECT body FROM state WHERE id=1").fetchone()
            if old:
                old = json.loads(old[0])
                if any(old[key] != initial[key] for key in ("trialId", "position", "B")):
                    raise ValueError("database identity mismatch")
            else:
                if position == "BEFORE_RESERVE":
                    self._epoch(initial)
                self.db.execute("INSERT INTO state VALUES (1,?)", (encode(initial).decode(),))
            self.db.commit()
        except Exception:
            self.db.rollback()
            self.db.close()
            raise

    def _audit(self, event, **details):
        self.db.execute("INSERT INTO audit(at_ns,event,details) VALUES (?,?,?)",
                        (self.clock(), event, encode(details).decode()))

    def _epoch(self, state):
        state["resourceEpoch"] = 2
        state["epochTransitions"] += 1
        state["admissionCapacity"] = dict(REDUCED)
        self._audit("RESOURCE_EPOCH_UPDATED", epoch=2)

    def snapshot(self):
        return json.loads(self.db.execute("SELECT body FROM state WHERE id=1").fetchone()[0])

    def _save(self, state):
        self.db.execute("UPDATE state SET body=? WHERE id=1", (encode(state).decode(),))

    def _expire(self, state):
        if state["state"] == "REVOKE_PENDING" and self.clock() >= state["leaseUntilNs"]:
            state["tentative"] = dict(ZERO)
            state["state"] = "EXPIRED"
            state["releaseEffects"] += 1
            state["releasedAtNs"] = self.clock()
            self._audit("RESERVATION_EXPIRED", leaseUntilNs=state["leaseUntilNs"])
            return True
        return False

    def expire(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            state = self.snapshot()
            if self._expire(state):
                self._save(state)
            self.db.commit()
            return state
        except Exception:
            self.db.rollback()
            raise

    def handle(self, message):
        required = {"version", "trialId", "negotiationId", "operation", "requestId", "body"}
        if set(message) != required:
            raise ValueError("envelope fields mismatch")
        operation = message["operation"]
        if (message["version"] != VERSION or message["trialId"] != self.trial_id
                or message["negotiationId"] != "neg-" + self.trial_id
                or operation not in ("INTENT", "COMMIT")
                or message["requestId"] != operation + "-" + self.trial_id):
            raise ValueError("identity mismatch")
        fingerprint = digest(message)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            state = self.snapshot()
            expired = self._expire(state)
            cached = self.db.execute("SELECT fingerprint,response FROM receipts WHERE operation=?", (operation,)).fetchone()
            if cached:
                if cached[0] != fingerprint:
                    raise ValueError("IDEMPOTENCY_CONFLICT")
                # Expired offers must never be resurrected. Commit receipts
                # remain replayable; commits have no lease after confirmation.
                if operation == "INTENT" and state["state"] == "EXPIRED":
                    raise ValueError("RESERVATION_EXPIRED")
                response = json.loads(cached[1])
                # Cached replies do not change durable state. Persisting an
                # audit row here adds an unnecessary FULL fsync to every replay.
                # Received/replied messages remain visible in server evidence.
                if expired:
                    self._save(state)
            else:
                response = self._intent(state, message) if operation == "INTENT" else self._commit(state, message)
                self.db.execute("INSERT INTO receipts VALUES (?,?,?)", (operation, fingerprint, encode(response).decode()))
                self._save(state)
            self.db.commit()
            return response
        except Exception:
            self.db.rollback()
            raise

    def _base_response(self, message):
        return {key: message[key] for key in ("version", "trialId", "negotiationId", "operation", "requestId")}

    def _intent(self, state, message):
        body = message["body"]
        if set(body) != {"requested", "startNs", "leaseUntilNs", "deadlineNs"}:
            raise ValueError("intent fields mismatch")
        start = body["startNs"]
        if type(start) is not int or start <= 0 or body["requested"] != REQUESTED:
            raise ValueError("invalid intent")
        if any(type(body[key]) is not int for key in ("leaseUntilNs", "deadlineNs")):
            raise ValueError("invalid deadline type")
        if (body["leaseUntilNs"] != start + self.timing["resourceLeaseMs"] * 1000000
                or body["deadlineNs"] != start + self.timing["terminalDeadlineMs"] * 1000000):
            raise ValueError("timing contract mismatch")
        if not start <= self.clock() < start + self.timing["firstResponseGuardMs"] * 1000000:
            raise ValueError("intent outside admission window")
        response = self._base_response(message)
        state["intentEffects"] = 1
        state["startNs"] = start
        state["leaseUntilNs"] = body["leaseUntilNs"]
        state["deadlineNs"] = body["deadlineNs"]
        if not all(REQUESTED[k] <= state["admissionCapacity"][k] for k in REQUESTED):
            state["state"] = "REJECTED"
            response.update(status="RESOURCE_REJECTED", reason="RESOURCE_EPOCH_CHANGED_INFEASIBLE", epoch=2)
            self._audit("RESOURCE_REJECTED")
        else:
            state["tentative"] = dict(REQUESTED)
            state["state"] = "REVOKE_PENDING"
            state["reservationId"] = "res-" + self.trial_id
            response.update(status="RESOURCE_OFFER", epoch=1, fencingToken=1,
                            reservationId=state["reservationId"], leaseUntilNs=body["leaseUntilNs"])
            self._audit("RESERVATION_CREATED", epoch=1, resources=REQUESTED)
            self._epoch(state)
        response["decisionDigest"] = digest(response)
        state["decisionDigest"] = response["decisionDigest"]
        return response

    def _commit(self, state, message):
        if state["state"] != "REVOKE_PENDING":
            raise ValueError("no live reservation")
        expected = {"reservationId": state["reservationId"], "epoch": 1,
                    "fencingToken": 1, "decisionDigest": state["decisionDigest"]}
        if message["body"] != expected:
            raise ValueError("commit binding mismatch")
        state["tentative"] = dict(ZERO)
        state["committed"] = dict(REQUESTED)
        state["state"] = "CONFIRMED"
        state["commitEffects"] = 1
        state["committedAtNs"] = self.clock()
        self._audit("COMMIT_APPLIED", resources=REQUESTED)
        response = self._base_response(message)
        response.update(status="RESOURCE_COMMITTED", reason="COMMIT_APPLIED",
                        epoch=1, currentEpoch=2, decisionDigest=state["decisionDigest"],
                        reservationId=state["reservationId"])
        return response

    def audit(self):
        return [{"seq": r[0], "atNs": r[1], "event": r[2], "details": json.loads(r[3])}
                for r in self.db.execute("SELECT seq,at_ns,event,details FROM audit ORDER BY seq")]

    def close(self):
        self.db.close()
