"""Resource participant that accepts only an offline-verifiable replica quorum proof."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def certificate_digest(value):
    projected = copy.deepcopy(value)
    projected.pop("certificateDigest", None)
    projected.pop("signature", None)
    return digest(projected)


class Store:
    def __init__(self, path: Path, participant_id: str, members_path: Path, receipt_cli: Path):
        self.participant_id = participant_id
        self.members = json.loads(members_path.read_text(encoding="utf-8"))
        self.receipt_cli = receipt_cli
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        self.verifier = subprocess.Popen(
            ["node", str(Path(__file__).with_name("receipt_bundle_verifier.js")), str(members_path)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", creationflags=flags,
        )
        self.db = sqlite3.connect(str(path), isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS transactions(
          transaction_id TEXT PRIMARY KEY,
          bundle_digest TEXT NOT NULL,
          participant_set_digest TEXT NOT NULL,
          state TEXT NOT NULL,
          amount REAL NOT NULL,
          capacity REAL NOT NULL,
          prepare_digest TEXT NOT NULL,
          decision_digest TEXT,
          quorum_proof_digest TEXT
        );
        CREATE TABLE IF NOT EXISTS messages(
          message_id TEXT PRIMARY KEY,
          request_digest TEXT NOT NULL,
          response_json TEXT NOT NULL
        );
        """)

    def verify_receipts(self, receipts: list[dict], expected: dict) -> bool:
        if self.verifier.poll() is not None or self.verifier.stdin is None or self.verifier.stdout is None:
            return False
        self.verifier.stdin.write(json.dumps({"receipts": receipts, "expected": expected}, ensure_ascii=False) + "\n")
        self.verifier.stdin.flush()
        response = self.verifier.stdout.readline()
        return bool(response and json.loads(response).get("valid"))

    def verify_quorum(self, transaction_id: str, certificate: dict, proof: dict) -> str:
        if proof.get("replicaSetDigest") != self.members["replicaSetDigest"]:
            raise ValueError("QUORUM_PROOF_INVALID")
        if proof.get("quorumSize") != 2 or not isinstance(proof.get("ballot"), int) or proof["ballot"] < 1:
            raise ValueError("QUORUM_PROOF_INVALID")
        accepted_by = proof.get("acceptedBy", [])
        receipts = proof.get("acceptReceipts", [])
        if len(accepted_by) < 2 or len(set(accepted_by)) != len(accepted_by):
            raise ValueError("QUORUM_PROOF_INVALID")
        if not set(accepted_by).issubset(self.members["members"]):
            raise ValueError("QUORUM_PROOF_INVALID")
        if len(receipts) != len(accepted_by) or {r.get("replicaId") for r in receipts} != set(accepted_by):
            raise ValueError("QUORUM_PROOF_INVALID")
        expected = {
            "transactionId": transaction_id,
            "ballot": proof["ballot"],
            "certificateDigest": certificate["certificateDigest"],
            "replicaSetDigest": self.members["replicaSetDigest"],
        }
        if not self.verify_receipts(receipts, expected):
            raise ValueError("QUORUM_PROOF_INVALID")
        return digest(proof)

    def close(self):
        if self.verifier.poll() is None:
            self.verifier.terminate()
            try:
                self.verifier.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.verifier.kill()

    def process(self, message: dict):
        message_id = message["messageId"]
        request_digest = digest({k: v for k, v in message.items() if k != "crashAfterPersist"})
        cached = self.db.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchone()
        if cached:
            if cached["request_digest"] != request_digest:
                raise ValueError("IDEMPOTENCY_KEY_REUSE")
            return json.loads(cached["response_json"]), True

        transaction_id = message["transactionId"]
        row = self.db.execute("SELECT * FROM transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if message["messageType"] == "PREPARE_RESOURCE":
                amount = float(message["amount"])
                capacity = float(message["capacity"])
                prepare_digest = digest({
                    "transactionId": transaction_id,
                    "participantId": self.participant_id,
                    "bundleDigest": message["bundleDigest"],
                    "amount": amount,
                    "capacity": capacity,
                })
                vote = "PREPARED" if 0 < amount <= capacity else "NO"
                state = vote if vote == "PREPARED" else "ABORTED"
                if row:
                    identity = (row["bundle_digest"], row["participant_set_digest"], row["amount"], row["capacity"])
                    requested = (message["bundleDigest"], message["participantSetDigest"], amount, capacity)
                    if identity != requested:
                        raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
                    vote = "PREPARED" if row["state"] in {"PREPARED", "COMMITTED"} else "NO"
                    state = row["state"]
                    prepare_digest = row["prepare_digest"]
                else:
                    self.db.execute(
                        "INSERT INTO transactions VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                        (transaction_id, message["bundleDigest"], message["participantSetDigest"], state,
                         amount if vote == "PREPARED" else 0, capacity, prepare_digest),
                    )
                response = {"participantId": self.participant_id, "transactionId": transaction_id,
                            "vote": vote, "prepareDigest": prepare_digest, "state": state}
            elif message["messageType"] == "APPLY_QUORUM_DECISION":
                certificate = message["certificate"]
                if certificate.get("certificateDigest") != certificate_digest(certificate):
                    raise ValueError("DECISION_CERTIFICATE_INVALID")
                proof_digest = self.verify_quorum(transaction_id, certificate, message.get("quorumProof", {}))
                if row is None:
                    if certificate.get("decision") != "ABORT":
                        raise ValueError("PRECONDITION_NOT_MET")
                    self.db.execute(
                        "INSERT INTO transactions VALUES(?,?,?,?,0,0,'NO_PREPARE',?,?)",
                        (transaction_id, certificate["bundleDigest"], certificate["participantSetDigest"],
                         "ABORTED", certificate["certificateDigest"], proof_digest),
                    )
                    target = "ABORTED"
                else:
                    binding = (certificate.get("transactionId"), certificate.get("bundleDigest"),
                               certificate.get("participantSetDigest"))
                    expected = (transaction_id, row["bundle_digest"], row["participant_set_digest"])
                    if binding != expected:
                        raise ValueError("DECISION_CERTIFICATE_INVALID")
                    target = "COMMITTED" if certificate["decision"] == "COMMIT" else "ABORTED"
                    if target == "COMMITTED" and row["state"] not in {"PREPARED", "COMMITTED"}:
                        raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
                    if row["state"] in {"COMMITTED", "ABORTED"} and row["state"] != target:
                        raise ValueError("DISTRIBUTED_DECISION_CONFLICT")
                    amount = row["amount"] if target == "COMMITTED" else 0
                    self.db.execute(
                        "UPDATE transactions SET state=?,amount=?,decision_digest=?,quorum_proof_digest=? WHERE transaction_id=?",
                        (target, amount, certificate["certificateDigest"], proof_digest, transaction_id),
                    )
                response = {"participantId": self.participant_id, "transactionId": transaction_id,
                            "state": target, "decision": certificate["decision"],
                            "certificateDigest": certificate["certificateDigest"], "quorumProofDigest": proof_digest}
            else:
                raise ValueError("UNEXPECTED_MESSAGE")
            self.db.execute("INSERT INTO messages VALUES(?,?,?)",
                            (message_id, request_digest, json.dumps(response, sort_keys=True)))
            self.db.execute("COMMIT")
            return response, False
        except Exception:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def state(self, transaction_id: str):
        row = self.db.execute("SELECT * FROM transactions WHERE transaction_id=?", (transaction_id,)).fetchone()
        return {"protocol": "6G-RDINP", "version": "0.4-draft", "participantId": self.participant_id,
                "transaction": None if row is None else dict(row)}


