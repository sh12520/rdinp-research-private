from __future__ import annotations

import argparse
import http.client
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class ProxyState:
    def __init__(self, backend_host: str, backend_port: int):
        self.backend_host = backend_host
        self.backend_port = backend_port
        self.lock = threading.Lock()
        self.configs: dict[str, dict] = {}
        self.events: list[dict] = []

    def configure(self, value: dict) -> None:
        transmission_id = value["transmissionId"]
        config = {
            "dropPhase": value["dropPhase"],
            "dropAttempts": int(value["dropAttempts"]),
            "oneWayDelayMs": int(value["oneWayDelayMs"]),
        }
        if config["dropPhase"] not in {"REQUEST", "RESPONSE"} or config["dropAttempts"] < 0 or config["oneWayDelayMs"] < 0:
            raise ValueError("invalid proxy configuration")
        with self.lock:
            self.configs[transmission_id] = config
            self.events = [event for event in self.events if event.get("transmissionId") != transmission_id]

    def config(self, transmission_id: str) -> dict:
        with self.lock:
            if transmission_id not in self.configs:
                raise KeyError(transmission_id)
            return dict(self.configs[transmission_id])

    def log(self, event: str, transmission_id: str, attempt: int, **fields) -> None:
        with self.lock:
            self.events.append({
                "sequence": len(self.events) + 1, "event": event,
                "transmissionId": transmission_id, "attempt": attempt, **fields,
            })

    def events_for(self, transmission_id: str) -> list[dict]:
        with self.lock:
            return [dict(event) for event in self.events if event.get("transmissionId") == transmission_id]


class Handler(BaseHTTPRequestHandler):
    server_version = "RDINP-Day52-LogicalLossProxy/0.1"

    @property
    def state(self) -> ProxyState:
        return self.server.proxy_state  # type: ignore[attr-defined]

    def log_message(self, format, *args):
        return

    def _send_json(self, status: int, value: dict) -> None:
        raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length", "0")))

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/__proxy/events":
            transmission_id = parse_qs(parsed.query).get("transmissionId", [""])[0]
            self._send_json(200, {"events": self.state.events_for(transmission_id)})
        else:
            self._send_json(404, {"error": "NOT_FOUND"})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/__proxy/config":
            try:
                self.state.configure(json.loads(self._read().decode("utf-8")))
                self._send_json(200, {"status": "CONFIGURED"})
            except (ValueError, KeyError, json.JSONDecodeError):
                self._send_json(400, {"error": "INVALID_PROXY_CONFIG"})
            return
        if parsed.path == "/__proxy/shutdown":
            self._send_json(200, {"status": "SHUTTING_DOWN"})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        self._forward()

    def _drop_connection(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.connection.close()
        self.close_connection = True

    def _forward(self) -> None:
        transmission_id = self.headers.get("X-RDINP-Transmission-ID", "")
        try:
            attempt = int(self.headers.get("X-RDINP-Attempt", "0"))
            config = self.state.config(transmission_id)
        except (ValueError, KeyError):
            self._send_json(400, {"error": "MISSING_TRANSMISSION_CONFIG"})
            return
        body = self._read()
        self.state.log("attempt_received", transmission_id, attempt, path=self.path)
        should_drop = attempt <= config["dropAttempts"]
        if config["dropPhase"] == "REQUEST" and should_drop:
            self.state.log("request_dropped", transmission_id, attempt)
            self._drop_connection()
            return

        if config["oneWayDelayMs"]:
            time.sleep(config["oneWayDelayMs"] / 1000)
        headers = {
            "Content-Type": self.headers.get("Content-Type", "application/json"),
            "Content-Length": str(len(body)),
            "X-Request-ID": self.headers.get("X-Request-ID", transmission_id),
        }
        backend = http.client.HTTPConnection(self.state.backend_host, self.state.backend_port, timeout=5)
        try:
            backend.request("POST", self.path, body=body, headers=headers)
            response = backend.getresponse()
            response_body = response.read()
            status = response.status
            content_type = response.getheader("Content-Type", "application/json")
            version = response.getheader("X-RDINP-Protocol-Version", "0.4-draft")
        finally:
            backend.close()
        self.state.log("backend_response", transmission_id, attempt, status=status)
        if config["dropPhase"] == "RESPONSE" and should_drop:
            self.state.log("response_dropped", transmission_id, attempt, status=status)
            self._drop_connection()
            return
        if config["oneWayDelayMs"]:
            time.sleep(config["oneWayDelayMs"] / 1000)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(response_body)))
        self.send_header("X-RDINP-Protocol-Version", version)
        self.end_headers()
        self.wfile.write(response_body)
        self.state.log("response_delivered", transmission_id, attempt, status=status)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--backend-host", default="127.0.0.1")
    parser.add_argument("--backend-port", type=int, required=True)
    args = parser.parse_args()
    state = ProxyState(args.backend_host, args.backend_port)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.proxy_state = state  # type: ignore[attr-defined]
    print(json.dumps({"status": "READY", "host": "127.0.0.1", "port": server.server_address[1]}), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
