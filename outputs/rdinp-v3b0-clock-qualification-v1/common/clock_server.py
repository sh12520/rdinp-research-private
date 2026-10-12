#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import os
import socket
import sys
import time
import uuid
from pathlib import Path

from clock_math import build_certificate, canonical_bytes, evaluate_lifecycle, sha256_document, wall_step_residual_ns
from hash_ledger import HashLedger, sha256_bytes
from plan import PROTOCOL, VERSION, load_plan, trial_by_id


SERVER_ID = "ubuntu-v3b0-clock-server"


def wall_ns():
    return int(time.time() * 1000000000)


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def wire(document):
    return canonical_bytes(document)


def read_boot_id():
    path = Path("/proc/sys/kernel/random/boot_id")
    if not path.is_file():
        raise ValueError("server boot id unavailable")
    value = path.read_text(encoding="ascii").strip()
    if not value:
        raise ValueError("empty server boot id")
    return value


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def semantic_digest(message):
    material = dict(message)
    material.pop("controlAttempt", None)
    return sha256_document(material)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--ready-timeout-ms", type=int, required=True)
    parser.add_argument("--session-timeout-ms", type=int, required=True)
    parser.add_argument("--final-linger-ms", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ready-file", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists() or args.ready_file.exists():
        raise SystemExit("refusing to overwrite server evidence")
    args.output_dir.mkdir(parents=True)
    plan = load_plan(args.plan)
    if (args.port != plan["backendUdpPort"] or
            args.ready_timeout_ms != plan["serverReadyTimeoutMs"] or
            args.session_timeout_ms != plan["hostSessionTimeoutMs"] or
            args.final_linger_ms != plan["serverFinalLingerMs"]):
        raise SystemExit("server runtime parameters differ from frozen plan")
    trial_plans = trial_by_id(plan)
    server_boot_id = read_boot_id()
    events = HashLedger(args.output_dir / "server-events.jsonl")
    trial_ledger = HashLedger(args.output_dir / "server-trials.jsonl")
    nonce_ledger = HashLedger(args.output_dir / "nonce-ledger.jsonl")
    errors = []
    states = {}
    accepted_run_id = None
    accepted_attempt_ordinal = None
    matrix_ack_seen = False
    ready_deadline = time.monotonic() + args.ready_timeout_ms / 1000.0
    session_deadline = None
    final_deadline = None
    termination_reason = "not-started"
    counters = {
        "challengeIssued": 0,
        "nonceBurned": 0,
        "probeRequestReceived": 0,
        "probeResponseSent": 0,
        "certificateCandidatesIssued": 0,
        "lifecycleEvaluations": 0,
        "trialsAccepted": 0,
    }
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def record(event, payload=None, peer=None, **fields):
        item = {"event": event, "wallNs": str(wall_ns()), "monotonicNs": str(monotonic_ns())}
        if payload is not None:
            item["payloadSha256"] = sha256_bytes(payload)
            item["payloadBytes"] = len(payload)
        if peer is not None:
            item["peer"] = "%s:%d" % peer
        item.update(fields)
        events.append(item)

    def send(document, peer, event_name):
        payload = wire(document)
        sock.sendto(payload, peer)
        record(event_name, payload=payload, peer=peer,
               studyRunId=document.get("studyRunId"), trialId=document.get("trialId"),
               messageType=document.get("type"), controlAttempt=document.get("controlAttempt"))
        return payload

    def base_response(message, response_type):
        return {
            "protocol": PROTOCOL,
            "version": VERSION,
            "type": response_type,
            "studyRunId": message.get("studyRunId"),
            "trialId": message.get("trialId"),
            "probeId": message.get("probeId"),
            "controlAttempt": message.get("controlAttempt"),
        }

    success = False
    try:
        sock.bind((args.host, args.port))
        args.ready_file.parent.mkdir(parents=True, exist_ok=True)
        args.ready_file.write_text("ready\n", encoding="ascii")
        print(json.dumps({"event": "V3B0_CLOCK_SERVER_READY", "host": args.host,
                          "port": args.port, "serverBootId": server_boot_id}, sort_keys=True), flush=True)
        record("SERVER_READY", host=args.host, port=args.port, serverBootId=server_boot_id)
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
                if reason == "final-linger-complete" and matrix_ack_seen:
                    success = True
                else:
                    errors.append(reason)
                break
            sock.settimeout(min(0.5, remaining))
            try:
                payload, peer = sock.recvfrom(65535)
            except socket.timeout:
                continue
            try:
                message = json.loads(payload.decode("utf-8"), parse_constant=reject_nonfinite)
            except (ValueError, UnicodeDecodeError) as exc:
                errors.append("invalid-json")
                record("SERVER_INVALID_JSON", payload=payload, peer=peer, reason=str(exc))
                continue
            if not isinstance(message, dict) or message.get("protocol") != PROTOCOL or message.get("version") != VERSION:
                errors.append("foreign-protocol")
                record("SERVER_FOREIGN_PROTOCOL", payload=payload, peer=peer)
                continue
            message_type = message.get("type")
            run_id = message.get("studyRunId")
            trial_id = message.get("trialId")
            if accepted_run_id is None:
                if message_type != "B0_CERT_START" or not isinstance(run_id, str) or not run_id:
                    errors.append("message-before-start")
                    record("SERVER_MESSAGE_BEFORE_START", payload=payload, peer=peer, messageType=message_type)
                    continue
                accepted_run_id = run_id
                session_deadline = time.monotonic() + args.session_timeout_ms / 1000.0
            elif run_id != accepted_run_id:
                errors.append("study-run-mismatch")
                record("SERVER_RUN_REJECT", payload=payload, peer=peer, studyRunId=run_id)
                continue

            if message_type == "B0_CERT_START":
                trial = trial_plans.get(trial_id)
                valid = bool(
                    trial is not None and message.get("planSha256") == plan["planSha256"] and
                    message.get("targetV3BPlanSha256") == plan["v3bCompositionPlanSha256"] and
                    message.get("issuerBuildSha256") == plan["issuerBuildSha256"] and
                    message.get("verifierBuildSha256") == plan["verifierBuildSha256"] and
                    message.get("probeId") == "%s:%s" % (run_id, trial_id) and
                    isinstance(message.get("challengeRequestId"), str) and
                    bool(message.get("challengeRequestId")) and
                    isinstance(message.get("clientId"), str) and bool(message.get("clientId")) and
                    isinstance(message.get("clientBootId"), str) and bool(message.get("clientBootId")) and
                    type(message.get("attemptOrdinal")) is int and
                    1 <= message.get("attemptOrdinal") <= plan["maximumFreshRunAttempts"] and
                    (accepted_attempt_ordinal is None or
                     message.get("attemptOrdinal") == accepted_attempt_ordinal))
                response = base_response(message, "B0_CERT_START_ACK")
                response["accepted"] = valid
                if not valid:
                    response["reason"] = "START_CONTRACT_REJECTED"
                    send(response, peer, "SERVER_START_REJECT")
                    errors.append("start-rejected:" + str(trial_id))
                    continue
                digest = semantic_digest(message)
                if accepted_attempt_ordinal is None:
                    accepted_attempt_ordinal = message["attemptOrdinal"]
                state = states.get(trial_id)
                if state is None:
                    nonce = os.urandom(32).hex()
                    state = {
                        "trialPlan": trial,
                        "startDigest": digest,
                        "challengeNonce": nonce,
                        "challengeRequestId": message["challengeRequestId"],
                        "clientBootId": message["clientBootId"],
                        "clientId": message["clientId"],
                        "probeId": message["probeId"],
                        "probeResponses": {},
                        "observations": {},
                        "observationDigests": {},
                    }
                    states[trial_id] = state
                    counters["challengeIssued"] += 1
                    nonce_ledger.append({"event": "NONCE_ISSUED", "studyRunId": run_id,
                                         "trialId": trial_id, "challengeRequestId": message["challengeRequestId"],
                                         "challengeNonce": nonce})
                elif state["startDigest"] != digest:
                    response["accepted"] = False
                    response["reason"] = "START_IDENTITY_COLLISION"
                    send(response, peer, "SERVER_START_COLLISION")
                    errors.append("start-collision:" + str(trial_id))
                    continue
                response.update({
                    "challengeRequestId": state["challengeRequestId"],
                    "challengeNonce": state["challengeNonce"],
                    "serverId": SERVER_ID,
                    "serverBootId": server_boot_id,
                    "issuerBuildSha256": plan["issuerBuildSha256"],
                    "verifierBuildSha256": plan["verifierBuildSha256"],
                })
                send(response, peer, "SERVER_CHALLENGE")
                continue

            if message_type == "B0_MATRIX_FINISH":
                response = base_response(message, "B0_MATRIX_FINISH_ACK")
                completed_raw = message.get("completedTrialIds")
                completed_valid = bool(
                    isinstance(completed_raw, list) and
                    all(isinstance(item, str) for item in completed_raw) and
                    message.get("planSha256") == plan["planSha256"])
                completed = sorted(completed_raw) if completed_valid else []
                expected = sorted(item["trialId"] for item in plan["trials"])
                accepted = bool(completed_valid and completed == expected and
                                all(states.get(item, {}).get("finished") for item in expected))
                response.update({"accepted": accepted, "completedTrials": len(completed),
                                 "planSha256": plan["planSha256"]})
                send(response, peer, "SERVER_MATRIX_FINISH_ACK")
                if accepted:
                    matrix_ack_seen = True
                    final_deadline = time.monotonic() + args.final_linger_ms / 1000.0
                else:
                    errors.append("matrix-finish-rejected")
                continue

            state = states.get(trial_id)
            if state is None:
                errors.append("unknown-trial:" + str(trial_id))
                record("SERVER_UNKNOWN_TRIAL", payload=payload, peer=peer, trialId=trial_id)
                continue
            if message.get("probeId") != state["probeId"]:
                errors.append("probe-id-mismatch:" + str(trial_id))
                record("SERVER_PROBE_ID_REJECT", payload=payload, peer=peer,
                       trialId=trial_id, messageType=message_type)
                continue
            if message.get("challengeNonce") != state["challengeNonce"]:
                errors.append("challenge-mismatch:" + str(trial_id))
                record("SERVER_CHALLENGE_REJECT", payload=payload, peer=peer, trialId=trial_id)
                continue

            if message_type == "B0_PROBE_REQUEST":
                try:
                    sequence = int(message["sequence"])
                    attempt = int(message["attempt"])
                    client_send_wall = int(message["clientSendWallNs"])
                    client_send_mono = int(message["clientSendMonotonicNs"])
                except (KeyError, TypeError, ValueError, OverflowError):
                    errors.append("malformed-probe:" + trial_id)
                    continue
                key = (sequence, attempt)
                request_digest = sha256_bytes(payload)
                cached = state["probeResponses"].get(key)
                if cached is not None:
                    if cached["requestDigest"] != request_digest:
                        errors.append("probe-identity-collision:%s:%d:%d" % (trial_id, sequence, attempt))
                        continue
                    sock.sendto(cached["wire"], peer)
                    record("SERVER_PROBE_REPLAY", payload=cached["wire"], peer=peer,
                           studyRunId=run_id, trialId=trial_id, probeId=state["probeId"],
                           sequence=sequence, attempt=attempt)
                    continue
                if not (1 <= sequence <= state["trialPlan"]["sampleTarget"] and
                        1 <= attempt <= plan["maxAttemptsPerRoundTrip"]):
                    errors.append("probe-range:" + trial_id)
                    continue
                server_receive_wall = wall_ns()
                server_receive_mono = monotonic_ns()
                response = {
                    "protocol": PROTOCOL, "version": VERSION, "type": "B0_PROBE_RESPONSE",
                    "studyRunId": run_id, "trialId": trial_id, "probeId": state["probeId"],
                    "challengeNonce": state["challengeNonce"], "sequence": sequence, "attempt": attempt,
                    "clientSendWallNs": str(client_send_wall),
                    "clientSendMonotonicNs": str(client_send_mono),
                    "serverReceiveWallNs": str(server_receive_wall),
                    "serverReceiveMonotonicNs": str(server_receive_mono),
                    "serverSendWallNs": str(wall_ns()),
                    "serverSendMonotonicNs": str(monotonic_ns()),
                    "requestPayloadSha256": request_digest,
                }
                response_wire = wire(response)
                state["probeResponses"][key] = {
                    "requestDigest": request_digest, "request": dict(message),
                    "response": response, "wire": response_wire,
                }
                counters["probeRequestReceived"] += 1
                counters["probeResponseSent"] += 1
                record("SERVER_PROBE_RECEIVE", payload=payload, peer=peer, studyRunId=run_id,
                       trialId=trial_id, probeId=state["probeId"], sequence=sequence, attempt=attempt)
                sock.sendto(response_wire, peer)
                record("SERVER_PROBE_RESPONSE", payload=response_wire, peer=peer, studyRunId=run_id,
                       trialId=trial_id, probeId=state["probeId"], sequence=sequence, attempt=attempt,
                       requestPayloadSha256=request_digest)
                continue

            if message_type == "B0_FINALIZE_REQUEST":
                response = base_response(message, "B0_FINALIZE_ACK")
                digest = semantic_digest(message)
                if "finalizeDigest" in state:
                    if state["finalizeDigest"] != digest:
                        response.update({"accepted": False, "reason": "NONCE_REPLAY_OR_COLLISION",
                                         "challengeNonce": state["challengeNonce"]})
                        send(response, peer, "SERVER_FINALIZE_COLLISION")
                        errors.append("finalize-collision:" + trial_id)
                        continue
                    response.update({"accepted": True, "challengeNonce": state["challengeNonce"],
                                     "candidateCertificate": state["certificate"],
                                     "candidateCertificateSha256": state["certificateSha256"]})
                    send(response, peer, "SERVER_FINALIZE_REPLAY")
                    continue
                samples = message.get("samples")
                validation_errors = []
                if message.get("clientBootId") != state["clientBootId"]:
                    validation_errors.append("client-boot-binding")
                if not isinstance(samples, list) or len(samples) != state["trialPlan"]["sampleTarget"]:
                    validation_errors.append("sample-count")
                else:
                    for expected_sequence, sample in enumerate(samples, 1):
                        try:
                            key = (int(sample["sequence"]), int(sample["attempt"]))
                            cached = state["probeResponses"][key]
                            server_response = cached["response"]
                            if int(sample["sequence"]) != expected_sequence:
                                validation_errors.append("sample-order")
                            for name in ("clientSendWallNs", "clientSendMonotonicNs",
                                         "serverReceiveWallNs", "serverReceiveMonotonicNs",
                                         "serverSendWallNs", "serverSendMonotonicNs"):
                                if str(sample[name]) != str(server_response[name]):
                                    validation_errors.append("sample-field:%d:%s" % (expected_sequence, name))
                            if sample.get("requestPayloadSha256") != cached["requestDigest"]:
                                validation_errors.append("sample-request-digest:%d" % expected_sequence)
                            if sample.get("responsePayloadSha256") != sha256_bytes(cached["wire"]):
                                validation_errors.append("sample-response-digest:%d" % expected_sequence)
                            if int(sample["clientReceiveMonotonicNs"]) < int(sample["clientSendMonotonicNs"]):
                                validation_errors.append("client-monotonic-order:%d" % expected_sequence)
                        except (KeyError, TypeError, ValueError, OverflowError):
                            validation_errors.append("sample-identity:%d" % expected_sequence)
                try:
                    issued_client_wall = int(message["issuedClientWallNs"])
                    issued_client_mono = int(message["issuedClientMonotonicNs"])
                    if samples and issued_client_mono < max(int(item["clientReceiveMonotonicNs"]) for item in samples):
                        validation_errors.append("client-issue-before-samples")
                except (KeyError, TypeError, ValueError, OverflowError):
                    validation_errors.append("client-issue-anchor")
                    issued_client_wall = issued_client_mono = 0
                issued_server_wall = wall_ns()
                issued_server_mono = monotonic_ns()
                if samples:
                    tolerance = int(plan["profile"]["maximumWallMonotonicDivergenceNs"])
                    first = samples[0]
                    client_residual = wall_step_residual_ns(
                        issued_client_wall, first["clientReceiveWallNs"],
                        issued_client_mono, first["clientReceiveMonotonicNs"])
                    server_residual = wall_step_residual_ns(
                        issued_server_wall, first["serverSendWallNs"],
                        issued_server_mono, first["serverSendMonotonicNs"])
                    if abs(client_residual) > tolerance or abs(server_residual) > tolerance:
                        validation_errors.append("issuance-wall-monotonic-discontinuity")
                if validation_errors:
                    response.update({"accepted": False, "reason": "FINALIZE_EVIDENCE_REJECTED",
                                     "validationErrors": sorted(set(validation_errors)),
                                     "challengeNonce": state["challengeNonce"]})
                    send(response, peer, "SERVER_FINALIZE_REJECT")
                    errors.append("finalize-rejected:" + trial_id)
                    continue
                issuance = {
                    "certificateId": "v3b0q-" + uuid.uuid4().hex,
                    "studyRunId": run_id, "trialId": trial_id,
                    "challengeRequestId": state["challengeRequestId"],
                    "challengeNonce": state["challengeNonce"],
                    "clientId": state["clientId"], "serverId": SERVER_ID,
                    "clientBootId": state["clientBootId"], "serverBootId": server_boot_id,
                    "issuedClientWallNs": issued_client_wall,
                    "issuedClientMonotonicNs": issued_client_mono,
                    "issuedServerWallNs": issued_server_wall,
                    "issuedServerMonotonicNs": issued_server_mono,
                }
                evidence_document = {
                    "protocol": PROTOCOL, "version": VERSION,
                    "studyRunId": run_id, "trialId": trial_id,
                    "qualificationPlanSha256": plan["planSha256"],
                    "targetV3BPlanSha256": plan["v3bCompositionPlanSha256"],
                    "challengeRequestId": state["challengeRequestId"],
                    "challengeNonce": state["challengeNonce"],
                    "clientId": state["clientId"], "serverId": SERVER_ID,
                    "clientBootId": state["clientBootId"], "serverBootId": server_boot_id,
                    "issuerBuildSha256": plan["issuerBuildSha256"],
                    "verifierBuildSha256": plan["verifierBuildSha256"],
                    "samples": samples,
                    "issuedClientWallNs": issued_client_wall,
                    "issuedClientMonotonicNs": issued_client_mono,
                    "issuedServerWallNs": issued_server_wall,
                    "issuedServerMonotonicNs": issued_server_mono,
                }
                evidence_sha = sha256_document(evidence_document)
                try:
                    certificate = build_certificate(samples, issuance, plan, evidence_sha)
                except ValueError as exc:
                    response.update({"accepted": False, "reason": "CERTIFICATE_DERIVATION_REJECTED",
                                     "validationErrors": [str(exc)],
                                     "challengeNonce": state["challengeNonce"]})
                    send(response, peer, "SERVER_DERIVATION_REJECT")
                    errors.append("derivation-rejected:" + trial_id)
                    continue
                certificate_sha = sha256_document(certificate)
                state.update({
                    "finalizeDigest": digest, "evidenceDocument": evidence_document,
                    "evidenceSha256": evidence_sha, "certificate": certificate,
                    "certificateSha256": certificate_sha,
                })
                nonce_ledger.append({"event": "NONCE_BURNED", "studyRunId": run_id,
                                     "trialId": trial_id, "challengeNonce": state["challengeNonce"],
                                     "evidenceSha256": evidence_sha,
                                     "candidateCertificateSha256": certificate_sha})
                counters["nonceBurned"] += 1
                counters["certificateCandidatesIssued"] += 1
                response.update({"accepted": True, "challengeNonce": state["challengeNonce"],
                                 "candidateCertificate": certificate,
                                 "candidateCertificateSha256": certificate_sha})
                send(response, peer, "SERVER_CANDIDATE_ISSUED")
                continue

            if message_type == "B0_CONSUME_REQUEST":
                response = base_response(message, "B0_CONSUME_ACK")
                observation = message.get("observation")
                digest = semantic_digest(message)
                if observation in state["observations"]:
                    if state["observationDigests"][observation] != digest:
                        response.update({"accepted": False, "reason": "OBSERVATION_IDENTITY_COLLISION",
                                         "challengeNonce": state["challengeNonce"]})
                        send(response, peer, "SERVER_OBSERVATION_COLLISION")
                        errors.append("observation-collision:" + trial_id)
                        continue
                    cached = dict(state["observations"][observation]["response"])
                    cached["controlAttempt"] = message.get("controlAttempt")
                    send(cached, peer, "SERVER_OBSERVATION_REPLAY")
                    continue
                if "certificate" not in state or observation not in [item["name"] for item in state["trialPlan"]["observations"]]:
                    response.update({"accepted": False, "reason": "OBSERVATION_CONTRACT_REJECTED",
                                     "challengeNonce": state["challengeNonce"]})
                    send(response, peer, "SERVER_OBSERVATION_REJECT")
                    errors.append("observation-rejected:" + trial_id)
                    continue
                if (message.get("candidateCertificateSha256") != state["certificateSha256"] or
                        message.get("clientBootId") != state["clientBootId"]):
                    response.update({"accepted": False, "reason": "CERTIFICATE_OR_BOOT_MISMATCH",
                                     "challengeNonce": state["challengeNonce"]})
                    send(response, peer, "SERVER_OBSERVATION_REJECT")
                    errors.append("observation-binding:" + trial_id)
                    continue
                try:
                    client_now_wall = int(message["clientNowWallNs"])
                    client_now_mono = int(message["clientNowMonotonicNs"])
                except (KeyError, TypeError, ValueError, OverflowError):
                    response.update({"accepted": False, "reason": "MALFORMED_CLIENT_TIME_ANCHOR",
                                     "challengeNonce": state["challengeNonce"]})
                    send(response, peer, "SERVER_OBSERVATION_REJECT")
                    errors.append("observation-time-anchor:" + trial_id)
                    continue
                server_now_wall = wall_ns()
                server_now_mono = monotonic_ns()
                context = {
                    "studyRunId": run_id, "trialId": trial_id,
                    "planSha256": plan["v3bCompositionPlanSha256"],
                    "qualificationPlanSha256": plan["planSha256"],
                    "challengeNonce": state["challengeNonce"],
                    "clientId": state["clientId"], "serverId": SERVER_ID,
                    "clientBootId": state["clientBootId"], "serverBootId": server_boot_id,
                    "issuerBuildSha256": plan["issuerBuildSha256"],
                    "verifierBuildSha256": plan["verifierBuildSha256"],
                    "evidenceSha256": state["evidenceSha256"],
                    "clientNowWallNs": client_now_wall,
                    "clientNowMonotonicNs": client_now_mono,
                    "serverNowWallNs": server_now_wall,
                    "serverNowMonotonicNs": server_now_mono,
                }
                decision = evaluate_lifecycle(state["certificate"], context, plan, allow_candidate=True)
                response.update({"accepted": True, "challengeNonce": state["challengeNonce"],
                                 "observation": observation, "decision": decision,
                                 "serverNowWallNs": str(server_now_wall),
                                 "serverNowMonotonicNs": str(server_now_mono),
                                 "candidateCertificateSha256": state["certificateSha256"]})
                state["observationDigests"][observation] = digest
                state["observations"][observation] = {"request": dict(message),
                                                        "response": dict(response),
                                                        "decision": decision}
                counters["lifecycleEvaluations"] += 1
                send(response, peer, "SERVER_LIFECYCLE_EVALUATION")
                continue

            if message_type == "B0_TRIAL_FINISH":
                response = base_response(message, "B0_TRIAL_FINISH_ACK")
                finish_digest = semantic_digest(message)
                if "finishDigest" in state:
                    if state["finishDigest"] != finish_digest:
                        response.update({"accepted": False,
                                         "reason": "TRIAL_FINISH_IDENTITY_COLLISION",
                                         "challengeNonce": state["challengeNonce"]})
                        send(response, peer, "SERVER_TRIAL_FINISH_COLLISION")
                        errors.append("trial-finish-collision:" + trial_id)
                        continue
                    cached = dict(state["finishResponse"])
                    cached["controlAttempt"] = message.get("controlAttempt")
                    send(cached, peer, "SERVER_TRIAL_FINISH_REPLAY")
                    continue
                expected_observations = state["trialPlan"]["observations"]
                observation_ok = True
                for expected in expected_observations:
                    actual = state["observations"].get(expected["name"])
                    if actual is None:
                        observation_ok = False
                        continue
                    decision = actual["decision"]
                    if (decision["temporalValid"] != expected["expectedTemporalValid"] or
                            decision["profileAdmissibleIfQualified"] != expected["expectedProfileAdmissibleIfQualified"]):
                        observation_ok = False
                    if expected["expectedPrimaryReason"] != "ACCEPT" and (
                            expected["expectedPrimaryReason"] not in decision["admissionReasons"] and
                            expected["expectedPrimaryReason"] not in decision["temporalReasons"]):
                        observation_ok = False
                accepted = bool(
                    len(state["probeResponses"]) == state["trialPlan"]["expectedServerProbeReceives"] and
                    observation_ok and
                    message.get("clientBootId") == state["clientBootId"] and
                    message.get("observationNames") ==
                    [item["name"] for item in expected_observations] and
                    message.get("candidateCertificateSha256") == state.get("certificateSha256"))
                response.update({"accepted": accepted, "challengeNonce": state["challengeNonce"],
                                 "observedProbeAttempts": len(state["probeResponses"]),
                                 "observedLifecycleEvaluations": len(state["observations"])})
                trial_record = {
                    "studyRunId": run_id, "trialId": trial_id, "scenario": state["trialPlan"]["scenario"],
                    "probeId": state["probeId"], "challengeNonce": state["challengeNonce"],
                    "clientBootId": state["clientBootId"], "serverBootId": server_boot_id,
                    "candidateCertificate": state.get("certificate"),
                    "candidateCertificateSha256": state.get("certificateSha256"),
                    "evidenceSha256": state.get("evidenceSha256"),
                    "probeAttemptCount": len(state["probeResponses"]),
                    "lifecycleObservations": [state["observations"][item["name"]]
                                               for item in expected_observations
                                               if item["name"] in state["observations"]],
                    "accepted": accepted,
                }
                trial_ledger.append(trial_record)
                state["finished"] = accepted
                state["finishDigest"] = finish_digest
                state["finishResponse"] = dict(response)
                if accepted:
                    counters["trialsAccepted"] += 1
                else:
                    errors.append("trial-finish-rejected:" + trial_id)
                send(response, peer, "SERVER_TRIAL_FINISH_ACK")
                continue

            errors.append("unknown-message:" + str(message_type))
            record("SERVER_UNKNOWN_MESSAGE", payload=payload, peer=peer, messageType=message_type)
    except Exception as exc:
        errors.append("server-exception:" + str(exc))
        record("SERVER_EXCEPTION", reason=str(exc))
    finally:
        sock.close()
        if args.ready_file.exists():
            args.ready_file.unlink()
        events.close()
        trial_ledger.close()
        nonce_ledger.close()

    deduplicated = []
    for item in errors:
        if item not in deduplicated:
            deduplicated.append(item)
    valid = bool(success and matrix_ack_seen and not deduplicated and
                 counters["trialsAccepted"] == plan["trialCount"] and
                 counters["certificateCandidatesIssued"] == plan["trialCount"] and
                 counters["lifecycleEvaluations"] == plan["liveObservationCount"] and
                 counters["challengeIssued"] == counters["nonceBurned"] == plan["trialCount"])
    summary = {
        "protocol": PROTOCOL, "version": VERSION, "study": plan["study"],
        "studyRunId": accepted_run_id, "planSha256": plan["planSha256"],
        "targetV3BPlanSha256": plan["v3bCompositionPlanSha256"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "attemptOrdinal": accepted_attempt_ordinal,
        "serverBootId": server_boot_id, "counters": counters,
        "eventChainHead": events.chain_head, "trialChainHead": trial_ledger.chain_head,
        "nonceChainHead": nonce_ledger.chain_head,
        "matrixAckSeen": matrix_ack_seen, "terminationReason": termination_reason,
        "runtimeParameters": {"host": args.host, "port": args.port,
                              "readyTimeoutMs": args.ready_timeout_ms,
                              "sessionTimeoutMs": args.session_timeout_ms,
                              "finalLingerMs": args.final_linger_ms},
        "errors": deduplicated, "valid": valid,
    }
    write_json(args.output_dir / "server-summary.json", summary)
    print(json.dumps({"event": "V3B0_CLOCK_SERVER_COMPLETE", "summary": summary}, sort_keys=True))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
