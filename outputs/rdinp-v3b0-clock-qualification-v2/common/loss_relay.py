#!/usr/bin/env python3
from __future__ import print_function

"""Deterministic application relay for the V3-B0 clock qualification.

Only B0_PROBE_REQUEST and B0_PROBE_RESPONSE are subject to the frozen loss
schedule.  Every control message bypasses fault injection.  The relay uses a
separate UDP socket towards the backend so that replies can be associated with
the single accepted study run without trusting a client supplied return
address.
"""

import argparse
import json
import select
import socket
import sys
import time
from pathlib import Path

from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, load_plan, trial_by_id


PROBE_REQUEST = "B0_PROBE_REQUEST"
PROBE_RESPONSE = "B0_PROBE_RESPONSE"
MATRIX_START = "B0_CERT_START"
MATRIX_FINISH_ACK = "B0_MATRIX_FINISH_ACK"


def wall_ns():
    return int(time.time() * 1000000000)


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def is_plain_int(value):
    """Return true for JSON integers, but not JSON booleans."""

    return isinstance(value, int) and not isinstance(value, bool)


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen-host", default="0.0.0.0")
    parser.add_argument("--listen-port", type=int, required=True)
    parser.add_argument("--server-host", default="127.0.0.1")
    parser.add_argument("--server-port", type=int, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--ready-timeout-ms", type=int, required=True)
    parser.add_argument("--session-timeout-ms", type=int, required=True)
    parser.add_argument("--final-linger-ms", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ready-file", type=Path, required=True)
    args = parser.parse_args()

    if args.output_dir.exists() or args.ready_file.exists():
        raise SystemExit("refusing to overwrite relay evidence")
    args.output_dir.mkdir(parents=True)
    plan = load_plan(args.plan)
    if (args.listen_port != plan["externalUdpPort"] or
            args.server_port != plan["backendUdpPort"] or
            args.ready_timeout_ms != plan["serverReadyTimeoutMs"] or
            args.session_timeout_ms != plan["hostSessionTimeoutMs"] or
            args.final_linger_ms != plan["relayFinalLingerMs"]):
        raise SystemExit("relay runtime parameters differ from frozen plan")

    trials = trial_by_id(plan)
    ledger = HashLedger(args.output_dir / "relay-ledger.jsonl")
    errors = []
    invalid_messages = 0
    accepted_run_id = None
    accepted_attempt_ordinal = None
    accepted_client_peer = None
    client_by_trial = {}
    client_by_run = {}
    matrix_ack_seen = False
    termination_reason = "not-started"
    ready_deadline = time.monotonic() + args.ready_timeout_ms / 1000.0
    session_deadline = None
    final_deadline = None
    counters = {
        "externalClientIngress": 0,
        "externalClientEgress": 0,
        "requestIngress": 0,
        "requestDropped": 0,
        "requestForwarded": 0,
        "responseIngress": 0,
        "responseDropped": 0,
        "responseForwarded": 0,
        "clientControlForwarded": 0,
        "serverControlForwarded": 0,
    }
    downstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server_address = (socket.gethostbyname(args.server_host), args.server_port)

    def record(event, payload=None, peer=None, **fields):
        item = {"event": event, "wallNs": str(wall_ns()),
                "monotonicNs": str(monotonic_ns())}
        if payload is not None:
            item["payloadSha256"] = sha256_bytes(payload)
            item["payloadBytes"] = len(payload)
        if peer is not None:
            item["peer"] = "%s:%d" % peer
        item.update(fields)
        ledger.append(item)

    def invalid(reason, payload, peer, direction, message=None):
        item_type = message.get("type") if isinstance(message, dict) else None
        record("RELAY_MESSAGE_REJECT", payload=payload, peer=peer,
               direction=direction, reason=reason, messageType=item_type)

    success = False
    try:
        downstream.bind((args.listen_host, args.listen_port))
        upstream.bind(("127.0.0.1", 0))
        args.ready_file.parent.mkdir(parents=True, exist_ok=True)
        args.ready_file.write_text("ready\n", encoding="ascii")
        print(json.dumps({
            "event": "V3B0_RELAY_READY",
            "listenHost": args.listen_host,
            "listenPort": args.listen_port,
            "serverHost": server_address[0],
            "serverPort": server_address[1],
            "upstreamPort": upstream.getsockname()[1],
        }, sort_keys=True), flush=True)
        record("RELAY_READY", listenHost=args.listen_host,
               listenPort=args.listen_port, serverHost=server_address[0],
               serverPort=server_address[1],
               upstreamPort=upstream.getsockname()[1])

        while True:
            now = time.monotonic()
            if final_deadline is not None:
                deadline = final_deadline
                expiry_reason = "final-linger-complete"
            elif session_deadline is not None:
                deadline = session_deadline
                expiry_reason = "session-timeout"
            else:
                deadline = ready_deadline
                expiry_reason = "ready-timeout"
            remaining = deadline - now
            if remaining <= 0:
                termination_reason = expiry_reason
                if expiry_reason == "final-linger-complete" and matrix_ack_seen:
                    success = True
                else:
                    errors.append(expiry_reason)
                break

            readable, _, _ = select.select(
                [downstream, upstream], [], [], min(0.25, remaining))
            for current in readable:
                payload, peer = current.recvfrom(65535)
                direction = ("CLIENT_TO_SERVER" if current is downstream
                             else "SERVER_TO_CLIENT")
                if current is upstream and peer != server_address:
                    invalid_messages += 1
                    errors.append("unexpected-upstream-peer")
                    invalid("unexpected-upstream-peer", payload, peer,
                            direction)
                    continue

                if current is downstream:
                    counters["externalClientIngress"] += 1
                    record("RELAY_EXTERNAL_INGRESS", payload=payload, peer=peer,
                           direction=direction)
                else:
                    record("RELAY_BACKEND_INGRESS", payload=payload, peer=peer,
                           direction=direction)

                try:
                    message = json.loads(payload.decode("utf-8"), parse_constant=reject_nonfinite)
                except (ValueError, UnicodeDecodeError) as exc:
                    invalid_messages += 1
                    errors.append("invalid-json")
                    invalid("invalid-json:" + str(exc), payload, peer,
                            direction)
                    continue
                if not isinstance(message, dict):
                    invalid_messages += 1
                    errors.append("json-not-object")
                    invalid("json-not-object", payload, peer, direction,
                            message)
                    continue
                if (message.get("protocol") != PROTOCOL or
                        message.get("version") != VERSION):
                    invalid_messages += 1
                    errors.append("foreign-protocol")
                    invalid("foreign-protocol", payload, peer, direction,
                            message)
                    continue

                message_type = message.get("type")
                run_id = message.get("studyRunId")
                trial_id = message.get("trialId")
                probe_id = message.get("probeId")
                sequence = message.get("sequence")
                attempt = message.get("attempt")

                if accepted_run_id is None:
                    if (current is downstream and message_type == MATRIX_START and
                            isinstance(run_id, str) and run_id and
                            is_plain_int(message.get("attemptOrdinal")) and
                            1 <= message["attemptOrdinal"] <=
                            plan["maximumFreshRunAttempts"]):
                        accepted_run_id = run_id
                        accepted_attempt_ordinal = message["attemptOrdinal"]
                        accepted_client_peer = peer
                        session_deadline = (time.monotonic() +
                                            args.session_timeout_ms / 1000.0)
                    else:
                        invalid_messages += 1
                        errors.append("message-before-study-start")
                        invalid("message-before-study-start", payload, peer,
                                direction, message)
                        continue
                elif run_id != accepted_run_id:
                    invalid_messages += 1
                    errors.append("study-run-mismatch")
                    invalid("study-run-mismatch", payload, peer, direction,
                            message)
                    continue
                elif (message_type == MATRIX_START and
                      message.get("attemptOrdinal") != accepted_attempt_ordinal):
                    invalid_messages += 1
                    errors.append("attempt-ordinal-mismatch")
                    invalid("attempt-ordinal-mismatch", payload, peer,
                            direction, message)
                    continue

                if current is downstream and peer != accepted_client_peer:
                    invalid_messages += 1
                    errors.append("client-peer-mismatch")
                    invalid("client-peer-mismatch", payload, peer, direction,
                            message)
                    continue

                if current is downstream:
                    if run_id:
                        client_by_run[run_id] = peer
                    if trial_id is not None:
                        client_by_trial[(run_id, trial_id)] = peer

                    if message_type == PROBE_REQUEST:
                        counters["requestIngress"] += 1
                        trial = trials.get(trial_id)
                        identity_valid = bool(
                            trial is not None and
                            probe_id == "%s:%s" % (run_id, trial_id) and
                            is_plain_int(sequence) and
                            is_plain_int(attempt) and
                            1 <= sequence <= trial["sampleTarget"] and
                            1 <= attempt <= plan["maxAttemptsPerRoundTrip"])
                        if not identity_valid:
                            invalid_messages += 1
                            errors.append("invalid-request-identity:" +
                                          str(trial_id))
                            invalid("invalid-request-identity", payload, peer,
                                    direction, message)
                            continue
                        drop = bool(
                            sequence == trial["targetSequence"] and
                            attempt in trial["requestDropAttempts"])
                        record("RELAY_REQUEST_DECISION", payload=payload,
                               peer=peer, direction=direction,
                               decision="DROP" if drop else "FORWARD",
                               studyRunId=run_id, trialId=trial_id,
                               probeId=probe_id, sequence=sequence,
                               attempt=attempt)
                        if drop:
                            counters["requestDropped"] += 1
                            continue
                        upstream.sendto(payload, server_address)
                        counters["requestForwarded"] += 1
                        continue

                    # Control traffic is never subject to the loss schedule.
                    upstream.sendto(payload, server_address)
                    counters["clientControlForwarded"] += 1
                    record("RELAY_CONTROL_FORWARD", payload=payload,
                           peer=peer, direction=direction,
                           studyRunId=run_id, trialId=trial_id,
                           probeId=probe_id, messageType=message_type,
                           controlAttempt=message.get("controlAttempt"))
                    continue

                if message_type == PROBE_RESPONSE:
                    counters["responseIngress"] += 1
                    trial = trials.get(trial_id)
                    client_address = client_by_trial.get((run_id, trial_id))
                    identity_valid = bool(
                        trial is not None and client_address is not None and
                        probe_id == "%s:%s" % (run_id, trial_id) and
                        is_plain_int(sequence) and
                        is_plain_int(attempt) and
                        1 <= sequence <= trial["sampleTarget"] and
                        1 <= attempt <= plan["maxAttemptsPerRoundTrip"])
                    if not identity_valid:
                        invalid_messages += 1
                        errors.append("invalid-response-identity:" +
                                      str(trial_id))
                        invalid("invalid-response-identity", payload, peer,
                                direction, message)
                        continue
                    drop = bool(
                        sequence == trial["targetSequence"] and
                        attempt in trial["responseDropAttempts"])
                    record("RELAY_RESPONSE_DECISION", payload=payload,
                           peer=peer, direction=direction,
                           decision="DROP" if drop else "FORWARD",
                           studyRunId=run_id, trialId=trial_id,
                           probeId=probe_id, sequence=sequence,
                           attempt=attempt)
                    if drop:
                        counters["responseDropped"] += 1
                        continue
                    downstream.sendto(payload, client_address)
                    counters["responseForwarded"] += 1
                    counters["externalClientEgress"] += 1
                    record("RELAY_EXTERNAL_EGRESS", payload=payload,
                           peer=client_address, direction=direction,
                           studyRunId=run_id, trialId=trial_id,
                           probeId=probe_id, messageType=message_type,
                           sequence=sequence, attempt=attempt)
                    continue

                client_address = (client_by_trial.get((run_id, trial_id))
                                  if trial_id is not None
                                  else client_by_run.get(run_id))
                if client_address is None:
                    invalid_messages += 1
                    errors.append("missing-client-address:" +
                                  str(message_type))
                    invalid("missing-client-address", payload, peer,
                            direction, message)
                    continue
                downstream.sendto(payload, client_address)
                counters["serverControlForwarded"] += 1
                counters["externalClientEgress"] += 1
                record("RELAY_EXTERNAL_EGRESS", payload=payload,
                       peer=client_address, direction=direction,
                       studyRunId=run_id, trialId=trial_id,
                       probeId=probe_id, messageType=message_type,
                       controlAttempt=message.get("controlAttempt"))
                if (message_type == MATRIX_FINISH_ACK and
                        message.get("accepted") is True):
                    matrix_ack_seen = True
                    final_deadline = (time.monotonic() +
                                      args.final_linger_ms / 1000.0)

    except Exception as exc:
        errors.append("relay-exception:" + str(exc))
        try:
            record("RELAY_EXCEPTION", reason=str(exc))
        except Exception:
            pass
    finally:
        downstream.close()
        upstream.close()
        try:
            if args.ready_file.exists():
                args.ready_file.unlink()
        except OSError as exc:
            errors.append("ready-file-cleanup:" + str(exc))
        finally:
            ledger.close()

    unique_errors = []
    for item in errors:
        if item not in unique_errors:
            unique_errors.append(item)
    valid = bool(success and matrix_ack_seen and not unique_errors)
    summary = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "study": plan["study"],
        "studyRunId": accepted_run_id,
        "attemptOrdinal": accepted_attempt_ordinal,
        "planSha256": plan["planSha256"],
        "instrumentBuildSha256": plan["instrumentBuildSha256"],
        "counters": counters,
        "invalidMessageCount": invalid_messages,
        "matrixAckSeen": matrix_ack_seen,
        "runtimeParameters": {
            "listenHost": args.listen_host,
            "listenPort": args.listen_port,
            "serverHost": server_address[0],
            "serverPort": server_address[1],
            "readyTimeoutMs": args.ready_timeout_ms,
            "sessionTimeoutMs": args.session_timeout_ms,
            "finalLingerMs": args.final_linger_ms,
        },
        "terminationReason": termination_reason,
        "ledgerChainHead": ledger.chain_head,
        "pcapCaptured": None,
        "evidenceClass": plan["evidenceClass"],
        "errors": unique_errors,
        "valid": valid,
    }
    write_json(args.output_dir / "relay-summary.json", summary)
    print(json.dumps({"event": "V3B0_RELAY_COMPLETE",
                      "summary": summary}, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
