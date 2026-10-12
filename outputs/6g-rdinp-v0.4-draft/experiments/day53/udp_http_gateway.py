from __future__ import annotations

import argparse
import http.client
import json
import socket
import threading


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend-host", default="127.0.0.1")
    parser.add_argument("--backend-port", type=int, required=True)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", args.port))
    print(json.dumps({"status": "READY", "host": "127.0.0.1", "port": sock.getsockname()[1]}), flush=True)

    def handle(raw: bytes, peer: tuple[str, int]) -> None:
        try:
            envelope = json.loads(raw.decode("utf-8"))
            body = json.dumps(envelope["body"], separators=(",", ":")).encode("utf-8")
            headers = {"Content-Type": "application/json", "Content-Length": str(len(body))}
            headers.update({str(key): str(value) for key, value in envelope.get("headers", {}).items()})
            connection = http.client.HTTPConnection(args.backend_host, args.backend_port, timeout=5)
            try:
                connection.request("POST", envelope["path"], body=body, headers=headers)
                response = connection.getresponse()
                response_raw = response.read()
                value = json.loads(response_raw.decode("utf-8"))
                result = {
                    "transmissionId": envelope["transmissionId"], "attempt": envelope["attempt"],
                    "status": response.status, "value": value,
                    "protocolVersion": response.getheader("X-RDINP-Protocol-Version", "0.4-draft"),
                }
            finally:
                connection.close()
        except Exception as exc:  # research gateway must return an observable failure
            result = {"transmissionId": envelope.get("transmissionId", "UNKNOWN") if "envelope" in locals() else "UNKNOWN", "attempt": envelope.get("attempt", 0) if "envelope" in locals() else 0, "status": 502, "value": {"error": type(exc).__name__}}
        sock.sendto(json.dumps(result, separators=(",", ":")).encode("utf-8"), peer)

    try:
        while True:
            raw, peer = sock.recvfrom(65507)
            threading.Thread(target=handle, args=(raw, peer), daemon=True).start()
    except (OSError, KeyboardInterrupt):
        pass
    finally:
        sock.close()


if __name__ == "__main__":
    main()
