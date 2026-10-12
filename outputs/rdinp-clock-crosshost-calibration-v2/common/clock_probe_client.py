#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import socket
import sys
import time
import uuid

from clock_bound import derive_certificate
from retry_budget import round_trip_attempt_budget


def realtime_ns():
    return int(time.time() * 1000000000)


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def add_event(events, name, **fields):
    item = {"event": name, "atNs": realtime_ns(), "monotonicNs": monotonic_ns()}
    item.update(fields)
    events.append(item)


def remaining_seconds(deadline):
    return max(0.0, deadline - time.monotonic())


def receive_matching(sock, deadline, predicate, events):
    while True:
        remaining = remaining_seconds(deadline)
        if remaining <= 0:
            return None, None
        sock.settimeout(remaining)
        try:
            payload, peer = sock.recvfrom(8192)
        except socket.timeout:
            return None, None
        try:
            message = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            add_event(events, "CLIENT_INVALID_RESPONSE", reason=str(exc))
            continue
        if predicate(message):
            return message, peer
        add_event(events, "CLIENT_STALE_OR_FOREIGN_RESPONSE",
                  messageType=message.get("type"),
                  probeId=message.get("probeId"),
                  sequence=message.get("sequence"),
                  attempt=message.get("attempt"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--burst-bound", type=int, required=True)
    parser.add_argument("--attempt-timeout-ms", type=int, required=True)
    parser.add_argument("--spacing-ms", type=int, required=True)
    parser.add_argument("--overall-deadline-ms", type=int, required=True)
    parser.add_argument("--max-one-way-delay-ms", type=int, required=True)
    parser.add_argument("--timestamp-error-ms", type=int, required=True)
    parser.add_argument("--max-relative-drift-ppm", type=float, required=True)
    parser.add_argument("--valid-for-ms", type=int, required=True)
    parser.add_argument("--profile-max-clock-offset-ms", type=int, required=True)
    parser.add_argument("--initiator-id", required=True)
    parser.add_argument("--responder-id", required=True)
    parser.add_argument("--certificate-output", type=pathlib.Path, required=True)
    parser.add_argument("--events-output", type=pathlib.Path, required=True)
    args = parser.parse_args()

    if args.samples < 1 or args.burst_bound < 0:
        raise SystemExit("invalid samples or burst-bound")
    if min(args.attempt_timeout_ms, args.overall_deadline_ms,
           args.max_one_way_delay_ms, args.valid_for_ms) < 1:
        raise SystemExit("timing parameters must be positive")
    for target in (args.certificate_output, args.events_output):
        if target.exists():
            raise SystemExit("refusing to overwrite " + str(target))
        target.parent.mkdir(parents=True, exist_ok=True)

    probe_id = "clock-v2-" + uuid.uuid4().hex
    max_attempts = round_trip_attempt_budget(args.burst_bound)
    started_monotonic_ns = monotonic_ns()
    overall_deadline = time.monotonic() + args.overall_deadline_ms / 1000.0
    samples = []
    errors = []
    events = []
    sample_attempt_counts = []
    total_attempts = 0
    finish_acknowledged = False
    finish_accepted = False
    finish_attempts = 0
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    add_event(events, "CLIENT_STARTED", probeId=probe_id,
              burstBound=args.burst_bound, maxAttempts=max_attempts)
    try:
        for sequence in range(1, args.samples + 1):
            successful_attempt = None
            attempts_used = 0
            for attempt in range(1, max_attempts + 1):
                if remaining_seconds(overall_deadline) <= 0:
                    errors.append("overall-deadline-exceeded")
                    break
                attempts_used = attempt
                total_attempts += 1
                client_send_ns = realtime_ns()
                request = {
                    "type": "CLOCK_PROBE_REQUEST",
                    "probeId": probe_id,
                    "sequence": sequence,
                    "attempt": attempt,
                    "clientSendNs": client_send_ns,
                }
                sock.sendto(json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8"),
                            (args.host, args.port))
                add_event(events, "CLIENT_SEND", probeId=probe_id,
                          sequence=sequence, attempt=attempt,
                          clientSendNs=client_send_ns)
                attempt_deadline = min(overall_deadline,
                                       time.monotonic() + args.attempt_timeout_ms / 1000.0)

                def matches(message):
                    return (message.get("type") == "CLOCK_PROBE_RESPONSE" and
                            message.get("probeId") == probe_id and
                            message.get("sequence") == sequence and
                            message.get("attempt") == attempt and
                            message.get("clientSendNs") == client_send_ns)

                response, peer = receive_matching(sock, attempt_deadline, matches, events)
                if response is None:
                    add_event(events, "CLIENT_ATTEMPT_TIMEOUT", probeId=probe_id,
                              sequence=sequence, attempt=attempt)
                    continue
                client_receive_ns = realtime_ns()
                sample = {
                    "sequence": sequence,
                    "attempt": attempt,
                    "clientSendNs": client_send_ns,
                    "serverReceiveNs": int(response["serverReceiveNs"]),
                    "serverSendNs": int(response["serverSendNs"]),
                    "clientReceiveNs": client_receive_ns,
                }
                samples.append(sample)
                successful_attempt = attempt
                add_event(events, "CLIENT_RESPONSE", probeId=probe_id,
                          sequence=sequence, attempt=attempt,
                          clientReceiveNs=client_receive_ns,
                          peer="%s:%d" % peer)
                break

            sample_attempt_counts.append({
                "sequence": sequence,
                "attemptsUsed": attempts_used,
                "successfulAttempt": successful_attempt,
            })
            if successful_attempt is None:
                errors.append("sample-%d:attempt-budget-exhausted" % sequence)
            if "overall-deadline-exceeded" in errors:
                break
            if sequence < args.samples and args.spacing_ms:
                sleep_seconds = min(args.spacing_ms / 1000.0,
                                    remaining_seconds(overall_deadline))
                if sleep_seconds > 0:
                    time.sleep(sleep_seconds)

        completed_sequences = sorted(sample["sequence"] for sample in samples)
        preliminary_success = (completed_sequences == list(range(1, args.samples + 1)) and
                               not errors)
        client_status = "SUCCESS" if preliminary_success else "FAILED"
        for attempt in range(1, max_attempts + 1):
            if remaining_seconds(overall_deadline) <= 0:
                if "overall-deadline-exceeded" not in errors:
                    errors.append("overall-deadline-exceeded")
                break
            finish_attempts = attempt
            finish = {
                "type": "CLOCK_PROBE_FINISH",
                "probeId": probe_id,
                "attempt": attempt,
                "clientStatus": client_status,
                "completedSequences": completed_sequences,
            }
            sock.sendto(json.dumps(finish, sort_keys=True, separators=(",", ":")).encode("utf-8"),
                        (args.host, args.port))
            add_event(events, "CLIENT_FINISH_SEND", probeId=probe_id,
                      attempt=attempt, clientStatus=client_status)
            attempt_deadline = min(overall_deadline,
                                   time.monotonic() + args.attempt_timeout_ms / 1000.0)

            def matches_finish(message):
                return (message.get("type") == "CLOCK_PROBE_FINISH_ACK" and
                        message.get("probeId") == probe_id and
                        message.get("attempt") == attempt)

            response, peer = receive_matching(sock, attempt_deadline, matches_finish, events)
            if response is None:
                add_event(events, "CLIENT_FINISH_TIMEOUT", probeId=probe_id,
                          attempt=attempt)
                continue
            finish_acknowledged = True
            finish_accepted = bool(response.get("accepted"))
            add_event(events, "CLIENT_FINISH_ACK", probeId=probe_id,
                      attempt=attempt, accepted=finish_accepted,
                      serverUniqueSequences=response.get("serverUniqueSequences"))
            break
    except Exception as exc:
        errors.append("client-exception:" + str(exc))
        add_event(events, "CLIENT_EXCEPTION", reason=str(exc))
    finally:
        sock.close()

    if not finish_acknowledged:
        errors.append("finish-ack-missing")
    elif not finish_accepted:
        errors.append("finish-not-accepted")
    completed_before_deadline = remaining_seconds(overall_deadline) > 0
    if not completed_before_deadline and "overall-deadline-exceeded" not in errors:
        errors.append("overall-deadline-exceeded")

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
    errors.extend(certificate.get("errors", []))
    deduplicated_errors = []
    for item in errors:
        if item not in deduplicated_errors:
            deduplicated_errors.append(item)
    certificate.update({
        "calibrationVersion": "calibration-v2",
        "burstBound": args.burst_bound,
        "maxAttemptsPerRoundTrip": max_attempts,
        "attemptTimeoutNs": args.attempt_timeout_ms * 1000000,
        "overallDeadlineNs": args.overall_deadline_ms * 1000000,
        "elapsedNs": monotonic_ns() - started_monotonic_ns,
        "sampleTarget": args.samples,
        "observedSamples": len(samples),
        "totalProbeAttempts": total_attempts,
        "sampleAttemptCounts": sample_attempt_counts,
        "finishHandshake": {
            "attemptsUsed": finish_attempts,
            "acknowledged": finish_acknowledged,
            "accepted": finish_accepted,
        },
        "completedBeforeDeadline": completed_before_deadline,
        "errors": deduplicated_errors,
    })
    certificate["valid"] = bool(
        not deduplicated_errors and len(samples) == args.samples and
        finish_acknowledged and finish_accepted and completed_before_deadline)
    add_event(events, "CLIENT_COMPLETE" if certificate["valid"] else "CLIENT_FAILED",
              probeId=probe_id, valid=certificate["valid"])
    args.certificate_output.write_text(
        json.dumps(certificate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.events_output.write_text(
        "".join(json.dumps(item, sort_keys=True) + "\n" for item in events),
        encoding="utf-8")
    print(json.dumps({
        "certificateId": probe_id,
        "samples": len(samples),
        "probeAttempts": total_attempts,
        "finishAttempts": finish_attempts,
        "errors": deduplicated_errors,
        "valid": certificate["valid"],
    }, sort_keys=True))
    return 0 if certificate["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