class Handler(BaseHTTPRequestHandler):
    store: Store

    def log_message(self, *_args):
        return

    def send_json(self, status: int, value: dict):
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if self.path == "/health":
            return self.send_json(200, {"status": "UP", "participantId": self.store.participant_id})
        if self.path.startswith("/transactions/"):
            return self.send_json(200, self.store.state(self.path.split("/")[-1]))
        self.send_json(404, {"error": {"code": "NOT_FOUND"}})

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            message = json.loads(self.rfile.read(size).decode("utf-8"))
            response, duplicate = self.store.process(message)
            response["duplicate"] = duplicate
            if message.get("crashAfterPersist"):
                os._exit(77)
            self.send_json(200, response)
        except ValueError as exc:
            self.send_json(409, {"error": {"code": str(exc)}})
        except Exception as exc:
            self.send_json(400, {"error": {"code": "RPC_REQUEST_INVALID", "detail": str(exc)}})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--participant-id", required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ready", type=Path, required=True)
    parser.add_argument("--members", type=Path, required=True)
    parser.add_argument("--receipt-cli", type=Path, required=True)
    args = parser.parse_args()
    Handler.store = Store(args.db, args.participant_id, args.members, args.receipt_cli)
    server = HTTPServer(("127.0.0.1", args.port), Handler)
    args.ready.write_text(str(args.port), encoding="utf-8")
    try:
        server.serve_forever(poll_interval=0.03)
    finally:
        server.server_close()
        Handler.store.close()


if __name__ == "__main__":
    main()
