#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import socket
import sys
import time

from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, expected_probe_key_sets, load_plan


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def unix_ns():
    return int(time.time() * 1000000000)


def wire(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def common_valid(message):
    return message.get("protocol") == PROTOCOL and message.get("version") == VERSION


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--plan", type=pathlib.Path, required=True)
    parser.add_argument("--ready-timeout-ms", type=int, required=True)
    parser.add_argument("--session-timeout-ms", type=int, required=True)
    parser.add_argument("--final-linger-ms", type=int, required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    parser.add_argument("--ready-file", type=pathlib.Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit("refusing to overwrite server output directory")
    if args.ready_file.exists():
        raise SystemExit("refusing to overwrite server ready file")
    args.output_dir.mkdir(parents=True)
    plan = load_plan(args.plan)
    trials = plan["trials"]
    events = HashLedger(args.output_dir / "server-events.jsonl")
    trial_ledger = HashLedger(args.output_dir / "server-trials.jsonl")
    errors = []
    invalid_messages = 0
    completed = []
    expected_index = 0
    study_run_id = None
    active = None
    response_cache = {}
    finish_cache = {}
    matrix_ack_cache = None
    final_deadline = None
    ready_deadline = time.monotonic() + args.ready_timeout_ms / 1000.0
    session_deadline = None
    termination_reason = "not-started"
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def add_event(name, payload=None, peer=None, **fields):
        record = {"event": name, "unixNs": str(unix_ns()),
                  "monotonicNs": str(monotonic_ns())}
        if payload is not None:
            record["payloadSha256"] = sha256_bytes(payload)
        if peer is not None:
            record["peer"] = "%s:%d" % peer
        record.update(fields)
        events.append(record)

    def send(document, address, event_name):
        payload = wire(document)
        sock.sendto(payload, address)
        add_event(event_name, payload=payload, peer=address,
                  studyRunId=document.get("studyRunId"),
                  trialId=document.get("trialId"),
                  probeId=document.get("probeId"),
                  sequence=document.get("sequence"),
                  attempt=document.get("attempt"),
                  controlAttempt=document.get("controlAttempt"))
        return payload

    success = False
    try:
        sock.bind((args.host, args.port))
        args.ready_file.parent.mkdir(parents=True, exist_ok=True)
        args.ready_file.write_text("ready\n", encoding="ascii")
        print(json.dumps({"event": "V3A_SERVER_READY", "host": args.host,
                          "port": args.port, "trials": len(trials)}, sort_keys=True),
              flush=True)
        add_event("SERVER_READY", host=args.host, port=args.port)
        while True:
            now = time.monotonic()
            if final_deadline is not None:
                deadline = final_deadline
                reason = "final-linger-complete"
            elif session_deadline is not None:
                deadline = session_deadline
                reason = "session-timeout"
            else:
                deadline = ready_deadline
                reason = "ready-timeout"
            remaining = deadline - now
            if remaining <= 0:
                termination_reason = reason
                if reason == "final-linger-complete" and matrix_ack_cache is not None:
                    success = True
                else:
                    errors.append(reason)
                break
            sock.settimeout(min(1.0, remaining))
            try:
                payload, address = sock.recvfrom(16384)
            except socket.timeout:
                continue
            try:
                message = json.loads(payload.decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                invalid_messages += 1
                errors.append("invalid-json")
                add_event("SERVER_INVALID_JSON", payload=payload, peer=address,
                          reason=str(exc))
                continue
            if not isinstance(message, dict):
                invalid_messages += 1
                errors.append("json-not-object")
                add_event("SERVER_JSON_NOT_OBJECT", payload=payload, peer=address)
                continue
            add_event("SERVER_RECEIVE", payload=payload, peer=address,
                      messageType=message.get("type"),
                      studyRunId=message.get("studyRunId"),
                      trialId=message.get("trialId"), probeId=message.get("probeId"),
                      sequence=message.get("sequence"), attempt=message.get("attempt"),
                      controlAttempt=message.get("controlAttempt"))
            if not common_valid(message):
                invalid_messages += 1
                errors.append("foreign-protocol")
                continue
            message_type = message.get("type")

            if message_type == "QUAL_TRIAL_START":
                trial_id = message.get("trialId")
                probe_id = message.get("probeId")
                incoming_run = message.get("studyRunId")
                control_attempt = message.get("controlAttempt")
                if study_run_id is None:
                    study_run_id = incoming_run
                    session_deadline = time.monotonic() + args.session_timeout_ms / 1000.0
                accepted = bool(
                    incoming_run == study_run_id and expected_index < len(trials) and
                    trial_id == trials[expected_index]["trialId"] and
                    message.get("planSha256") == plan["planSha256"] and
                    message.get("scenario") == trials[expected_index]["scenario"] and
                    message.get("repetition") == trials[expected_index]["repetition"] and
                    probe_id == "%s:%s" % (study_run_id, trial_id))
                if active is not None:
                    accepted = accepted and active["trialId"] == trial_id
                if accepted and active is None:
                    active = {"trialId": trial_id, "probeId": probe_id,
                              "plan": trials[expected_index], "requestKeys": set(),
                              "responseKeys": set(), "uniqueSequences": set()}
                    add_event("SERVER_TRIAL_STARTED", studyRunId=study_run_id,
                              trialId=trial_id, probeId=probe_id)
                ack = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_TRIAL_START_ACK", "studyRunId": incoming_run,
                       "trialId": trial_id, "probeId": probe_id,
                       "controlAttempt": control_attempt, "accepted": accepted,
                       "planSha256": plan["planSha256"]}
                send(ack, address, "SERVER_START_ACK")
                if not accepted:
                    invalid_messages += 1
                    errors.append("trial-start-rejected:" + str(trial_id))
                continue

            if message_type == "CLOCK_PROBE_REQUEST":
                if active is None:
                    invalid_messages += 1
                    errors.append("probe-without-active-trial")
                    continue
                trial_id = message.get("trialId")
                probe_id = message.get("probeId")
                sequence = message.get("sequence")
                attempt = message.get("attempt")
                client_send = message.get("clientSendMonotonicNs")
                valid = bool(
                    message.get("studyRunId") == study_run_id and
                    trial_id == active["trialId"] and probe_id == active["probeId"] and
                    isinstance(sequence, int) and 1 <= sequence <= 25 and
                    isinstance(attempt, int) and 1 <= attempt <= 9 and
                    isinstance(client_send, str) and client_send.isdigit())
                if not valid:
                    invalid_messages += 1
                    errors.append("invalid-probe:" + str(trial_id))
                    continue
                key = (trial_id, probe_id, sequence, attempt)
                cached = response_cache.get(key)
                if cached is not None:
                    if cached[0] != client_send:
                        invalid_messages += 1
                        errors.append("attempt-identity-collision:" + trial_id)
                        continue
                    sock.sendto(cached[1], address)
                    add_event("SERVER_DUPLICATE_REPLAY", payload=cached[1], peer=address,
                              studyRunId=study_run_id, trialId=trial_id,
                              probeId=probe_id, sequence=sequence, attempt=attempt)
                    continue
                server_receive_unix = unix_ns()
                server_receive_mono = monotonic_ns()
                server_send_unix = unix_ns()
                server_send_mono = monotonic_ns()
                response = {"protocol": PROTOCOL, "version": VERSION,
                            "type": "CLOCK_PROBE_RESPONSE", "studyRunId": study_run_id,
                            "trialId": trial_id, "probeId": probe_id,
                            "sequence": sequence, "attempt": attempt,
                            "clientSendMonotonicNs": client_send,
                            "serverReceiveUnixNs": str(server_receive_unix),
                            "serverReceiveMonotonicNs": str(server_receive_mono),
                            "serverSendUnixNs": str(server_send_unix),
                            "serverSendMonotonicNs": str(server_send_mono)}
                response_payload = wire(response)
                response_cache[key] = (client_send, response_payload)
                active["requestKeys"].add(key)
                active["responseKeys"].add(key)
                active["uniqueSequences"].add(sequence)
                sock.sendto(response_payload, address)
                add_event("SERVER_RESPONSE", payload=response_payload, peer=address,
                          studyRunId=study_run_id, trialId=trial_id, probeId=probe_id,
                          sequence=sequence, attempt=attempt,
                          requestPayloadSha256=sha256_bytes(payload))
                continue

            if message_type == "QUAL_TRIAL_FINISH":
                trial_id = message.get("trialId")
                control_attempt = message.get("controlAttempt")
                cache_key = (message.get("studyRunId"), trial_id)
                if cache_key in finish_cache:
                    cached = dict(finish_cache[cache_key])
                    cached["controlAttempt"] = control_attempt
                    send(cached, address, "SERVER_FINISH_ACK_REPLAY")
                    continue
                accepted = False
                server_record = None
                if active is not None and trial_id == active["trialId"]:
                    trial_plan = active["plan"]
                    client_completed_sequences = message.get("completedSequences")
                    terminal = message.get("terminal")
                    successful_attempt = message.get("successfulTargetAttempt")
                    request_count = len(active["requestKeys"])
                    expected_keys = expected_probe_key_sets(
                        trial_plan, study_run_id, active["probeId"])
                    expected_server_keys = set(
                        (key[1], key[2], key[3], key[4])
                        for key in expected_keys["serverReceive"])
                    expected_request_sequences = sorted(
                        set(key[2] for key in expected_server_keys))
                    accepted = bool(
                        message.get("studyRunId") == study_run_id and
                        message.get("probeId") == active["probeId"] and
                        terminal == trial_plan["expectedTerminal"] and
                        successful_attempt == trial_plan["expectedSuccessfulAttempt"] and
                        client_completed_sequences ==
                        list(range(1, trial_plan["expectedCompletedSequences"] + 1)) and
                        active["requestKeys"] == expected_server_keys and
                        active["responseKeys"] == expected_server_keys and
                        sorted(active["uniqueSequences"]) == expected_request_sequences)
                    server_record = {
                        "studyRunId": study_run_id, "trialId": trial_id,
                        "probeId": active["probeId"], "scenario": trial_plan["scenario"],
                        "terminal": terminal, "successfulTargetAttempt": successful_attempt,
                        "clientReportedCompletedSequences": client_completed_sequences,
                        "observedRequestSequences": sorted(active["uniqueSequences"]),
                        "uniqueForwardedRequests": request_count,
                        "serverResponses": len(active["responseKeys"]),
                        "accepted": accepted,
                    }
                ack = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_TRIAL_FINISH_ACK",
                       "studyRunId": message.get("studyRunId"), "trialId": trial_id,
                       "probeId": message.get("probeId"),
                       "controlAttempt": control_attempt, "accepted": accepted,
                       "serverUniqueForwardedRequests": (server_record or {}).get("uniqueForwardedRequests"),
                       "serverResponses": (server_record or {}).get("serverResponses")}
                send(ack, address, "SERVER_FINISH_ACK")
                if accepted:
                    trial_ledger.append(server_record)
                    completed.append(trial_id)
                    finish_cache[cache_key] = dict(ack)
                    expected_index += 1
                    active = None
                else:
                    invalid_messages += 1
                    errors.append("trial-finish-rejected:" + str(trial_id))
                continue

            if message_type == "QUAL_MATRIX_FINISH":
                control_attempt = message.get("controlAttempt")
                if matrix_ack_cache is not None:
                    cached = dict(matrix_ack_cache)
                    cached["controlAttempt"] = control_attempt
                    send(cached, address, "SERVER_MATRIX_ACK_REPLAY")
                    continue
                accepted = bool(
                    message.get("studyRunId") == study_run_id and
                    message.get("planSha256") == plan["planSha256"] and
                    message.get("clientStatus") == "SUCCESS" and
                    message.get("completedTrialIds") == [item["trialId"] for item in trials] and
                    completed == [item["trialId"] for item in trials] and
                    expected_index == len(trials))
                ack = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_MATRIX_FINISH_ACK", "studyRunId": study_run_id,
                       "controlAttempt": control_attempt, "accepted": accepted,
                       "completedTrials": len(completed),
                       "planSha256": plan["planSha256"]}
                send(ack, address, "SERVER_MATRIX_ACK")
                if accepted:
                    matrix_ack_cache = dict(ack)
                    final_deadline = time.monotonic() + args.final_linger_ms / 1000.0
                else:
                    invalid_messages += 1
                    errors.append("matrix-finish-rejected")
                continue

            invalid_messages += 1
            errors.append("unknown-message-type:" + str(message_type))
    except Exception as exc:
        errors.append("server-exception:" + str(exc))
        add_event("SERVER_EXCEPTION", reason=str(exc))
    finally:
        sock.close()
        if args.ready_file.exists():
            args.ready_file.unlink()
        events.close()
        trial_ledger.close()

    deduplicated = []
    for item in errors:
        if item not in deduplicated:
            deduplicated.append(item)
    valid = bool(success and not deduplicated and len(completed) == len(trials))
    summary = {
        "protocol": PROTOCOL, "version": VERSION,
        "study": plan["study"], "studyRunId": study_run_id,
        "planSha256": plan["planSha256"], "expectedTrials": len(trials),
        "completedTrials": len(completed), "completedTrialIds": completed,
        "invalidMessageCount": invalid_messages, "terminationReason": termination_reason,
        "runtimeParameters": {
            "host": args.host, "port": args.port,
            "readyTimeoutMs": args.ready_timeout_ms,
            "sessionTimeoutMs": args.session_timeout_ms,
            "finalLingerMs": args.final_linger_ms,
        },
        "eventChainHead": events.chain_head, "trialChainHead": trial_ledger.chain_head,
        "errors": deduplicated, "valid": valid,
    }
    write_json(args.output_dir / "server-summary.json", summary)
    print(json.dumps({"event": "V3A_SERVER_COMPLETE", "summary": summary}, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
