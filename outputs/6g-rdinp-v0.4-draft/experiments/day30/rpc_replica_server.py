"""One persistent RDINP decision replica exposed through localhost JSON/HTTP."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent.parent / "reference"
sys.path.insert(0, str(REFERENCE))

from profile_lifecycle import LifecycleError  # noqa: E402
from replicated_decision_log import ReplicaNode  # noqa: E402
from distributed_bundle_commit import certificate_digest  # noqa: E402


class ReusableHTTPServer(HTTPServer):
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    node: ReplicaNode
    member_config: dict
    private_key_path: str
    receipt_kid: str
    receipt_cli: str

    def log_message(self, *_args):
        return

    def send_json(self, status: int, value: dict) -> None:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def body(self) -> dict:
        size = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(size).decode("utf-8"))

    @staticmethod
    def validate_certificate(transaction_id: str, certificate: dict) -> None:
        if certificate.get("transactionId") != transaction_id:
            raise LifecycleError("DISTRIBUTED_DECISION_CONFLICT", "certificate belongs to another transaction")
        if certificate.get("decision") not in {"COMMIT", "ABORT"}:
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "certificate has no valid decision")
        if certificate.get("certificateDigest") != certificate_digest(certificate):
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "certificate digest does not verify")

    def receipt_crypto(self, payload: dict) -> dict:
        completed = subprocess.run(
            ["node", self.receipt_cli], input=json.dumps(payload, ensure_ascii=False),
            text=True, capture_output=True, timeout=10, check=False,
        )
        if completed.returncode != 0:
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "ACCEPT receipt signature operation failed")
        return json.loads(completed.stdout)

    def make_accept_receipt(self, transaction_id: str, ballot: int, certificate: dict) -> dict:
        unsigned = {
            "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "ACCEPT_RECEIPT",
            "transactionId": transaction_id, "ballot": ballot,
            "certificateDigest": certificate["certificateDigest"],
            "replicaId": self.node.replica_id,
            "replicaSetDigest": self.member_config["replicaSetDigest"],
            "acceptedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        return self.receipt_crypto({
            "op": "sign", "privateKeyPath": self.private_key_path,
            "kid": self.receipt_kid, "receipt": unsigned,
        })["receipt"]

    def verify_accept_quorum(
        self, transaction_id: str, certificate: dict, accepted_by: list[str], receipts: list[dict]
    ) -> None:
        claimed = sorted(set(accepted_by))
        members = self.member_config["members"]
        if len(claimed) < 2 or not set(claimed).issubset(members):
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "LEARN evidence is not a fixed-member quorum")
        if len(receipts) < 2 or {item.get("replicaId") for item in receipts} != set(claimed):
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "LEARN receipt set does not match acceptedBy")
        ballots = {item.get("ballot") for item in receipts}
        if len(ballots) != 1:
            raise LifecycleError("DECISION_CERTIFICATE_INVALID", "ACCEPT receipts do not share one ballot")
        for receipt in receipts:
            replica_id = receipt.get("replicaId")
            member = members.get(replica_id, {})
            expected = {
                "kid": member.get("kid"), "transactionId": transaction_id,
                "ballot": next(iter(ballots)), "certificateDigest": certificate["certificateDigest"],
                "replicaId": replica_id, "replicaSetDigest": self.member_config["replicaSetDigest"],
            }
            verified = self.receipt_crypto({
                "op": "verify", "publicKeyPath": member.get("publicKeyPath", ""),
                "receipt": receipt, "expected": expected,
            }).get("valid")
            if not verified:
                raise LifecycleError("DECISION_CERTIFICATE_INVALID", f"invalid ACCEPT receipt from {replica_id}")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if parsed.path == "/health":
                self.send_json(200, {"status": "UP", "replicaId": self.node.replica_id})
            elif parsed.path == "/max-ballot":
                transaction_id = query["transactionId"][0]
                self.send_json(200, {"ballot": self.node.max_ballot(transaction_id)})
            elif parsed.path == "/accepted":
                value = self.node.accepted(query["transactionId"][0])
                self.send_json(200, {"accepted": None if value is None else {
                    "ballot": value.ballot, "certificate": value.certificate,
                }})
            elif parsed.path == "/learned":
                transaction_id = query["transactionId"][0]
                self.send_json(200, {
                    "certificate": self.node.learned(transaction_id),
                    "acceptedBy": list(self.node.learned_evidence(transaction_id)),
                    "acceptReceipts": self.node.learned_receipts(transaction_id),
                })
            elif parsed.path == "/snapshot":
                self.send_json(200, self.node.snapshot())
            else:
                self.send_json(404, {"error": {"code": "NOT_FOUND"}})
        except Exception as exc:
            self.send_json(400, {"error": {"code": getattr(exc, "code", "RPC_REQUEST_INVALID"), "detail": str(exc)}})

    def do_POST(self):
        try:
            payload = self.body()
            if self.path == "/promise":
                value = self.node.promise(payload["transactionId"], int(payload["ballot"]))
                self.send_json(200, {"promised": True, "accepted": None if value is None else {
                    "ballot": value.ballot, "certificate": value.certificate,
                }})
            elif self.path == "/accept":
                self.validate_certificate(payload["transactionId"], payload["certificate"])
                receipt = self.make_accept_receipt(
                    payload["transactionId"], int(payload["ballot"]), payload["certificate"]
                )
                accepted = self.node.accept(
                    payload["transactionId"], int(payload["ballot"]), payload["certificate"], receipt
                )
                if not accepted:
                    raise LifecycleError("COORDINATOR_EPOCH_FENCED", "replica has promised a higher ballot")
                self.send_json(200, {"accepted": True, "receipt": self.node.accept_receipt(payload["transactionId"])})
            elif self.path == "/learn":
                accepted_by = sorted(set(payload.get("acceptedBy", [])))
                receipts = payload.get("acceptReceipts", [])
                self.validate_certificate(payload["transactionId"], payload["certificate"])
                self.verify_accept_quorum(payload["transactionId"], payload["certificate"], accepted_by, receipts)
                self.node.learn(payload["transactionId"], payload["certificate"], accepted_by, receipts)
                self.send_json(200, {"learned": True})
            else:
                self.send_json(404, {"error": {"code": "NOT_FOUND"}})
        except LifecycleError as exc:
            status = 409 if exc.code in {"COORDINATOR_EPOCH_FENCED", "DISTRIBUTED_DECISION_CONFLICT"} else 400
            self.send_json(status, {"error": {"code": exc.code, "detail": exc.detail}})
        except Exception as exc:
            self.send_json(400, {"error": {"code": "RPC_REQUEST_INVALID", "detail": str(exc)}})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--replica-id", required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ready", type=Path, required=True)
    parser.add_argument("--members", type=Path, required=True)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--kid", required=True)
    args = parser.parse_args()
    node = ReplicaNode(args.replica_id, args.db)
    Handler.node = node
    Handler.member_config = json.loads(args.members.read_text(encoding="utf-8"))
    Handler.private_key_path = str(args.private_key)
    Handler.receipt_kid = args.kid
    Handler.receipt_cli = str(HERE.parent.parent / "security" / "accept_receipt_cli.js")
    server = ReusableHTTPServer(("127.0.0.1", args.port), Handler)
    args.ready.write_text(json.dumps({"replicaId": args.replica_id, "port": args.port}), encoding="utf-8")
    try:
        server.serve_forever(poll_interval=0.05)
    finally:
        server.server_close()
        node.close()


if __name__ == "__main__":
    main()
