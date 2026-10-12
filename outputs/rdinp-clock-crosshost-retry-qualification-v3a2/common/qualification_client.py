#!/usr/bin/env python3
from __future__ import print_function

import argparse
import hashlib
import json
import pathlib
import re
import socket
import sys
import time
import uuid

from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, load_plan


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def unix_ns():
    return int(time.time() * 1000000000)


def wire(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def remaining_seconds(deadline):
    return max(0.0, deadline - time.monotonic())


HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def validate_finish_ack(response):
    """Validate the semantic part of a trial-finish acknowledgement.

    A rejected finish is an eligibility/instrument-fidelity result, not a
    protocol-conformance result.  The diagnostic fields are deliberately
    closed enough to prevent truthy strings, partial diagnostics, duplicate
    reason codes, or non-canonical digests from being accepted as evidence.
    """
    errors = []
    if type(response.get("accepted")) is not bool:
        return ["accepted-not-boolean"]
    if response["accepted"]:
        return []
    if response.get("failureClass") != "INSTRUMENT_FIDELITY_INVALID":
        errors.append("failure-class")
    reason_codes = response.get("reasonCodes")
    if (not isinstance(reason_codes, list) or not reason_codes or
            any(not isinstance(item, str) or not item for item in reason_codes)):
        errors.append("reason-codes")
    elif len(reason_codes) != len(set(reason_codes)):
        errors.append("duplicate-reason-codes")
    counts = response.get("counts")
    if not isinstance(counts, dict) or not counts:
        errors.append("counts")
    else:
        for key, value in counts.items():
            if (not isinstance(key, str) or not key or type(value) is not int or
                    value < 0):
                errors.append("counts")
                break
    digest = response.get("diffDigest")
    if not isinstance(digest, str) or HEX_SHA256.match(digest) is None:
        errors.append("diff-digest")
    return errors


def rejection_run_classification(reason_codes):
    """Classify only explicitly localized infrastructure evidence as such."""
    infrastructure_codes = {
        "CLIENT_TO_RELAY_INGRESS_GAP",
        "RELAY_TO_SERVER_FORWARDING_GAP",
        "SERVER_TO_RELAY_RESPONSE_GAP",
        "RELAY_TO_CLIENT_EGRESS_GAP",
    }
    if any(code in infrastructure_codes for code in reason_codes):
        return "INFRASTRUCTURE_INVALID_CONFIRMATORY_RUN"
    return "INSTRUMENT_FIDELITY_INVALID_CONFIRMATORY_RUN"


def abort_diff_digest(reason_codes, counts):
    material = wire({"reasonCodes": reason_codes, "counts": counts})
    return hashlib.sha256(material).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--plan", type=pathlib.Path, required=True)
    parser.add_argument("--attempt-timeout-ms", type=int, required=True)
    parser.add_argument("--trial-deadline-ms", type=int, required=True)
    parser.add_argument("--matrix-deadline-ms", type=int, required=True)
    parser.add_argument("--spacing-ms", type=int, required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit("refusing to overwrite client output directory")
    args.output_dir.mkdir(parents=True)
    plan = load_plan(args.plan)
    events = HashLedger(args.output_dir / "client-events.jsonl")
    trial_ledger = HashLedger(args.output_dir / "client-trials.jsonl")
    study_run_id = "v3a2-" + uuid.uuid4().hex
    matrix_started_ns = monotonic_ns()
    matrix_deadline = time.monotonic() + args.matrix_deadline_ms / 1000.0
    errors = []
    trial_records = []
    completed_trial_ids = []
    run_classification = "PENDING"
    matrix_aborted = False
    abort_acknowledged = False
    abort_attempts = 0
    abort_details = None

    def add_event(name, payload=None, peer=None, **fields):
        record = {"event": name, "unixNs": str(unix_ns()),
                  "monotonicNs": str(monotonic_ns())}
        if payload is not None:
            record["payloadSha256"] = sha256_bytes(payload)
            record["payloadBytes"] = len(payload)
        if peer is not None:
            record["peer"] = "%s:%d" % peer
        record.update(fields)
        events.append(record)

    def receive_matching(sock, deadline, predicate, trial_id, phase):
        while remaining_seconds(deadline) > 0:
            sock.settimeout(remaining_seconds(deadline))
            try:
                payload, peer = sock.recvfrom(16384)
            except socket.timeout:
                return None, None, None
            try:
                message = json.loads(payload.decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                add_event("CLIENT_INVALID_RESPONSE", payload=payload, peer=peer,
                          trialId=trial_id, phase=phase, reason=str(exc))
                errors.append("unexpected-invalid-datagram:%s:%s" % (phase, trial_id))
                continue
            if not isinstance(message, dict):
                add_event("CLIENT_INVALID_RESPONSE", payload=payload, peer=peer,
                          trialId=trial_id, phase=phase, reason="json-not-object")
                errors.append("unexpected-nonobject-datagram:%s:%s" % (phase, trial_id))
                continue
            if predicate(message):
                return message, peer, payload
            add_event("CLIENT_STALE_OR_FOREIGN_RESPONSE", payload=payload, peer=peer,
                      trialId=trial_id, phase=phase, messageType=message.get("type"),
                       responseTrialId=message.get("trialId"),
                       sequence=message.get("sequence"), attempt=message.get("attempt"),
                       controlAttempt=message.get("controlAttempt"))
            errors.append("unexpected-stale-or-foreign-datagram:%s:%s" %
                          (phase, trial_id))
        return None, None, None

    def control_exchange(sock, base, expected_type, absolute_deadline, trial_id, phase,
                         attempt_limit=None, timeout_ms=None):
        if attempt_limit is None:
            attempt_limit = plan["controlAttempts"]
        if timeout_ms is None:
            timeout_ms = args.attempt_timeout_ms
        for control_attempt in range(1, attempt_limit + 1):
            if remaining_seconds(absolute_deadline) <= 0:
                break
            message = dict(base)
            message["controlAttempt"] = control_attempt
            payload = wire(message)
            sock.sendto(payload, (args.host, args.port))
            add_event("CLIENT_CONTROL_SEND", payload=payload, trialId=trial_id,
                      phase=phase, messageType=message["type"],
                      controlAttempt=control_attempt, studyRunId=study_run_id,
                      probeId=message.get("probeId"))
            attempt_deadline = min(
                absolute_deadline,
                time.monotonic() + timeout_ms / 1000.0)

            def predicate(response):
                return bool(
                    response.get("protocol") == PROTOCOL and
                    response.get("version") == VERSION and
                    response.get("type") == expected_type and
                    response.get("studyRunId") == study_run_id and
                    response.get("trialId") == base.get("trialId") and
                    response.get("probeId") == base.get("probeId") and
                    response.get("controlAttempt") == control_attempt)

            response, peer, response_payload = receive_matching(
                sock, attempt_deadline, predicate, trial_id, phase)
            if response is not None:
                add_event("CLIENT_CONTROL_RESPONSE", payload=response_payload, peer=peer,
                          trialId=trial_id, phase=phase, messageType=expected_type,
                          controlAttempt=control_attempt, accepted=response.get("accepted"),
                          studyRunId=study_run_id, probeId=base.get("probeId"))
                return response, control_attempt
            add_event("CLIENT_CONTROL_TIMEOUT", trialId=trial_id, phase=phase,
                      controlAttempt=control_attempt, studyRunId=study_run_id,
                      probeId=base.get("probeId"))
        return None, attempt_limit

    add_event("CLIENT_MATRIX_STARTED", studyRunId=study_run_id,
              planSha256=plan["planSha256"], expectedTrials=len(plan["trials"]))
    for trial_plan in plan["trials"]:
        trial_id = trial_plan["trialId"]
        probe_id = "%s:%s" % (study_run_id, trial_id)
        if remaining_seconds(matrix_deadline) <= 0:
            errors.append("matrix-deadline-before-trial:" + trial_id)
            break
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        start_base = {"protocol": PROTOCOL, "version": VERSION,
                      "type": "QUAL_TRIAL_START", "studyRunId": study_run_id,
                      "trialId": trial_id, "probeId": probe_id,
                      "planSha256": plan["planSha256"],
                      "scenario": trial_plan["scenario"],
                      "repetition": trial_plan["repetition"]}
        start_response, start_attempts = control_exchange(
            sock, start_base, "QUAL_TRIAL_START_ACK", matrix_deadline,
            trial_id, "TRIAL_START")
        if start_response is None or not start_response.get("accepted"):
            errors.append("trial-start-not-accepted:" + trial_id)
            sock.close()
            break

        trial_started_ns = monotonic_ns()
        trial_deadline = min(matrix_deadline,
                             time.monotonic() + args.trial_deadline_ms / 1000.0)
        completed_sequences = []
        successful_target_attempt = None
        terminal = None
        total_probe_sends = 0
        total_timeouts = 0
        response_records = []
        for sequence in range(1, trial_plan["sampleTarget"] + 1):
            successful_attempt = None
            for attempt in range(1, trial_plan["maxAttempts"] + 1):
                if remaining_seconds(trial_deadline) <= 0:
                    break
                total_probe_sends += 1
                client_send_mono = monotonic_ns()
                request = {"protocol": PROTOCOL, "version": VERSION,
                           "type": "CLOCK_PROBE_REQUEST", "studyRunId": study_run_id,
                           "trialId": trial_id, "probeId": probe_id,
                           "sequence": sequence, "attempt": attempt,
                           "clientSendMonotonicNs": str(client_send_mono)}
                request_payload = wire(request)
                sock.sendto(request_payload, (args.host, args.port))
                add_event("CLIENT_PROBE_SEND", payload=request_payload,
                          studyRunId=study_run_id, trialId=trial_id,
                          probeId=probe_id, sequence=sequence, attempt=attempt,
                          clientSendMonotonicNs=str(client_send_mono))
                attempt_deadline = min(
                    trial_deadline,
                    time.monotonic() + args.attempt_timeout_ms / 1000.0)

                def probe_predicate(response):
                    return bool(
                        response.get("protocol") == PROTOCOL and
                        response.get("version") == VERSION and
                        response.get("type") == "CLOCK_PROBE_RESPONSE" and
                        response.get("studyRunId") == study_run_id and
                        response.get("trialId") == trial_id and
                        response.get("probeId") == probe_id and
                        response.get("sequence") == sequence and
                        response.get("attempt") == attempt and
                        response.get("clientSendMonotonicNs") == str(client_send_mono))

                response, peer, response_payload = receive_matching(
                    sock, attempt_deadline, probe_predicate, trial_id, "PROBE")
                if response is None:
                    total_timeouts += 1
                    add_event("CLIENT_PROBE_TIMEOUT", studyRunId=study_run_id,
                              trialId=trial_id, probeId=probe_id,
                              sequence=sequence, attempt=attempt)
                    continue
                client_receive_mono = monotonic_ns()
                successful_attempt = attempt
                if sequence == trial_plan["targetSequence"]:
                    successful_target_attempt = attempt
                response_record = {
                    "sequence": sequence, "attempt": attempt,
                    "requestPayloadSha256": sha256_bytes(request_payload),
                    "responsePayloadSha256": sha256_bytes(response_payload),
                    "clientSendMonotonicNs": str(client_send_mono),
                    "clientReceiveMonotonicNs": str(client_receive_mono),
                    "serverReceiveMonotonicNs": response.get("serverReceiveMonotonicNs"),
                    "serverSendMonotonicNs": response.get("serverSendMonotonicNs"),
                }
                response_records.append(response_record)
                add_event("CLIENT_PROBE_RESPONSE", payload=response_payload, peer=peer,
                          studyRunId=study_run_id, trialId=trial_id,
                          probeId=probe_id, sequence=sequence, attempt=attempt,
                          requestPayloadSha256=sha256_bytes(request_payload),
                          clientReceiveMonotonicNs=str(client_receive_mono))
                break
            if successful_attempt is None:
                terminal = "ASSUMPTION_BOUND_EXCEEDED"
                break
            completed_sequences.append(sequence)
            if sequence < trial_plan["sampleTarget"] and args.spacing_ms > 0:
                sleep_seconds = min(args.spacing_ms / 1000.0,
                                    remaining_seconds(trial_deadline))
                if sleep_seconds > 0:
                    time.sleep(sleep_seconds)
        if terminal is None:
            terminal = "ROUND_TRIP_BOUND_SATISFIED"
        terminal_declared_ns = monotonic_ns()
        terminal_before_deadline = remaining_seconds(trial_deadline) > 0
        finish_base = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_TRIAL_FINISH", "studyRunId": study_run_id,
                       "trialId": trial_id, "probeId": probe_id,
                       "terminal": terminal,
                       "successfulTargetAttempt": successful_target_attempt,
                       "completedSequences": completed_sequences,
                       "clientProbeSends": total_probe_sends,
                       "clientTimeouts": total_timeouts,
                       "terminalDeclaredMonotonicNs": str(terminal_declared_ns)}
        finish_response, finish_attempts = control_exchange(
            sock, finish_base, "QUAL_TRIAL_FINISH_ACK", trial_deadline,
            trial_id, "TRIAL_FINISH")
        finish_ack_errors = (["missing-finish-ack"] if finish_response is None
                             else validate_finish_ack(finish_response))
        finish_accepted = bool(
            finish_response is not None and not finish_ack_errors and
            finish_response.get("accepted") is True)
        finish_reason_codes = ([] if finish_response is None else
                               finish_response.get("reasonCodes", []))
        finish_counts = ({} if finish_response is None else
                         finish_response.get("counts", {}))
        finish_diff_digest = (None if finish_response is None else
                              finish_response.get("diffDigest"))
        finish_failure_class = (None if finish_response is None else
                                finish_response.get("failureClass"))
        if finish_ack_errors:
            finish_reason_codes = ["MALFORMED_OR_MISSING_FINISH_ACK"] + finish_ack_errors
            finish_counts = {}
            finish_diff_digest = abort_diff_digest(finish_reason_codes, finish_counts)
            finish_failure_class = "INSTRUMENT_FIDELITY_INVALID"
        add_event("CLIENT_TRIAL_FINISH_EVALUATION", studyRunId=study_run_id,
                  trialId=trial_id, probeId=probe_id,
                  accepted=finish_accepted, failureClass=finish_failure_class,
                  reasonCodes=finish_reason_codes, counts=finish_counts,
                  diffDigest=finish_diff_digest, validationErrors=finish_ack_errors)
        finish_before_deadline = bool(finish_accepted and remaining_seconds(trial_deadline) > 0)
        trial_elapsed_ns = monotonic_ns() - trial_started_ns
        elapsed_within_deadline = 0 <= trial_elapsed_ns <= args.trial_deadline_ms * 1000000
        protocol_behavior_conformance = bool(
            terminal == trial_plan["expectedTerminal"] and
            successful_target_attempt == trial_plan["expectedSuccessfulAttempt"] and
            completed_sequences == list(range(1, trial_plan["expectedCompletedSequences"] + 1)) and
            total_probe_sends == trial_plan["expectedClientProbeSends"] and
            terminal_before_deadline and elapsed_within_deadline)
        instrument_fidelity_valid = bool(finish_accepted and not finish_ack_errors)
        conformance = bool(protocol_behavior_conformance and
                           instrument_fidelity_valid and finish_before_deadline)
        trial_record = {
            "studyRunId": study_run_id, "trialId": trial_id, "probeId": probe_id,
            "order": trial_plan["order"], "scenario": trial_plan["scenario"],
            "repetition": trial_plan["repetition"], "terminal": terminal,
            "successfulTargetAttempt": successful_target_attempt,
            "completedSequences": completed_sequences,
            "clientProbeSends": total_probe_sends, "clientTimeouts": total_timeouts,
            "startControlAttempts": start_attempts, "finishControlAttempts": finish_attempts,
            "finishAccepted": finish_accepted,
            "finishFailureClass": finish_failure_class,
            "finishReasonCodes": finish_reason_codes,
            "finishCounts": finish_counts,
            "finishDiffDigest": finish_diff_digest,
            "finishAckValidationErrors": finish_ack_errors,
            "protocolBehaviorConformance": protocol_behavior_conformance,
            "instrumentFidelityValid": instrument_fidelity_valid,
            "terminalBeforeDeadline": terminal_before_deadline,
            "finishBeforeDeadline": finish_before_deadline,
            "elapsedWithinDeadline": elapsed_within_deadline,
            "trialElapsedNs": trial_elapsed_ns,
            "responses": response_records,
            "conformanceValid": conformance,
        }
        trial_ledger.append(trial_record)
        trial_records.append(trial_record)
        if conformance:
            completed_trial_ids.append(trial_id)
        else:
            if not instrument_fidelity_valid:
                run_classification = rejection_run_classification(finish_reason_codes)
                errors.append("instrument-fidelity-invalid:" + trial_id)
                abort_base = {
                    "protocol": PROTOCOL, "version": VERSION,
                    "type": "QUAL_MATRIX_ABORT", "studyRunId": study_run_id,
                    "planSha256": plan["planSha256"], "trialId": trial_id,
                    "probeId": probe_id, "failureClass": run_classification,
                    "reasonCodes": finish_reason_codes, "counts": finish_counts,
                    "diffDigest": finish_diff_digest,
                }
                abort_deadline = min(
                    matrix_deadline,
                    time.monotonic() +
                    (plan["abortAttempts"] * plan["abortTimeoutMs"] / 1000.0))
                abort_response, abort_attempts = control_exchange(
                    sock, abort_base, "QUAL_MATRIX_ABORT_ACK", abort_deadline,
                    trial_id, "MATRIX_ABORT",
                    attempt_limit=plan["abortAttempts"],
                    timeout_ms=plan["abortTimeoutMs"])
                abort_acknowledged = bool(
                    abort_response is not None and
                    abort_response.get("accepted") is True and
                    abort_response.get("aborted") is True and
                    abort_response.get("planSha256") == plan["planSha256"] and
                    abort_response.get("failureClass") == run_classification and
                    abort_response.get("diffDigest") == finish_diff_digest)
                matrix_aborted = abort_acknowledged
                abort_details = {
                    "trialId": trial_id, "probeId": probe_id,
                    "failureClass": run_classification,
                    "reasonCodes": finish_reason_codes,
                    "counts": finish_counts, "diffDigest": finish_diff_digest,
                    "attempts": abort_attempts,
                    "acknowledged": abort_acknowledged,
                }
                add_event("CLIENT_MATRIX_ABORTED" if abort_acknowledged
                          else "CLIENT_MATRIX_ABORT_FAILED",
                          studyRunId=study_run_id, trialId=trial_id,
                          probeId=probe_id, failureClass=run_classification,
                          reasonCodes=finish_reason_codes,
                          diffDigest=finish_diff_digest,
                          attempts=abort_attempts,
                          acknowledged=abort_acknowledged)
                if not abort_acknowledged:
                    errors.append("matrix-abort-not-acknowledged")
            else:
                run_classification = "PROTOCOL_BEHAVIOR_NONCONFORMANT"
                errors.append("trial-conformance:" + trial_id)
        sock.close()
        if not conformance:
            break

    matrix_status = ("SUCCESS" if len(completed_trial_ids) == len(plan["trials"]) and not errors
                     else "FAILED")
    matrix_acknowledged = False
    matrix_finish_attempts = 0
    if matrix_status == "SUCCESS" and remaining_seconds(matrix_deadline) > 0:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        matrix_base = {"protocol": PROTOCOL, "version": VERSION,
                       "type": "QUAL_MATRIX_FINISH", "studyRunId": study_run_id,
                       "planSha256": plan["planSha256"], "clientStatus": matrix_status,
                       "completedTrialIds": completed_trial_ids}
        matrix_response, matrix_finish_attempts = control_exchange(
            sock, matrix_base, "QUAL_MATRIX_FINISH_ACK", matrix_deadline,
            None, "MATRIX_FINISH")
        matrix_acknowledged = bool(
            matrix_response is not None and matrix_response.get("accepted") and
            matrix_response.get("completedTrials") == len(plan["trials"]))
        if not matrix_acknowledged:
            errors.append("matrix-finish-not-accepted")
        sock.close()
    else:
        errors.append("matrix-incomplete")

    deduplicated = []
    for item in errors:
        if item not in deduplicated:
            deduplicated.append(item)
    valid = bool(not deduplicated and matrix_acknowledged and
                 len(completed_trial_ids) == len(plan["trials"]) and
                 all(item["conformanceValid"] for item in trial_records))
    if valid:
        run_classification = "ELIGIBLE_CONFIRMATORY_RUN"
    elif run_classification == "PENDING":
        run_classification = "INVALID_CONFIRMATORY_RUN"
    add_event("CLIENT_MATRIX_COMPLETE" if valid else "CLIENT_MATRIX_FAILED",
              studyRunId=study_run_id, valid=valid,
              completedTrials=len(completed_trial_ids), errors=deduplicated)
    events.close()
    trial_ledger.close()
    summary = {
        "protocol": PROTOCOL, "version": VERSION, "study": plan["study"],
        "studyRunId": study_run_id, "planSha256": plan["planSha256"],
        "expectedTrials": len(plan["trials"]),
        "observedTrials": len(trial_records),
        "conformingTrials": len([item for item in trial_records if item["conformanceValid"]]),
        "completedTrialIds": completed_trial_ids,
        "matrixFinishAttempts": matrix_finish_attempts,
        "matrixAcknowledged": matrix_acknowledged,
        "runClassification": run_classification,
        "matrixAborted": matrix_aborted,
        "abortAcknowledged": abort_acknowledged,
        "abortAttempts": abort_attempts,
        "abortDetails": abort_details,
        "matrixElapsedNs": monotonic_ns() - matrix_started_ns,
        "runtimeParameters": {
            "host": args.host, "port": args.port,
            "attemptTimeoutMs": args.attempt_timeout_ms,
            "trialDeadlineMs": args.trial_deadline_ms,
            "matrixDeadlineMs": args.matrix_deadline_ms,
            "spacingMs": args.spacing_ms,
        },
        "eventChainHead": events.chain_head, "trialChainHead": trial_ledger.chain_head,
        "errors": deduplicated, "valid": valid,
    }
    write_json(args.output_dir / "client-summary.json", summary)
    print(json.dumps(summary, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
