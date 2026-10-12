from __future__ import annotations

import argparse
import json
import socket


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--trial", type=int, required=True)
    args = parser.parse_args()
    partial = json.dumps({"protocol": "6G-RDINP", "trial": args.trial, "messageType": "RESERVE_BUNDLE"})[:25].encode("utf-8")
    head = "\r\n".join([
        f"POST /rdinp/v0.4/negotiations/day51-neg-{args.trial}/bundle-reservations HTTP/1.1",
        f"Host: {args.host}", f"X-Request-ID: partial-{args.trial}",
        "Content-Type: application/json", f"Content-Length: {len(partial) + 80}",
        "Connection: close", "", "",
    ]).encode("ascii")
    with socket.create_connection((args.host, args.port), timeout=2) as connection:
        connection.sendall(head + partial)
        connection.shutdown(socket.SHUT_WR)


if __name__ == "__main__":
    main()
