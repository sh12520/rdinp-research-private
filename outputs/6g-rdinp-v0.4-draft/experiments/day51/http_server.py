from __future__ import annotations

import argparse
import hashlib
import json
import socket
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from multi_resource_bundle import AtomicBundleLedger  # noqa: E402
from profile_lifecycle import LifecycleError  # noqa: E402
from replicated_resource_timing import TimingProfileError, admit  # noqa: E402


SETUP_RESOURCES = (
    {"resourceId": "buffer", "resourceVersion": 1, "unit": "MiB", "capacityLowerBound": 20.5},
    {"resourceId": "radio", "resourceVersion": 1, "unit": "MHz", "capacityLowerBound": 10.5},
)


class StudyState:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.events: list[dict] = []
        self.drop_keys: set[str] = set()
        self.reset()

    def ledger(self) -> AtomicBundleLedger:
        return AtomicBundleLedger(self.db_path)

    def log(self, event: str, **fields) -> None:
        with self.lock:
            self.events.append({"sequence": len(self.events) + 1, "event": event, **fields})

    def reset(self) -> str:
        ledger = self.ledger()
        ledger.connection.executescript("DELETE FROM bundle_items; DELETE FROM bundle_reservations; DELETE FROM resources;")
        for item in SETUP_RESOURCES:
            ledger.add_resource(item["resourceId"], version=item["resourceVersion"], unit=item["unit"], capacity_lower=item["capacityLowerBound"])
        digest = ledger.current_snapshot_digest([item["resourceId"] for item in SETUP_RESOURCES])
        ledger.close()
        with self.lock:
            self.events = []
            self.drop_keys = set()
        return digest

    def snapshot(self) -> dict:
        ledger = self.ledger()
        raw = ledger.snapshot()
        ledger.close()
        return {
            "resources": [{
                "resourceId": row["resource_id"], "tentative": row["tentative"], "committed": row["committed"],
            } for row in raw["resources"]],
            "bundleCount": len(raw["bundles"]), "itemCount": len(raw["items"]),
            "reservations": [{
                "reservationId": row["reservation_id"], "idempotencyKey": row["idempotency_key"], "state": row["state"],
            } for row in raw["bundles"]],
        }


class Handler(BaseHTTPRequestHandler):
    server_version = "RDINP-Day51-HTTP/0.1"

    @property
    def state(self) -> StudyState:
        return self.server.study_state  # type: ignore[attr-defined]

    def log_message(self, format, *args):
        return

    def _json(self, status: int, value: dict, content_type: str = "application/json") -> None:
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-RDINP-Protocol-Version", "0.4-draft")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": {"code": "RESOURCE_VECTOR_INVALID"}})
            return None
        raw = self.rfile.read(length)
        request_id = self.headers.get("X-Request-ID", "UNSPECIFIED")
        if len(raw) != length:
            self.state.log("incomplete_body", requestId=request_id, declaredBytes=length, receivedBytes=len(raw))
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.state.log("invalid_json", requestId=request_id)
            self._json(400, {"error": {"code": "RESOURCE_VECTOR_INVALID"}})
            return None

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/__test/state":
            self._json(200, self.state.snapshot())
        elif path == "/__test/events":
            with self.state.lock:
                events = list(self.state.events)
            self._json(200, {"events": events})
        else:
            self._json(404, {"error": {"code": "NOT_FOUND"}})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/__test/reset":
            digest = self.state.reset()
            self._json(200, {"resourceSnapshotDigest": digest, "state": self.state.snapshot()})
            return
        if path == "/__test/shutdown":
            self._json(200, {"status": "SHUTTING_DOWN"})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if path == "/replicated-resource-timing/admit":
            self._timing()
            return
        if path.startswith("/rdinp/v0.4/negotiations/") and path.endswith("/bundle-reservations"):
            self._bundle(path)
            return
        self._json(404, {"error": {"code": "NOT_FOUND"}})

    def _timing(self) -> None:
        body = self._read_json()
        if body is None:
            return
        delay_ms = int(self.headers.get("X-RDINP-Test-Delay-Ms", "0"))
        if delay_ms:
            time.sleep(delay_ms / 1000)
        request_id = self.headers.get("X-Request-ID", "UNSPECIFIED")
        try:
            result = admit(body["profile"], body["deadlineMs"])
        except (KeyError, TimingProfileError, TypeError, ValueError) as exc:
            code = getattr(exc, "code", "PROOF_TIMING_PROFILE_INVALID")
            self.state.log("timing_rejected", requestId=request_id, code=code)
            self._json(422, {"error": {"code": code}})
            return
        self.state.log("timing_completed", requestId=request_id, decision=result["decision"])
        self._json(200, result)

    def _bundle(self, path: str) -> None:
        body = self._read_json()
        if body is None:
            return
        request_id = self.headers.get("X-Request-ID", "UNSPECIFIED")
        negotiation_id = path.split("/")[4]
        if body.get("negotiationId") != negotiation_id:
            self._json(400, {"error": {"code": "RESOURCE_VECTOR_INVALID"}})
            return
        ledger = self.state.ledger()
        try:
            receipt = ledger.reserve_bundle(
                negotiation_id=negotiation_id,
                idempotency_key=body["idempotencyKey"], items=body["resources"],
                expected_snapshot_digest=body["resourceSnapshotDigest"],
                valid_until=datetime.fromisoformat(body["reservationUntil"].replace("Z", "+00:00")),
            )
        except (KeyError, ValueError, LifecycleError) as exc:
            code = getattr(exc, "code", "RESOURCE_VECTOR_INVALID")
            status = 409 if code in {"BUNDLE_ATOMICITY_CONFLICT", "RESOURCE_VERSION_CONFLICT"} else 422 if code == "BUNDLE_RESOURCE_INFEASIBLE" else 400
            ledger.close()
            self.state.log("bundle_rejected", requestId=request_id, code=code)
            self._json(status, {"error": {"code": code}})
            return
        ledger.close()
        resource_bundle = {key: value for key, value in receipt.items() if key != "negotiationId"}
        response = {
            "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "BUNDLE_RESERVED",
            "negotiationId": negotiation_id, "inResponseTo": body["messageId"], "resourceBundle": resource_bundle,
        }
        self.state.log("bundle_persisted", requestId=request_id, reservationId=receipt["reservationId"], idempotencyKey=body["idempotencyKey"])
        drop_key = self.headers.get("X-RDINP-Test-Drop-Response")
        if drop_key:
            with self.state.lock:
                should_drop = drop_key not in self.state.drop_keys
                self.state.drop_keys.add(drop_key)
            if should_drop:
                self.state.log("response_dropped_after_persist", requestId=request_id, reservationId=receipt["reservationId"])
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.connection.close()
                self.close_connection = True
                return
        self._json(201, response, "application/vnd.6g-rdinp.resource-bundle-receipt+json;version=0.4-draft")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    state = StudyState(args.db)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.study_state = state  # type: ignore[attr-defined]
    print(json.dumps({"status": "READY", "host": "127.0.0.1", "port": server.server_address[1]}), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
