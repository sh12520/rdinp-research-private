#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import socket
import sys
import time

from retry_budget import round_trip_attempt_budget


def realtime_ns():
    return int(time.time() * 1000000000)


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def add_event(events, name, **fields):
    item = {"event": name, "atNs": realtime_ns(), "monotonicNs": monotonic_ns()}
    item.update(fields)
    events.append(item)


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--expected-samples", type=int, required=True)
    parser.add_argument("--burst-bound", type=int, required=True)
    parser.add_argument("--ready-timeout-ms", type=int, required=True)
    parser.add_argument("--session-timeout-ms", type=int, required=True)
    parser.add_argument("--finish-linger-ms", type=int, required=True)
    parser.add_argument("--events-output", type=pathlib.Path, required=True)
    parser.add_argument("--summary-output", type=pathlib.Path, required=True)
    args = parser.parse_args()

    if args.expected_samples < 1 or args.burst_bound < 0:
        raise SystemExit("invalid expected-samples or burst-bound")
    if min(args.ready_timeout_ms, args.session_timeout_ms, args.finish_linger_ms) < 1:
        raise SystemExit("timeouts must be positive")
    for target in (args.events_output, args.summary_output):
        if target.exists():
            raise SystemExit("refusing to overwrite " + str(target))
        target.parent.mkdir(parents=True, exist_ok=True)

    max_attempts = round_trip_attempt_budget(args.burst_bound)
    events = []
    errors = []
    response_cache = {}
    unique_sequences = set()
    locked_probe_id = None
    duplicate_requests = 0
    invalid_messages = 0
    finish_messages = 0
    finish_accepted = False
    client_status = None
    termination_reason = "not-started"
    ready_started = time.monotonic()
    ready_deadline = ready_started + args.ready_timeout_ms / 1000.0
    session_deadline = None
    finish_deadline = None
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    success = False

    try:
        sock.bind((args.host, args.port))
        print(json.dumps({"event": "CLOCK_SERVER_READY", "host": args.host,
                          "port": args.port, "burstBound": args.burst_bound,
                          "maxAttempts": max_attempts}, sort_keys=True), flush=True)
        add_event(events, "SERVER_READY", host=args.host, port=args.port)

        while True:
            now = time.monotonic()
            if session_deadline is None:
                active_deadline = ready_deadline
                deadline_name = "ready-timeout"
            else:
                active_deadline = session_deadline
                deadline_name = "session-timeout"
                if finish_deadline is not None:
                    active_deadline = min(active_deadline, finish_deadline)
                    if active_deadline == finish_deadline:
                        deadline_name = "finish-linger-complete"

            remaining = active_deadline - now
            if remaining <= 0:
                termination_reason = deadline_name
                if deadline_name == "finish-linger-complete":
                    if finish_accepted:
                        success = True
                    else:
                        errors.append("finish-not-accepted")
                else:
                    errors.append(deadline_name)
                break

            sock.settimeout(min(1.0, remaining))
            try:
                payload, address = sock.recvfrom(8192)
            except socket.timeout:
                continue

            try:
                message = json.loads(payload.decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                invalid_messages += 1
                add_event(events, "SERVER_INVALID_MESSAGE", peer="%s:%d" % address,
                          reason=str(exc))
                continue

            message_type = message.get("type")
            if message_type == "CLOCK_PROBE_REQUEST":
                try:
                    probe_id = str(message["probeId"])
                    sequence = int(message["sequence"])
                    attempt = int(message["attempt"])
                    client_send_ns = int(message["clientSendNs"])
                except (KeyError, TypeError, ValueError) as exc:
                    invalid_messages += 1
                    add_event(events, "SERVER_INVALID_REQUEST", reason=str(exc))
                    continue
                if not probe_id or not (1 <= sequence <= args.expected_samples) or not (1 <= attempt <= max_attempts):
                    invalid_messages += 1
                    add_event(events, "SERVER_INVALID_REQUEST", probeId=probe_id,
                              sequence=sequence, attempt=attempt, reason="range")
                    continue

                if locked_probe_id is None:
                    locked_probe_id = probe_id
                    session_deadline = time.monotonic() + args.session_timeout_ms / 1000.0
                    add_event(events, "SERVER_SESSION_LOCKED", probeId=probe_id)
                if probe_id != locked_probe_id:
                    add_event(events, "SERVER_FOREIGN_PROBE_IGNORED", probeId=probe_id,
                              sequence=sequence, attempt=attempt)
                    continue

                key = (probe_id, sequence, attempt)
                cached = response_cache.get(key)
                if cached is not None:
                    if cached[0] != client_send_ns:
                        invalid_messages += 1
                        add_event(events, "SERVER_ATTEMPT_ID_COLLISION", probeId=probe_id,
                                  sequence=sequence, attempt=attempt)
                        continue
                    sock.sendto(cached[1], address)
                    duplicate_requests += 1
                    add_event(events, "SERVER_DUPLICATE_REPLAY", probeId=probe_id,
                              sequence=sequence, attempt=attempt,
                              peer="%s:%d" % address)
                    continue

                server_receive_ns = realtime_ns()
                response = {
                    "type": "CLOCK_PROBE_RESPONSE",
                    "probeId": probe_id,
                    "sequence": sequence,
                    "attempt": attempt,
                    "clientSendNs": client_send_ns,
                    "serverReceiveNs": server_receive_ns,
                    "serverSendNs": realtime_ns(),
                }
                wire = json.dumps(response, sort_keys=True, separators=(",", ":")).encode("utf-8")
                response_cache[key] = (client_send_ns, wire)
                sock.sendto(wire, address)
                unique_sequences.add(sequence)
                add_event(events, "SERVER_RESPONSE", probeId=probe_id,
                          sequence=sequence, attempt=attempt,
                          clientSendNs=client_send_ns,
                          serverReceiveNs=response["serverReceiveNs"],
                          serverSendNs=response["serverSendNs"],
                          peer="%s:%d" % address)
                continue

            if message_type == "CLOCK_PROBE_FINISH":
                try:
                    probe_id = str(message["probeId"])
                    attempt = int(message["attempt"])
                    status = str(message["clientStatus"])
                    completed = sorted(set(int(value) for value in message["completedSequences"]))
                except (KeyError, TypeError, ValueError) as exc:
                    invalid_messages += 1
                    add_event(events, "SERVER_INVALID_FINISH", reason=str(exc))
                    continue
                if not (1 <= attempt <= max_attempts):
                    invalid_messages += 1
                    add_event(events, "SERVER_INVALID_FINISH", probeId=probe_id,
                              attempt=attempt, reason="range")
                    continue
                if locked_probe_id is None or probe_id != locked_probe_id:
                    add_event(events, "SERVER_FOREIGN_FINISH_IGNORED", probeId=probe_id)
                    continue
                finish_messages += 1
                expected = list(range(1, args.expected_samples + 1))
                accepted = (status == "SUCCESS" and completed == expected and
                            sorted(unique_sequences) == expected)
                finish_accepted = finish_accepted or accepted
                client_status = status
                response = {
                    "type": "CLOCK_PROBE_FINISH_ACK",
                    "probeId": probe_id,
                    "attempt": attempt,
                    "accepted": accepted,
                    "serverUniqueSequences": sorted(unique_sequences),
                }
                wire = json.dumps(response, sort_keys=True, separators=(",", ":")).encode("utf-8")
                sock.sendto(wire, address)
                add_event(events, "SERVER_FINISH_ACK", probeId=probe_id,
                          attempt=attempt, accepted=accepted,
                          clientStatus=status,
                          completedSequences=completed)
                if finish_deadline is None:
                    finish_deadline = time.monotonic() + args.finish_linger_ms / 1000.0
                continue

            invalid_messages += 1
            add_event(events, "SERVER_UNKNOWN_MESSAGE", messageType=message_type)

    except KeyboardInterrupt:
        termination_reason = "operator-interrupt"
        errors.append("operator-interrupt")
        add_event(events, "SERVER_INTERRUPTED")
    except Exception as exc:
        termination_reason = "server-exception"
        errors.append("server-exception:" + str(exc))
        add_event(events, "SERVER_EXCEPTION", reason=str(exc))
    finally:
        sock.close()
        if success:
            add_event(events, "SERVER_COMPLETE", probeId=locked_probe_id)
        else:
            add_event(events, "SERVER_FAILED", probeId=locked_probe_id,
                      reason=termination_reason)
        args.events_output.write_text(
            "".join(json.dumps(item, sort_keys=True) + "\n" for item in events),
            encoding="utf-8")
        summary = {
            "study": "RDINP cross-host bounded-retry clock calibration",
            "version": "calibration-v2",
            "probeId": locked_probe_id,
            "expectedSamples": args.expected_samples,
            "burstBound": args.burst_bound,
            "maxAttemptsPerRoundTrip": max_attempts,
            "uniqueAttemptRecords": len(response_cache),
            "uniqueSequences": sorted(unique_sequences),
            "duplicateRequestCount": duplicate_requests,
            "invalidMessageCount": invalid_messages,
            "finishMessages": finish_messages,
            "finishAccepted": finish_accepted,
            "clientStatus": client_status,
            "terminationReason": termination_reason,
            "errors": errors,
            "valid": bool(success and finish_accepted and not errors),
        }
        write_json(args.summary_output, summary)

    event_name = "CLOCK_SERVER_COMPLETE" if summary["valid"] else "CLOCK_SERVER_FAILED"
    print(json.dumps({"event": event_name, "summary": summary}, sort_keys=True), flush=True)
    return 0 if summary["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
