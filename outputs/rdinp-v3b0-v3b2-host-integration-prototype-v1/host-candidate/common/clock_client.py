#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import socket
import sys
import time
import uuid
from pathlib import Path

from clock_math import canonical_bytes, sha256_document
from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, load_plan
from rdinp_v3b2_finalize_client import (
    FinalizeTransferError,
    V3B2FinalizeClient,
)
from rdinp_v3b2_udp_phase_client import (
    BoundedUdpPhaseClient,
    PhaseResponseError,
    REQUIRED_MAX_REGISTERED_OPERATIONS,
)


def wall_ns():
    return int(time.time() * 1000000000)


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def remaining_seconds(deadline):
    return max(0.0, deadline - time.monotonic())


def wire(document):
    return canonical_bytes(document)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--attempt-timeout-ms", type=int, required=True)
    parser.add_argument("--matrix-deadline-ms", type=int, required=True)
    parser.add_argument("--spacing-ms", type=int, required=True)
    parser.add_argument("--attempt-ordinal", type=int, choices=(1, 2, 3), required=True)
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-boot-id", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit("refusing to overwrite client evidence")
    args.output_dir.mkdir(parents=True)
    (args.output_dir / "candidates").mkdir()
    plan = load_plan(args.plan)
    if (args.port != plan["externalUdpPort"] or
            args.attempt_timeout_ms != plan["attemptTimeoutMs"] or
            args.matrix_deadline_ms != plan["matrixDeadlineMs"] or
            args.spacing_ms != plan["interSampleSpacingMs"]):
        raise SystemExit("runtime parameters do not match frozen plan")
    study_run_id = "v3b0q-" + uuid.uuid4().hex
    matrix_started_mono = monotonic_ns()
    matrix_deadline = time.monotonic() + args.matrix_deadline_ms / 1000.0
    events = HashLedger(args.output_dir / "client-events.jsonl")
    trial_ledger = HashLedger(args.output_dir / "client-trials.jsonl")
    errors = []
    completed_trial_ids = []
    trial_records = []
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    active_trial_id = None

    def record_v3b2_event(item):
        event = dict(item)
        event.setdefault("studyRunId", study_run_id)
        if active_trial_id is not None:
            event.setdefault("trialId", active_trial_id)
        events.append(event)

    phase_client = BoundedUdpPhaseClient(
        sock, (args.host, args.port), max_wire_payload_bytes=1000,
        max_registered_operations=REQUIRED_MAX_REGISTERED_OPERATIONS,
        event_callback=record_v3b2_event)
    finalize_client = V3B2FinalizeClient(phase_client, plan)

    def record(event, payload=None, peer=None, **fields):
        item = {"event": event, "wallNs": str(wall_ns()), "monotonicNs": str(monotonic_ns())}
        if payload is not None:
            item["payloadSha256"] = sha256_bytes(payload)
            item["payloadBytes"] = len(payload)
        if peer is not None:
            item["peer"] = "%s:%d" % peer
        item.update(fields)
        events.append(item)

    def receive_matching(deadline, predicate, trial_id, phase):
        while remaining_seconds(deadline) > 0:
            sock.settimeout(remaining_seconds(deadline))
            try:
                payload, peer = sock.recvfrom(65535)
            except socket.timeout:
                return None, None, None
            try:
                message = json.loads(payload.decode("utf-8"), parse_constant=reject_nonfinite)
            except (ValueError, UnicodeDecodeError) as exc:
                record("CLIENT_INVALID_JSON", payload=payload, peer=peer,
                       trialId=trial_id, phase=phase, reason=str(exc))
                continue
            try:
                routed = phase_client.route_background_datagram(payload, peer, phase)
            except PhaseResponseError as exc:
                record("CLIENT_V3B2_BACKGROUND_ROUTING_ERROR", payload=payload, peer=peer,
                       trialId=trial_id, phase=phase, reasonCode=type(exc).__name__,
                       reason=str(exc))
                errors.append("v3b2-background-routing-error:%s:%s:%s" %
                              (phase, type(exc).__name__, str(exc)))
                return None, None, None
            if routed:
                continue
            if isinstance(message, dict) and predicate(message):
                return message, peer, payload
            record("CLIENT_STALE_RESPONSE", payload=payload, peer=peer,
                   trialId=trial_id, phase=phase, messageType=(message.get("type")
                                                                if isinstance(message, dict) else None))
        return None, None, None

    def control_exchange(base, expected_type, deadline, trial_id, phase):
        control_attempts_sent = 0
        for control_attempt in range(1, plan["controlAttempts"] + 1):
            if errors:
                break
            if remaining_seconds(deadline) <= 0:
                break
            message = dict(base)
            message["controlAttempt"] = control_attempt
            payload = wire(message)
            sock.sendto(payload, (args.host, args.port))
            control_attempts_sent = control_attempt
            record("CLIENT_CONTROL_SEND", payload=payload, studyRunId=study_run_id,
                   trialId=trial_id, phase=phase, messageType=message["type"],
                   controlAttempt=control_attempt)
            attempt_deadline = min(deadline, time.monotonic() + args.attempt_timeout_ms / 1000.0)

            def matches(response):
                return bool(
                    response.get("protocol") == PROTOCOL and response.get("version") == VERSION and
                    response.get("type") == expected_type and
                    response.get("studyRunId") == study_run_id and
                    response.get("trialId") == base.get("trialId") and
                    response.get("probeId") == base.get("probeId") and
                    response.get("controlAttempt") == control_attempt)

            response, peer, response_payload = receive_matching(
                attempt_deadline, matches, trial_id, phase)
            if response is not None:
                record("CLIENT_CONTROL_RESPONSE", payload=response_payload, peer=peer,
                       studyRunId=study_run_id, trialId=trial_id, phase=phase,
                       messageType=expected_type, controlAttempt=control_attempt,
                       accepted=response.get("accepted"))
                return response, control_attempt
            record("CLIENT_CONTROL_TIMEOUT", studyRunId=study_run_id, trialId=trial_id,
                   phase=phase, controlAttempt=control_attempt)
        return None, control_attempts_sent

    record("CLIENT_MATRIX_STARTED", studyRunId=study_run_id,
           attemptOrdinal=args.attempt_ordinal,
           qualificationPlanSha256=plan["planSha256"],
           targetV3BPlanSha256=plan["v3bCompositionPlanSha256"])
    for trial_plan in plan["trials"]:
        trial_id = trial_plan["trialId"]
        active_trial_id = trial_id
        probe_id = "%s:%s" % (study_run_id, trial_id)
        trial_started_mono = monotonic_ns()
        trial_deadline = min(matrix_deadline,
                             time.monotonic() + plan["perCertificateDeadlineMs"] / 1000.0)
        challenge_request_id = uuid.uuid4().hex
        start = {
            "protocol": PROTOCOL, "version": VERSION, "type": "B0_CERT_START",
            "studyRunId": study_run_id, "trialId": trial_id, "probeId": probe_id,
            "planSha256": plan["planSha256"],
            "targetV3BPlanSha256": plan["v3bCompositionPlanSha256"],
            "challengeRequestId": challenge_request_id,
            "clientId": args.client_id, "clientBootId": args.client_boot_id,
            "issuerBuildSha256": plan["issuerBuildSha256"],
            "verifierBuildSha256": plan["verifierBuildSha256"],
            "attemptOrdinal": args.attempt_ordinal,
        }
        start_response, start_attempts = control_exchange(
            start, "B0_CERT_START_ACK", trial_deadline, trial_id, "START")
        if start_response is None or not start_response.get("accepted"):
            errors.append("start-not-accepted:" + trial_id)
            break
        challenge_nonce = start_response.get("challengeNonce")
        server_boot_id = start_response.get("serverBootId")
        if (not isinstance(challenge_nonce, str) or len(challenge_nonce) != 64 or
                start_response.get("issuerBuildSha256") != plan["issuerBuildSha256"] or
                start_response.get("verifierBuildSha256") != plan["verifierBuildSha256"]):
            errors.append("challenge-contract:" + trial_id)
            break

        samples = []
        total_probe_sends = 0
        target_success_attempt = None
        for sequence in range(1, trial_plan["sampleTarget"] + 1):
            successful_attempt = None
            for attempt in range(1, plan["maxAttemptsPerRoundTrip"] + 1):
                if remaining_seconds(trial_deadline) <= 0:
                    break
                total_probe_sends += 1
                client_send_wall = wall_ns()
                client_send_mono = monotonic_ns()
                request = {
                    "protocol": PROTOCOL, "version": VERSION, "type": "B0_PROBE_REQUEST",
                    "studyRunId": study_run_id, "trialId": trial_id, "probeId": probe_id,
                    "challengeNonce": challenge_nonce, "sequence": sequence, "attempt": attempt,
                    "clientSendWallNs": str(client_send_wall),
                    "clientSendMonotonicNs": str(client_send_mono),
                }
                request_payload = wire(request)
                sock.sendto(request_payload, (args.host, args.port))
                record("CLIENT_PROBE_SEND", payload=request_payload, studyRunId=study_run_id,
                       trialId=trial_id, probeId=probe_id, sequence=sequence, attempt=attempt,
                       clientSendWallNs=str(client_send_wall),
                       clientSendMonotonicNs=str(client_send_mono))
                attempt_deadline = min(trial_deadline,
                                       time.monotonic() + args.attempt_timeout_ms / 1000.0)

                def probe_matches(response):
                    return bool(
                        response.get("protocol") == PROTOCOL and response.get("version") == VERSION and
                        response.get("type") == "B0_PROBE_RESPONSE" and
                        response.get("studyRunId") == study_run_id and
                        response.get("trialId") == trial_id and response.get("probeId") == probe_id and
                        response.get("challengeNonce") == challenge_nonce and
                        response.get("sequence") == sequence and response.get("attempt") == attempt and
                        response.get("clientSendWallNs") == str(client_send_wall) and
                        response.get("clientSendMonotonicNs") == str(client_send_mono) and
                        response.get("requestPayloadSha256") == sha256_bytes(request_payload))

                response, peer, response_payload = receive_matching(
                    attempt_deadline, probe_matches, trial_id, "PROBE")
                if response is None:
                    record("CLIENT_PROBE_TIMEOUT", studyRunId=study_run_id, trialId=trial_id,
                           probeId=probe_id, sequence=sequence, attempt=attempt)
                    continue
                client_receive_wall = wall_ns()
                client_receive_mono = monotonic_ns()
                sample = {
                    "sequence": sequence, "attempt": attempt,
                    "clientSendWallNs": str(client_send_wall),
                    "clientSendMonotonicNs": str(client_send_mono),
                    "serverReceiveWallNs": response["serverReceiveWallNs"],
                    "serverReceiveMonotonicNs": response["serverReceiveMonotonicNs"],
                    "serverSendWallNs": response["serverSendWallNs"],
                    "serverSendMonotonicNs": response["serverSendMonotonicNs"],
                    "clientReceiveWallNs": str(client_receive_wall),
                    "clientReceiveMonotonicNs": str(client_receive_mono),
                    "requestPayloadSha256": sha256_bytes(request_payload),
                    "responsePayloadSha256": sha256_bytes(response_payload),
                }
                samples.append(sample)
                successful_attempt = attempt
                if sequence == trial_plan["targetSequence"]:
                    target_success_attempt = attempt
                record("CLIENT_PROBE_RESPONSE", payload=response_payload, peer=peer,
                       studyRunId=study_run_id, trialId=trial_id, probeId=probe_id,
                       sequence=sequence, attempt=attempt,
                       clientReceiveWallNs=str(client_receive_wall),
                       clientReceiveMonotonicNs=str(client_receive_mono))
                break
            if successful_attempt is None:
                errors.append("probe-budget-exhausted:%s:%d" % (trial_id, sequence))
                break
            if sequence < trial_plan["sampleTarget"] and args.spacing_ms > 0:
                time.sleep(min(args.spacing_ms / 1000.0, remaining_seconds(trial_deadline)))
        if len(samples) != trial_plan["sampleTarget"]:
            break

        issued_client_wall = wall_ns()
        issued_client_mono = monotonic_ns()
        try:
            finalize_result = finalize_client.finalize(
                study_run_id=study_run_id,
                trial_id=trial_id,
                probe_id=probe_id,
                challenge_request_id=challenge_request_id,
                challenge_nonce=challenge_nonce,
                client_id=args.client_id,
                client_boot_id=args.client_boot_id,
                server_id=start_response["serverId"],
                server_boot_id=server_boot_id,
                samples=samples,
                issued_client_wall_ns=issued_client_wall,
                issued_client_monotonic_ns=issued_client_mono,
                trial_deadline_monotonic=trial_deadline,
            )
        except FinalizeTransferError as exc:
            record("CLIENT_V3B2_FINALIZE_FAILED", studyRunId=study_run_id,
                   trialId=trial_id, probeId=probe_id, failedPhase=exc.phase,
                   reasonCode=exc.reason_code,
                   abortResponse=exc.abort_response,
                   abortError=exc.abort_error,
                   abortTerminalState=(exc.abort_response.get("terminalState")
                                       if isinstance(exc.abort_response, dict) else None),
                   finalizeDiagnostics=exc.diagnostics)
            errors.append("finalize-transfer-failed:" + trial_id + ":" + exc.reason_code)
            break
        certificate = finalize_result["certificate"]
        certificate_sha = finalize_result["certificateSha256"]
        evidence_document = finalize_result["evidenceDocument"]
        finalize_attempts = finalize_result["logicalOperationCount"]
        write_json(args.output_dir / "candidates" / (trial_id + ".json"), certificate)

        observations = []
        for expected in trial_plan["observations"]:
            target_client_mono = int(certificate["issuedClientMonotonicNs"]) + expected["targetAgeMs"] * 1000000
            delay = (target_client_mono - monotonic_ns()) / 1000000000.0
            if delay > 0:
                time.sleep(delay)
            client_now_wall = wall_ns()
            client_now_mono = monotonic_ns()
            consume = {
                "protocol": PROTOCOL, "version": VERSION, "type": "B0_CONSUME_REQUEST",
                "studyRunId": study_run_id, "trialId": trial_id, "probeId": probe_id,
                "challengeNonce": challenge_nonce, "observation": expected["name"],
                "clientBootId": args.client_boot_id,
                "candidateCertificateSha256": certificate_sha,
                "clientNowWallNs": str(client_now_wall),
                "clientNowMonotonicNs": str(client_now_mono),
            }
            consume_response, consume_attempts = control_exchange(
                consume, "B0_CONSUME_ACK", trial_deadline, trial_id,
                "CONSUME_" + expected["name"])
            if consume_response is None or not consume_response.get("accepted"):
                errors.append("consume-not-accepted:%s:%s" % (trial_id, expected["name"]))
                break
            decision = consume_response.get("decision", {})
            decision_ok = bool(
                decision.get("temporalValid") == expected["expectedTemporalValid"] and
                decision.get("profileAdmissibleIfQualified") ==
                expected["expectedProfileAdmissibleIfQualified"])
            if expected["expectedPrimaryReason"] != "ACCEPT":
                decision_ok = bool(
                    decision_ok and
                    (expected["expectedPrimaryReason"] in decision.get("temporalReasons", []) or
                     expected["expectedPrimaryReason"] in decision.get("admissionReasons", [])))
            observation_record = {
                "name": expected["name"], "targetAgeMs": expected["targetAgeMs"],
                "clientNowWallNs": client_now_wall, "clientNowMonotonicNs": client_now_mono,
                "serverNowWallNs": int(consume_response["serverNowWallNs"]),
                "serverNowMonotonicNs": int(consume_response["serverNowMonotonicNs"]),
                "controlAttempts": consume_attempts, "decision": decision,
                "matchesFrozenOracle": decision_ok,
            }
            observations.append(observation_record)
            record("CLIENT_LIFECYCLE_OBSERVATION", studyRunId=study_run_id,
                   trialId=trial_id, observation=expected["name"],
                   candidateCertificateSha256=certificate_sha,
                   temporalValid=decision.get("temporalValid"),
                   profileAdmissibleIfQualified=decision.get("profileAdmissibleIfQualified"),
                   matchesFrozenOracle=decision_ok)
            if not decision_ok:
                errors.append("lifecycle-oracle:%s:%s" % (trial_id, expected["name"]))
                break
        if len(observations) != len(trial_plan["observations"]) or errors:
            break

        finish = {
            "protocol": PROTOCOL, "version": VERSION, "type": "B0_TRIAL_FINISH",
            "studyRunId": study_run_id, "trialId": trial_id, "probeId": probe_id,
            "challengeNonce": challenge_nonce, "clientBootId": args.client_boot_id,
            "candidateCertificateSha256": certificate_sha,
            "observationNames": [item["name"] for item in observations],
        }
        finish_response, finish_attempts = control_exchange(
            finish, "B0_TRIAL_FINISH_ACK", trial_deadline, trial_id, "TRIAL_FINISH")
        accepted = bool(finish_response is not None and finish_response.get("accepted"))
        trial_record = {
            "studyRunId": study_run_id, "trialId": trial_id, "scenario": trial_plan["scenario"],
            "probeId": probe_id, "challengeRequestId": challenge_request_id,
            "challengeNonce": challenge_nonce, "clientBootId": args.client_boot_id,
            "serverBootId": server_boot_id, "startControlAttempts": start_attempts,
            "finalizeLogicalOperations": finalize_attempts,
            "finalizePhysicalRequestDatagrams": finalize_result["physicalRequestDatagrams"],
            "finalizeTransferId": finalize_result["transferId"],
            "finalizeCertificateId": certificate.get("certificateId"),
            "finalizeCertificatePayloadBytes": finalize_result["certificateBytes"],
            "finalizeCertificateChunkCount": finalize_result["certificateChunkCount"],
            "finalizeSampleTranscriptSha256": sha256_document(samples),
            "finalizeEvidenceSha256": sha256_document(evidence_document),
            "finalizeTransferElapsedNs": finalize_result["transferElapsedNs"],
            "finalizeTransferLeaseNs": finalize_result["transferLeaseNs"],
            "finalizePhaseElapsedNs": finalize_result["phaseElapsedNs"],
            "finishControlAttempts": finish_attempts,
            "sampleCount": len(samples), "clientProbeSends": total_probe_sends,
            "successfulTargetAttempt": target_success_attempt,
            "samples": samples, "candidateCertificate": certificate,
            "candidateCertificateSha256": certificate_sha,
            "lifecycleObservations": observations,
            "trialElapsedNs": monotonic_ns() - trial_started_mono,
            "accepted": accepted,
        }
        trial_ledger.append(trial_record)
        trial_records.append(trial_record)
        if not accepted:
            errors.append("trial-finish-not-accepted:" + trial_id)
            break
        completed_trial_ids.append(trial_id)

    matrix_acknowledged = False
    matrix_finish_attempts = 0
    if not errors and len(completed_trial_ids) == plan["trialCount"]:
        finish_matrix = {
            "protocol": PROTOCOL, "version": VERSION, "type": "B0_MATRIX_FINISH",
            "studyRunId": study_run_id, "trialId": None, "probeId": None,
            "completedTrialIds": completed_trial_ids, "planSha256": plan["planSha256"],
        }
        matrix_response, matrix_finish_attempts = control_exchange(
            finish_matrix, "B0_MATRIX_FINISH_ACK", matrix_deadline, None, "MATRIX_FINISH")
        matrix_acknowledged = bool(matrix_response is not None and matrix_response.get("accepted") and
                                   matrix_response.get("completedTrials") == plan["trialCount"])
        if not matrix_acknowledged:
            errors.append("matrix-finish-not-accepted")
    else:
        errors.append("matrix-incomplete")

    sock.close()
    events.close()
    trial_ledger.close()
    deduplicated = []
    for item in errors:
        if item not in deduplicated:
            deduplicated.append(item)
    valid = bool(not deduplicated and matrix_acknowledged and
                 len(trial_records) == plan["trialCount"] and
                 all(item["accepted"] for item in trial_records))
    summary = {
        "protocol": PROTOCOL, "version": VERSION, "study": plan["study"],
        "studyRunId": study_run_id, "planSha256": plan["planSha256"],
        "targetV3BPlanSha256": plan["v3bCompositionPlanSha256"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "attemptOrdinal": args.attempt_ordinal,
        "clientId": args.client_id, "clientBootId": args.client_boot_id,
        "expectedTrials": plan["trialCount"], "observedTrials": len(trial_records),
        "completedTrialIds": completed_trial_ids,
        "observedSamples": sum(item["sampleCount"] for item in trial_records),
        "observedLifecycleEvaluations": sum(len(item["lifecycleObservations"]) for item in trial_records),
        "matrixFinishAttempts": matrix_finish_attempts,
        "matrixAcknowledged": matrix_acknowledged,
        "matrixElapsedNs": monotonic_ns() - matrix_started_mono,
        "v3b2Finalize": {
            "logicalOperations": sum(item["finalizeLogicalOperations"]
                                      for item in trial_records),
            "requestDatagramsSent": phase_client.sent_datagrams,
            "responseDatagramsReceived": phase_client.received_datagrams,
            "duplicateResponseCopies": phase_client.duplicate_response_copies,
            "unmatchedResponses": phase_client.unmatched_responses,
            "registeredOperationCount": len(phase_client._collectors),
            "registeredOperationLimit": phase_client.max_registered_operations,
        },
        "runtimeParameters": {"host": args.host, "port": args.port,
                              "attemptTimeoutMs": args.attempt_timeout_ms,
                              "matrixDeadlineMs": args.matrix_deadline_ms,
                              "spacingMs": args.spacing_ms},
        "eventChainHead": events.chain_head, "trialChainHead": trial_ledger.chain_head,
        "errors": deduplicated, "valid": valid,
    }
    write_json(args.output_dir / "client-summary.json", summary)
    print(json.dumps(summary, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
