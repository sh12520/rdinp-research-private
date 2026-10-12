from __future__ import annotations

import argparse
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class State:
    def __init__(self, upstream_host: str, upstream_port: int):
        self.upstream = (upstream_host, upstream_port)
        self.lock = threading.Lock()
        self.configs: dict[str, dict] = {}
        self.clients: dict[tuple[str, int], tuple[str, int]] = {}
        self.events: list[dict] = []
        self.running = True

    def configure(self, value: dict) -> None:
        config = {"dropPhase": value["dropPhase"], "dropAttempts": int(value["dropAttempts"]), "oneWayDelayMs": int(value["oneWayDelayMs"])}
        if config["dropPhase"] not in {"REQUEST", "RESPONSE"} or min(config["dropAttempts"], config["oneWayDelayMs"]) < 0:
            raise ValueError("invalid configuration")
        with self.lock:
            self.configs[value["transmissionId"]] = config
            self.events = [event for event in self.events if event.get("transmissionId") != value["transmissionId"]]

    def config(self, transmission_id: str) -> dict:
        with self.lock:
            return dict(self.configs[transmission_id])

    def log(self, event: str, transmission_id: str, attempt: int, **fields) -> None:
        with self.lock:
            self.events.append({"sequence": len(self.events) + 1, "event": event, "transmissionId": transmission_id, "attempt": attempt, **fields})

    def events_for(self, transmission_id: str) -> list[dict]:
        with self.lock:
            return [dict(event) for event in self.events if event.get("transmissionId") == transmission_id]


class ControlHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    @property
    def state(self) -> State:
        return self.server.proxy_state  # type: ignore[attr-defined]

    def _read(self) -> dict:
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8"))

    def _json(self, status: int, value: dict) -> None:
        raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path != "/__udp_proxy/events":
            self._json(404, {"error": "NOT_FOUND"})
            return
        transmission_id = parse_qs(parsed.query).get("transmissionId", [""])[0]
        self._json(200, {"events": self.state.events_for(transmission_id)})

    def do_POST(self):
        if self.path == "/__udp_proxy/config":
            try:
                self.state.configure(self._read())
                self._json(200, {"status": "CONFIGURED"})
            except (KeyError, ValueError, json.JSONDecodeError):
                self._json(400, {"error": "INVALID_PROXY_CONFIG"})
        elif self.path == "/__udp_proxy/shutdown":
            self._json(200, {"status": "SHUTTING_DOWN"})
            self.state.running = False
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self._json(404, {"error": "NOT_FOUND"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream-host", default="127.0.0.1")
    parser.add_argument("--upstream-port", type=int, required=True)
    parser.add_argument("--data-port", type=int, default=0)
    parser.add_argument("--control-port", type=int, default=0)
    args = parser.parse_args()
    state = State(args.upstream_host, args.upstream_port)
    client_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client_sock.bind(("127.0.0.1", args.data_port))
    client_sock.settimeout(0.2)
    upstream_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    upstream_sock.bind(("127.0.0.1", 0))
    upstream_sock.settimeout(0.2)

    def client_loop() -> None:
        while state.running:
            try:
                raw, peer = client_sock.recvfrom(65507)
            except socket.timeout:
                continue
            except ConnectionResetError:
                # Windows reports an ICMP Port Unreachable from a previously
                # closed UDP client on the next recvfrom.  That is a per-peer
                # datagram failure, not a reason to terminate the shared proxy.
                continue
            except OSError:
                break
            try:
                envelope = json.loads(raw.decode("utf-8"))
                transmission_id, attempt = envelope["transmissionId"], int(envelope["attempt"])
                config = state.config(transmission_id)
            except (KeyError, ValueError, json.JSONDecodeError):
                continue
            state.log("request_datagram_received", transmission_id, attempt, bytes=len(raw))
            if config["dropPhase"] == "REQUEST" and attempt <= config["dropAttempts"]:
                state.log("request_datagram_dropped", transmission_id, attempt, bytes=len(raw))
                continue
            if config["oneWayDelayMs"]:
                time.sleep(config["oneWayDelayMs"] / 1000)
            with state.lock:
                state.clients[(transmission_id, attempt)] = peer
            upstream_sock.sendto(raw, state.upstream)
            state.log("request_datagram_forwarded", transmission_id, attempt, bytes=len(raw))

    def upstream_loop() -> None:
        while state.running:
            try:
                raw, _ = upstream_sock.recvfrom(65507)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                envelope = json.loads(raw.decode("utf-8"))
                transmission_id, attempt = envelope["transmissionId"], int(envelope["attempt"])
                config = state.config(transmission_id)
                with state.lock:
                    peer = state.clients[(transmission_id, attempt)]
            except (KeyError, ValueError, json.JSONDecodeError):
                continue
            state.log("response_datagram_received", transmission_id, attempt, bytes=len(raw), status=envelope.get("status"))
            if config["dropPhase"] == "RESPONSE" and attempt <= config["dropAttempts"]:
                state.log("response_datagram_dropped", transmission_id, attempt, bytes=len(raw))
                continue
            if config["oneWayDelayMs"]:
                time.sleep(config["oneWayDelayMs"] / 1000)
            client_sock.sendto(raw, peer)
            state.log("response_datagram_delivered", transmission_id, attempt, bytes=len(raw))

    threading.Thread(target=client_loop, daemon=True).start()
    threading.Thread(target=upstream_loop, daemon=True).start()
    control = ThreadingHTTPServer(("127.0.0.1", args.control_port), ControlHandler)
    control.proxy_state = state  # type: ignore[attr-defined]
    print(json.dumps({"status": "READY", "host": "127.0.0.1", "dataPort": client_sock.getsockname()[1], "controlPort": control.server_address[1]}), flush=True)
    try:
        control.serve_forever()
    finally:
        state.running = False
        client_sock.close()
        upstream_sock.close()
        control.server_close()


if __name__ == "__main__":
    main()
