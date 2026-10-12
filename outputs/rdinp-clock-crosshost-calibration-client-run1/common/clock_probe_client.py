#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import socket
import time
import uuid

from clock_bound import derive_certificate


def realtime_ns():
    return int(time.time() * 1000000000)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--samples", type=int, default=9)
    parser.add_argument("--spacing-ms", type=int, default=100)
    parser.add_argument("--timeout-ms", type=int, default=1000)
    parser.add_argument("--max-one-way-delay-ms", type=int, required=True)
    parser.add_argument("--timestamp-error-ms", type=int, required=True)
    parser.add_argument("--max-relative-drift-ppm", type=float, required=True)
    parser.add_argument("--valid-for-ms", type=int, required=True)
    parser.add_argument("--profile-max-clock-offset-ms", type=int, required=True)
    parser.add_argument("--initiator-id", default="clock-client")
    parser.add_argument("--responder-id", default="clock-server")
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()

    probe_id = "clock-" + uuid.uuid4().hex
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(args.timeout_ms / 1000.0)
    samples = []
    errors = []
    try:
        for sequence in range(1, args.samples + 1):
            c1 = realtime_ns()
            request = {"type": "CLOCK_PROBE_REQUEST", "probeId": probe_id,
                       "sequence": sequence, "clientSendNs": c1}
            sock.sendto(json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8"),
                        (args.host, args.port))
            try:
                payload, _ = sock.recvfrom(4096)
                c4 = realtime_ns()
                response = json.loads(payload.decode("utf-8"))
                if response.get("probeId") != probe_id or response.get("sequence") != sequence:
                    raise ValueError("probe identity mismatch")
                samples.append({
                    "sequence": sequence, "clientSendNs": c1,
                    "serverReceiveNs": int(response["serverReceiveNs"]),
                    "serverSendNs": int(response["serverSendNs"]),
                    "clientReceiveNs": c4,
                })
            except (socket.timeout, ValueError, KeyError, json.JSONDecodeError) as exc:
                errors.append("sample-%d:%s" % (sequence, str(exc)))
            if sequence < args.samples:
                time.sleep(args.spacing_ms / 1000.0)
    finally:
        sock.close()

    contract = {
        "certificateId": probe_id,
        "initiatorId": args.initiator_id,
        "responderId": args.responder_id,
        "maxOneWayDelayNs": args.max_one_way_delay_ms * 1000000,
        "timestampErrorNs": args.timestamp_error_ms * 1000000,
        "maxRelativeDriftPpm": args.max_relative_drift_ppm,
        "validForNs": args.valid_for_ms * 1000000,
        "profileMaxClockOffsetNs": args.profile_max_clock_offset_ms * 1000000,
    }
    certificate = derive_certificate(samples, contract)
    certificate["errors"] = errors + certificate["errors"]
    certificate["valid"] = not certificate["errors"] and len(samples) == args.samples
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(certificate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"certificateId": probe_id, "samples": len(samples),
                      "errors": certificate["errors"], "valid": certificate["valid"]}, sort_keys=True))
    return 0 if certificate["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

