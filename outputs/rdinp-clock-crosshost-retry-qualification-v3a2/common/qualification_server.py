#!/usr/bin/env python3
from __future__ import print_function

import argparse
from collections import Counter
import json
import pathlib
import socket
import sys
import time

from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, expected_probe_key_multisets, load_plan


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


def _counter(value):
    """Return an independent Counter for a possibly absent counter-like value."""
    if isinstance(value, Counter):
        return Counter(value)
    if isinstance(value, dict):
        return Counter(value)
    return Counter()


def _identity_text(identity):
    return "%s|%s|%s|%s|%s" % identity


def _expanded_counter(counter):
    """Canonical, JSON-safe representation used to bind the full diff digest."""
    return [
        {"identity": _identity_text(identity), "count": counter[identity]}
        for identity in sorted(counter)
        if counter[identity] > 0
    ]


def _counter_summary(counter, sample_limit=8):
    rows = _expanded_counter(counter)
    return {
        "total": sum(item["count"] for item in rows),
        "distinct": len(rows),
        "sample": rows[:sample_limit],
        "sampleOmitted": max(0, len(rows) - sample_limit),
    }


def _payload_hash_counter(mapping, identity):
    value = mapping.get(identity, Counter()) if isinstance(mapping, dict) else Counter()
    return _counter(value)


def _payload_diagnostics(active, common_identities):
    request_hashes = active.get("requestPayloadHashes", {})
    response_request_hashes = active.get("responseRequestPayloadHashes", {})
    response_hashes = active.get("responsePayloadHashes", {})
    request_conflicts = []
    response_conflicts = []
    discontinuities = []
    request_evidence_mismatches = []
    response_evidence_mismatches = []
    request_counts = _counter(active.get("requestKeyCounts"))
    response_counts = _counter(active.get("responseKeyCounts"))
    for identity in sorted(set(request_counts)):
        hashes = _payload_hash_counter(request_hashes, identity)
        if sum(hashes.values()) != request_counts[identity]:
            request_evidence_mismatches.append(_identity_text(identity))
        if len([item for item in hashes if hashes[item] > 0]) > 1:
            request_conflicts.append(_identity_text(identity))
    for identity in sorted(set(response_counts)):
        hashes = _payload_hash_counter(response_hashes, identity)
        linked = _payload_hash_counter(response_request_hashes, identity)
        if (sum(hashes.values()) != response_counts[identity] or
                sum(linked.values()) != response_counts[identity]):
            response_evidence_mismatches.append(_identity_text(identity))
        if len([item for item in hashes if hashes[item] > 0]) > 1:
            response_conflicts.append(_identity_text(identity))
    for identity in sorted(common_identities):
        incoming = _payload_hash_counter(request_hashes, identity)
        linked = _payload_hash_counter(response_request_hashes, identity)
        if incoming != linked:
            discontinuities.append({
                "identity": _identity_text(identity),
                "requestPayloadSha256": sorted(incoming.items()),
                "responseLinkedRequestPayloadSha256": sorted(linked.items()),
            })
    return {
        "requestPayloadShaConflicts": request_conflicts,
        "responsePayloadShaConflicts": response_conflicts,
        "requestPayloadEvidenceMismatches": request_evidence_mismatches,
        "responsePayloadEvidenceMismatches": response_evidence_mismatches,
        "requestResponsePayloadShaDiscontinuities": discontinuities,
    }


