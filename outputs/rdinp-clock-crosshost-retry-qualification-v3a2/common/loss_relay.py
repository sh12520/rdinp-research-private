#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import select
import socket
import sys
import time

from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, load_plan, trial_by_id


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def unix_ns():
    return int(time.time() * 1000000000)


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen-host", default="0.0.0.0")
    parser.add_argument("--listen-port", type=int, required=True)
    parser.add_argument("--server-host", default="127.0.0.1")
    parser.add_argument("--server-port", type=int, required=True)
    parser.add_argument("--plan", type=pathlib.Path, required=True)
    parser.add_argument("--ready-timeout-ms", type=int, required=True)
    parser.add_argument("--session-timeout-ms", type=int, required=True)
    parser.add_argument("--final-linger-ms", type=int, required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    parser.add_argument("--ready-file", type=pathlib.Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit("refusing to overwrite relay output directory")
    if args.ready_file.exists():
        raise SystemExit("refusing to overwrite relay ready file")
    args.output_dir.mkdir(parents=True)
    plan = load_plan(args.plan)
    trial_map = trial_by_id(plan)
    ledger = HashLedger(args.output_dir / "relay-ledger.jsonl")
    errors = []
    invalid_messages = 0
    client_by_trial = {}
    client_by_run = {}
    counters = {
        "requestIngress": 0, "requestDropped": 0, "requestForwarded": 0,
        "responseIngress": 0, "responseDropped": 0, "responseForwarded": 0,
        "clientControlForwarded": 0, "serverControlForwarded": 0,
        "abortClientForwarded": 0, "abortServerForwarded": 0,
    }
    ready_deadline = time.monotonic() + args.ready_timeout_ms / 1000.0
    session_deadline = None
    final_deadline = None
    matrix_ack_seen = False
    abort_seen = False
    abort_ack_seen = False
    abort_deadline = None
    abort_failure_class = None
    final_reason = None
    accepted_study_run_id = None
    termination_reason = "not-started"
    downstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def record(event, payload=None, peer=None, **fields):
        item = {"event": event, "unixNs": str(unix_ns()),
                "monotonicNs": str(monotonic_ns())}
        if payload is not None:
            item["payloadSha256"] = sha256_bytes(payload)
            item["payloadBytes"] = len(payload)
        if peer is not None:
            item["peer"] = "%s:%d" % peer
        item.update(fields)
        ledger.append(item)

    success = False
    try:
        downstream.bind((args.listen_host, args.listen_port))
        upstream.bind(("127.0.0.1", 0))
        args.ready_file.parent.mkdir(parents=True, exist_ok=True)
        args.ready_file.write_text("ready\n", encoding="ascii")
        print(json.dumps({"event": "V3A2_RELAY_READY", "host": args.listen_host,
                          "port": args.listen_port, "serverPort": args.server_port},
                         sort_keys=True), flush=True)
        record("RELAY_READY", listenHost=args.listen_host, listenPort=args.listen_port,
               upstreamPort=upstream.getsockname()[1])
        while True:
            now = time.monotonic()
            if final_deadline is not None:
                deadline = final_deadline
                reason = final_reason or "final-linger-complete"
            elif abort_deadline is not None:
                deadline = abort_deadline
                reason = "abort-ack-timeout"
            elif session_deadline is not None:
                deadline = session_deadline
                reason = "session-timeout"
            else:
                deadline = ready_deadline
                reason = "ready-timeout"
            remaining = deadline - now
            if remaining <= 0:
                termination_reason = reason
                if reason == "final-linger-complete" and matrix_ack_seen:
                    success = True
                elif reason == "abort-linger-complete" and abort_ack_seen:
                    errors.append("matrix-aborted:" + str(abort_failure_class))
                else:
                    errors.append(reason)
                break
            readable, _, _ = select.select([downstream, upstream], [], [], min(0.25, remaining))
            for current in readable:
                payload, address = current.recvfrom(16384)
                try:
                    message = json.loads(payload.decode("utf-8"))
                except (ValueError, UnicodeDecodeError) as exc:
                    invalid_messages += 1
                    errors.append("invalid-json")
                    record("RELAY_INVALID_JSON", payload=payload, peer=address,
                           direction="CLIENT_TO_SERVER" if current is downstream else "SERVER_TO_CLIENT",
                           reason=str(exc))
                    continue
                if not isinstance(message, dict):
                    invalid_messages += 1
                    errors.append("json-not-object")
                    record("RELAY_JSON_NOT_OBJECT", payload=payload, peer=address,
                           direction="CLIENT_TO_SERVER" if current is downstream
                           else "SERVER_TO_CLIENT")
                    continue
                if (message.get("protocol") != PROTOCOL or
                        message.get("version") != VERSION):
                    invalid_messages += 1
                    errors.append("foreign-protocol")
                    record("RELAY_FOREIGN_PROTOCOL", payload=payload, peer=address,
                           messageType=message.get("type"))
                    continue
                message_type = message.get("type")
                study_run_id = message.get("studyRunId")
                trial_id = message.get("trialId")
                probe_id = message.get("probeId")
                sequence = message.get("sequence")
                attempt = message.get("attempt")

                if accepted_study_run_id is None:
                    if (current is downstream and
                            message_type in ("QUAL_TRIAL_START", "QUAL_MATRIX_ABORT") and
                            isinstance(study_run_id, str) and study_run_id):
                        accepted_study_run_id = study_run_id
                    else:
                        invalid_messages += 1
                        errors.append("message-before-study-start")
                        record("RELAY_RUN_REJECT", payload=payload, peer=address,
                               studyRunId=study_run_id, messageType=message_type)
                        continue
                elif study_run_id != accepted_study_run_id:
                    invalid_messages += 1
                    errors.append("study-run-mismatch")
                    record("RELAY_RUN_REJECT", payload=payload, peer=address,
                           studyRunId=study_run_id, messageType=message_type)
                    continue

                if current is downstream:
                    if session_deadline is None:
                        session_deadline = time.monotonic() + args.session_timeout_ms / 1000.0
                    if trial_id is not None:
                        client_by_trial[(study_run_id, trial_id)] = address
                    if study_run_id is not None:
                        client_by_run[study_run_id] = address
                    if message_type == "QUAL_MATRIX_ABORT":
                        if not abort_seen:
                            abort_seen = True
                            abort_failure_class = message.get("failureClass")
                            abort_deadline = (
                                time.monotonic() +
                                (plan["abortAttempts"] * plan["abortTimeoutMs"] /
                                 1000.0) +
                                (args.final_linger_ms / 1000.0))
                        upstream.sendto(payload, (args.server_host, args.server_port))
                        counters["clientControlForwarded"] += 1
                        counters["abortClientForwarded"] += 1
                        record("RELAY_ABORT_FORWARD", payload=payload, peer=address,
                               direction="CLIENT_TO_SERVER", messageType=message_type,
                               studyRunId=study_run_id, trialId=trial_id,
                               probeId=probe_id,
                               failureClass=message.get("failureClass"),
                               diffDigest=message.get("diffDigest"),
                               controlAttempt=message.get("controlAttempt"))
                        continue
                    if message_type == "CLOCK_PROBE_REQUEST":
                        counters["requestIngress"] += 1
                        trial = trial_map.get(trial_id)
                        valid_identity = bool(
                            trial is not None and probe_id == "%s:%s" % (study_run_id, trial_id) and
                            isinstance(sequence, int) and isinstance(attempt, int) and
                            1 <= sequence <= 25 and 1 <= attempt <= 9)
                        if not valid_identity:
                            invalid_messages += 1
                            errors.append("invalid-request-identity:" + str(trial_id))
                            record("RELAY_REQUEST_REJECT", payload=payload, peer=address,
                                   studyRunId=study_run_id, trialId=trial_id,
                                   probeId=probe_id, sequence=sequence, attempt=attempt)
                            continue
                        drop = bool(sequence == trial["targetSequence"] and
                                    attempt in trial["requestDropAttempts"])
                        record("RELAY_REQUEST_DECISION", payload=payload, peer=address,
                               direction="CLIENT_TO_SERVER", decision="DROP" if drop else "FORWARD",
                               studyRunId=study_run_id, trialId=trial_id, probeId=probe_id,
                               sequence=sequence, attempt=attempt)
                        if drop:
                            counters["requestDropped"] += 1
                            continue
                        upstream.sendto(payload, (args.server_host, args.server_port))
                        counters["requestForwarded"] += 1
                        continue
                    upstream.sendto(payload, (args.server_host, args.server_port))
                    counters["clientControlForwarded"] += 1
                    record("RELAY_CONTROL_FORWARD", payload=payload, peer=address,
                           direction="CLIENT_TO_SERVER", messageType=message_type,
                           studyRunId=study_run_id, trialId=trial_id,
                           probeId=probe_id, controlAttempt=message.get("controlAttempt"))
                    continue

                if message_type == "CLOCK_PROBE_RESPONSE":
                    counters["responseIngress"] += 1
                    trial = trial_map.get(trial_id)
                    client_address = client_by_trial.get((study_run_id, trial_id))
                    valid_identity = bool(
                        trial is not None and client_address is not None and
                        probe_id == "%s:%s" % (study_run_id, trial_id) and
                        isinstance(sequence, int) and isinstance(attempt, int) and
                        1 <= sequence <= 25 and 1 <= attempt <= 9)
                    if not valid_identity:
                        invalid_messages += 1
                        errors.append("invalid-response-identity:" + str(trial_id))
                        record("RELAY_RESPONSE_REJECT", payload=payload, peer=address,
                               studyRunId=study_run_id, trialId=trial_id,
                               probeId=probe_id, sequence=sequence, attempt=attempt)
                        continue
                    drop = bool(sequence == trial["targetSequence"] and
                                attempt in trial["responseDropAttempts"])
                    record("RELAY_RESPONSE_DECISION", payload=payload, peer=address,
                           direction="SERVER_TO_CLIENT", decision="DROP" if drop else "FORWARD",
                           studyRunId=study_run_id, trialId=trial_id, probeId=probe_id,
                           sequence=sequence, attempt=attempt)
                    if drop:
                        counters["responseDropped"] += 1
                        continue
                    downstream.sendto(payload, client_address)
                    counters["responseForwarded"] += 1
                    continue

                client_address = (client_by_trial.get((study_run_id, trial_id))
                                  if trial_id is not None else client_by_run.get(study_run_id))
                if client_address is None:
                    invalid_messages += 1
                    errors.append("missing-client-address:" + str(message_type))
                    record("RELAY_CONTROL_REJECT", payload=payload, peer=address,
                           direction="SERVER_TO_CLIENT", messageType=message_type,
                           studyRunId=study_run_id, trialId=trial_id)
                    continue
                downstream.sendto(payload, client_address)
                counters["serverControlForwarded"] += 1
                if message_type == "QUAL_MATRIX_ABORT_ACK":
                    counters["abortServerForwarded"] += 1
                record("RELAY_CONTROL_FORWARD", payload=payload, peer=address,
                       direction="SERVER_TO_CLIENT", messageType=message_type,
                       studyRunId=study_run_id, trialId=trial_id,
                       probeId=probe_id, controlAttempt=message.get("controlAttempt"))
                if message_type == "QUAL_MATRIX_FINISH_ACK" and message.get("accepted"):
                    matrix_ack_seen = True
                    final_deadline = time.monotonic() + args.final_linger_ms / 1000.0
                    final_reason = "final-linger-complete"
                if (message_type == "QUAL_MATRIX_ABORT_ACK" and
                        message.get("accepted") is True and
                        message.get("aborted") is True):
                    abort_ack_seen = True
                    abort_deadline = None
                    final_deadline = time.monotonic() + args.final_linger_ms / 1000.0
                    final_reason = "abort-linger-complete"
    except Exception as exc:
        errors.append("relay-exception:" + str(exc))
        record("RELAY_EXCEPTION", reason=str(exc))
    finally:
        downstream.close()
        upstream.close()
        if args.ready_file.exists():
            args.ready_file.unlink()
        ledger.close()

    deduplicated = []
    for item in errors:
        if item not in deduplicated:
            deduplicated.append(item)
    valid = bool(success and matrix_ack_seen and not deduplicated)
    summary = {
        "protocol": PROTOCOL, "version": VERSION, "study": plan["study"],
        "studyRunId": accepted_study_run_id, "planSha256": plan["planSha256"],
        "counters": counters,
        "invalidMessageCount": invalid_messages, "matrixAckSeen": matrix_ack_seen,
        "abortSeen": abort_seen, "abortAckSeen": abort_ack_seen,
        "abortFailureClass": abort_failure_class,
        "runtimeParameters": {
            "listenHost": args.listen_host, "listenPort": args.listen_port,
            "serverHost": args.server_host, "serverPort": args.server_port,
            "readyTimeoutMs": args.ready_timeout_ms,
            "sessionTimeoutMs": args.session_timeout_ms,
            "finalLingerMs": args.final_linger_ms,
        },
        "terminationReason": termination_reason, "ledgerChainHead": ledger.chain_head,
        "pcapCaptured": None,
        "evidenceClass": "APPLICATION_RELAY_LEDGER_NOT_PCAP",
        "errors": deduplicated, "valid": valid,
    }
    write_json(args.output_dir / "relay-summary.json", summary)
    print(json.dumps({"event": "V3A2_RELAY_COMPLETE", "summary": summary}, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
