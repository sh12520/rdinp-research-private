#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import socket
import time


def realtime_ns():
    return int(time.time() * 1000000000)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--requests", type=int, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--clock-offset-ns", type=int, default=0,
                        help="test-only injected server timestamp offset")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.host, args.port))
    records = []
    try:
        print(json.dumps({"event": "CLOCK_SERVER_READY", "host": args.host, "port": args.port}), flush=True)
        while len(records) < args.requests:
            payload, address = sock.recvfrom(4096)
            receive_ns = realtime_ns() + args.clock_offset_ns
            request = json.loads(payload.decode("utf-8"))
            if request.get("type") != "CLOCK_PROBE_REQUEST":
                continue
            response = {
                "type": "CLOCK_PROBE_RESPONSE",
                "probeId": request["probeId"],
                "sequence": request["sequence"],
                "clientSendNs": request["clientSendNs"],
                "serverReceiveNs": receive_ns,
                "serverSendNs": realtime_ns() + args.clock_offset_ns,
            }
            wire = json.dumps(response, sort_keys=True, separators=(",", ":")).encode("utf-8")
            sock.sendto(wire, address)
            records.append({"peer": "%s:%d" % address, "response": response})
    finally:
        sock.close()
        args.output.write_text("\n".join(json.dumps(item, sort_keys=True) for item in records) + "\n", encoding="utf-8")
    print(json.dumps({"event": "CLOCK_SERVER_COMPLETE", "requests": len(records)}), flush=True)


if __name__ == "__main__":
    main()