def evaluate_trial_finish(message, active, study_run_id):
    """Pure, deterministic exact-equality evaluation for QUAL_TRIAL_FINISH.

    The result intentionally distinguishes observation from attribution.  A missing
    server identity is reported as a server multiset mismatch; this function does
    not claim which preceding network hop lost it.
    """
    reason_codes = []
    trial_plan = active.get("plan") if isinstance(active, dict) else None
    expected = Counter()
    observed_requests = Counter()
    observed_responses = Counter()
    expected_sequences = []

    if active is None or trial_plan is None:
        reason_codes.append("ACTIVE_TRIAL_MISSING")
    else:
        expected_layers = expected_probe_key_multisets(
            trial_plan, study_run_id, active.get("probeId"))
        expected = Counter(expected_layers["serverReceive"])
        observed_requests = _counter(active.get("requestKeyCounts"))
        observed_responses = _counter(active.get("responseKeyCounts"))
        expected_sequences = sorted(set(key[3] for key in expected))

        if message.get("studyRunId") != study_run_id:
            reason_codes.append("STUDY_RUN_ID_MISMATCH")
        if message.get("trialId") != active.get("trialId"):
            reason_codes.append("TRIAL_ID_MISMATCH")
        if message.get("probeId") != active.get("probeId"):
            reason_codes.append("PROBE_ID_MISMATCH")
        if message.get("terminal") != trial_plan.get("expectedTerminal"):
            reason_codes.append("TERMINAL_MISMATCH")
        if (message.get("successfulTargetAttempt") !=
                trial_plan.get("expectedSuccessfulAttempt")):
            reason_codes.append("SUCCESSFUL_TARGET_ATTEMPT_MISMATCH")
        expected_completed = list(
            range(1, trial_plan.get("expectedCompletedSequences", 0) + 1))
        if message.get("completedSequences") != expected_completed:
            reason_codes.append("COMPLETED_SEQUENCES_MISMATCH")

    missing_requests = expected - observed_requests
    unexpected_requests = observed_requests - expected
    missing_responses = expected - observed_responses
    unexpected_responses = observed_responses - expected
    if observed_requests != expected:
        reason_codes.append("SERVER_REQUEST_MULTISET_MISMATCH")
    if observed_responses != expected:
        reason_codes.append("SERVER_RESPONSE_MULTISET_MISMATCH")
    if any(count > 1 for count in observed_requests.values()):
        reason_codes.append("SERVER_REQUEST_DUPLICATE_IDENTITY")
    if any(count > 1 for count in observed_responses.values()):
        reason_codes.append("SERVER_RESPONSE_DUPLICATE_IDENTITY")

    common_identities = set(observed_requests) & set(observed_responses)
    payload_diagnostics = (_payload_diagnostics(active, common_identities)
                           if isinstance(active, dict) else {
                               "requestPayloadShaConflicts": [],
                               "responsePayloadShaConflicts": [],
                               "requestPayloadEvidenceMismatches": [],
                               "responsePayloadEvidenceMismatches": [],
                               "requestResponsePayloadShaDiscontinuities": [],
                           })
    if payload_diagnostics["requestPayloadShaConflicts"]:
        reason_codes.append("REQUEST_PAYLOAD_SHA_CONFLICT")
    if payload_diagnostics["responsePayloadShaConflicts"]:
        reason_codes.append("RESPONSE_PAYLOAD_SHA_CONFLICT")
    if payload_diagnostics["requestPayloadEvidenceMismatches"]:
        reason_codes.append("REQUEST_PAYLOAD_EVIDENCE_COUNT_MISMATCH")
    if payload_diagnostics["responsePayloadEvidenceMismatches"]:
        reason_codes.append("RESPONSE_PAYLOAD_EVIDENCE_COUNT_MISMATCH")
    if payload_diagnostics["requestResponsePayloadShaDiscontinuities"]:
        reason_codes.append("REQUEST_RESPONSE_PAYLOAD_SHA_DISCONTINUITY")

    full_diff = {
        "serverReceive": {
            "missing": _expanded_counter(missing_requests),
            "unexpected": _expanded_counter(unexpected_requests),
        },
        "serverResponse": {
            "missing": _expanded_counter(missing_responses),
            "unexpected": _expanded_counter(unexpected_responses),
        },
        "payloadSha": payload_diagnostics,
    }
    diff_summary = {
        "serverReceive": {
            "missing": _counter_summary(missing_requests),
            "unexpected": _counter_summary(unexpected_requests),
        },
        "serverResponse": {
            "missing": _counter_summary(missing_responses),
            "unexpected": _counter_summary(unexpected_responses),
        },
        "payloadSha": {
            "requestConflictCount": len(
                payload_diagnostics["requestPayloadShaConflicts"]),
            "responseConflictCount": len(
                payload_diagnostics["responsePayloadShaConflicts"]),
            "requestEvidenceCountMismatchCount": len(
                payload_diagnostics["requestPayloadEvidenceMismatches"]),
            "responseEvidenceCountMismatchCount": len(
                payload_diagnostics["responsePayloadEvidenceMismatches"]),
            "discontinuityCount": len(
                payload_diagnostics["requestResponsePayloadShaDiscontinuities"]),
        },
    }
    unique_request_sequences = sorted(set(key[3] for key in observed_requests))
    counts = {
        "expectedServerReceives": sum(expected.values()),
        "observedServerReceives": sum(observed_requests.values()),
        "uniqueServerReceives": len(observed_requests),
        "duplicateServerReceives": sum(
            max(0, count - 1) for count in observed_requests.values()),
        "expectedServerResponses": sum(expected.values()),
        "observedServerResponses": sum(observed_responses.values()),
        "uniqueServerResponses": len(observed_responses),
        "duplicateServerResponses": sum(
            max(0, count - 1) for count in observed_responses.values()),
        "expectedRequestSequences": len(expected_sequences),
        "observedRequestSequences": len(unique_request_sequences),
    }
    return {
        "accepted": not reason_codes,
        "failureClass": (None if not reason_codes
                         else "INSTRUMENT_FIDELITY_INVALID"),
        "reasonCodes": reason_codes,
        "counts": counts,
        "diffSummary": diff_summary,
        "diffDigest": sha256_bytes(wire(full_diff)),
        "fullDiff": full_diff,
        "observedRequestSequences": unique_request_sequences,
    }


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
    abort_ack_cache = None
    aborted = False
    abort_details = None
    final_deadline = None
    final_reason = None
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
        print(json.dumps({"event": "V3A2_SERVER_READY", "host": args.host,
                          "port": args.port, "trials": len(trials)}, sort_keys=True),
              flush=True)
        add_event("SERVER_READY", host=args.host, port=args.port)
        while True:
            now = time.monotonic()
            if final_deadline is not None:
                deadline = final_deadline
                reason = final_reason or "final-linger-complete"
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
                elif reason == "abort-linger-complete" and abort_ack_cache is not None:
                    errors.append("matrix-aborted:" + str(
                        (abort_details or {}).get("failureClass")))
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
                              "plan": trials[expected_index],
                              "requestKeyCounts": Counter(),
                              "responseKeyCounts": Counter(),
                              "requestPayloadHashes": {},
                              "responseRequestPayloadHashes": {},
                              "responsePayloadHashes": {},
                              "uniqueSequences": set()}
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
                cache_key = (trial_id, probe_id, sequence, attempt)
                evidence_key = (study_run_id, trial_id, probe_id, sequence, attempt)
                cached = response_cache.get(cache_key)
                if cached is not None:
                    if cached[0] != client_send:
                        invalid_messages += 1
                        errors.append("attempt-identity-collision:" + trial_id)
                        continue
                    active["requestKeyCounts"][evidence_key] += 1
                    active["requestPayloadHashes"].setdefault(
                        evidence_key, Counter())[sha256_bytes(payload)] += 1
                    active["responseKeyCounts"][evidence_key] += 1
                    active["responseRequestPayloadHashes"].setdefault(
                        evidence_key, Counter())[sha256_bytes(payload)] += 1
                    active["responsePayloadHashes"].setdefault(
                        evidence_key, Counter())[sha256_bytes(cached[1])] += 1
                    sock.sendto(cached[1], address)
                    add_event("SERVER_RESPONSE", payload=cached[1], peer=address,
                              studyRunId=study_run_id, trialId=trial_id,
                              probeId=probe_id, sequence=sequence, attempt=attempt,
                              requestPayloadSha256=sha256_bytes(payload), replayed=True)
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
                response_cache[cache_key] = (client_send, response_payload)
                active["requestKeyCounts"][evidence_key] += 1
                active["responseKeyCounts"][evidence_key] += 1
                active["requestPayloadHashes"].setdefault(
                    evidence_key, Counter())[sha256_bytes(payload)] += 1
                active["responseRequestPayloadHashes"].setdefault(
                    evidence_key, Counter())[sha256_bytes(payload)] += 1
                active["responsePayloadHashes"].setdefault(
                    evidence_key, Counter())[sha256_bytes(response_payload)] += 1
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
                evaluation = evaluate_trial_finish(message, active, study_run_id)
                accepted = evaluation["accepted"]
                server_record = None
                if active is not None:
                    trial_plan = active["plan"]
                    server_record = {
                        "studyRunId": study_run_id, "trialId": trial_id,
                        "probeId": active["probeId"], "scenario": trial_plan["scenario"],
                        "terminal": message.get("terminal"),
                        "successfulTargetAttempt": message.get("successfulTargetAttempt"),
                        "clientReportedCompletedSequences": message.get("completedSequences"),
                        "observedRequestSequences": evaluation["observedRequestSequences"],
                        "uniqueServerReceives": evaluation["counts"]["uniqueServerReceives"],
                        "serverResponses": evaluation["counts"]["observedServerResponses"],
                        "finishEvaluationDigest": evaluation["diffDigest"],
                        "accepted": accepted,
                    }
                ack = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_TRIAL_FINISH_ACK",
                       "studyRunId": message.get("studyRunId"), "trialId": trial_id,
                       "probeId": message.get("probeId"),
                       "controlAttempt": control_attempt, "accepted": accepted,
                       "failureClass": evaluation["failureClass"],
                       "reasonCodes": evaluation["reasonCodes"],
                       "counts": evaluation["counts"],
                       "diffDigest": evaluation["diffDigest"],
                       "uniqueServerReceives": (server_record or {}).get("uniqueServerReceives"),
                       "serverResponses": (server_record or {}).get("serverResponses")}
                add_event("SERVER_TRIAL_FINISH_EVALUATION",
                          studyRunId=message.get("studyRunId"), trialId=trial_id,
                          probeId=message.get("probeId"), accepted=accepted,
                          failureClass=evaluation["failureClass"],
                          reasonCodes=evaluation["reasonCodes"],
                          counts=evaluation["counts"], diffDigest=evaluation["diffDigest"],
                          fullDiff=evaluation["fullDiff"])
                send(ack, address, "SERVER_FINISH_ACK")
                finish_cache[cache_key] = dict(ack)
                if accepted:
                    trial_ledger.append(server_record)
                    completed.append(trial_id)
                    expected_index += 1
                    active = None
                else:
                    errors.append("trial-finish-rejected:" + str(trial_id))
                continue

            if message_type == "QUAL_MATRIX_ABORT":
                control_attempt = message.get("controlAttempt")
                if abort_ack_cache is not None:
                    cached = dict(abort_ack_cache)
                    cached["controlAttempt"] = control_attempt
                    send(cached, address, "SERVER_ABORT_ACK_REPLAY")
                    continue
                reason_codes = message.get("reasonCodes")
                counts = message.get("counts")
                diff_digest = message.get("diffDigest")
                rejected_finish = finish_cache.get(
                    (message.get("studyRunId"), message.get("trialId")))
                accepted = bool(
                    study_run_id is not None and
                    message.get("studyRunId") == study_run_id and
                    message.get("planSha256") == plan["planSha256"] and
                    rejected_finish is not None and
                    rejected_finish.get("accepted") is False and
                    message.get("probeId") == rejected_finish.get("probeId") and
                    message.get("failureClass") in (
                        "INSTRUMENT_FIDELITY_INVALID_CONFIRMATORY_RUN",
                        "INFRASTRUCTURE_INVALID_CONFIRMATORY_RUN") and
                    isinstance(reason_codes, list) and bool(reason_codes) and
                    len(reason_codes) == len(set(reason_codes)) and
                    isinstance(counts, dict) and
                    isinstance(diff_digest, str) and len(diff_digest) == 64 and
                    reason_codes == rejected_finish.get("reasonCodes") and
                    counts == rejected_finish.get("counts") and
                    diff_digest == rejected_finish.get("diffDigest"))
                ack = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_MATRIX_ABORT_ACK",
                       "studyRunId": message.get("studyRunId"),
                       "trialId": message.get("trialId"),
                       "probeId": message.get("probeId"),
                       "controlAttempt": control_attempt,
                       "accepted": accepted, "aborted": accepted,
                       "planSha256": plan["planSha256"],
                       "failureClass": message.get("failureClass"),
                       "diffDigest": diff_digest}
                add_event("SERVER_MATRIX_ABORT_EVALUATION",
                          studyRunId=message.get("studyRunId"),
                          trialId=message.get("trialId"),
                          probeId=message.get("probeId"), accepted=accepted,
                          failureClass=message.get("failureClass"),
                          reasonCodes=reason_codes, counts=counts,
                          diffDigest=diff_digest)
                send(ack, address, "SERVER_ABORT_ACK")
                if accepted:
                    abort_ack_cache = dict(ack)
                    aborted = True
                    abort_details = {
                        "trialId": message.get("trialId"),
                        "failureClass": message.get("failureClass"),
                        "reasonCodes": reason_codes,
                        "diffDigest": diff_digest,
                    }
                    final_reason = "abort-linger-complete"
                    final_deadline = time.monotonic() + args.final_linger_ms / 1000.0
                else:
                    invalid_messages += 1
                    errors.append("matrix-abort-rejected")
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
                    final_reason = "final-linger-complete"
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
        "aborted": aborted, "abortDetails": abort_details,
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
    print(json.dumps({"event": "V3A2_SERVER_COMPLETE", "summary": summary}, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
