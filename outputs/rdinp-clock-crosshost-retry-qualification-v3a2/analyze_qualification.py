#!/usr/bin/env python3
from __future__ import print_function

import argparse
import collections
import hashlib
import json
import pathlib
import statistics
import sys


ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "common"))

from hash_ledger import read_and_verify
from plan import expected_probe_key_multisets, load_plan


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def parse_meta(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            result[key] = value
    return result


def identity(record):
    return (record.get("studyRunId"), record.get("trialId"), record.get("probeId"),
            record.get("sequence"), record.get("attempt"))


def counter_by_identity(records):
    return collections.Counter(identity(item) for item in records)


def map_unique(records, errors, label):
    result = {}
    for record in records:
        key = identity(record)
        if key in result:
            errors.append("duplicate-%s:%s" % (label, repr(key)))
        result[key] = record
    return result


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=pathlib.Path, required=True)
    parser.add_argument("--client-data", type=pathlib.Path, required=True,
                        help="Windows data directory containing client/ and client-run.meta")
    parser.add_argument("--host-data", type=pathlib.Path, required=True,
                        help="Ubuntu data directory containing server/, relay/ and host-run.meta")
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--require-cross-host", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("refusing to overwrite qualification analysis")
    plan = load_plan(args.plan)
    errors = []

    client_summary = read_json(args.client_data / "client" / "client-summary.json")
    server_summary = read_json(args.host_data / "server" / "server-summary.json")
    relay_summary = read_json(args.host_data / "relay" / "relay-summary.json")
    client_meta = parse_meta(args.client_data / "client-run.meta")
    host_meta = parse_meta(args.host_data / "host-run.meta")
    client_context = parse_meta(args.client_data / "client-context.txt")
    host_context = parse_meta(args.host_data / "host-context.txt")

    ledger_specs = [
        ("client-events", args.client_data / "client" / "client-events.jsonl"),
        ("client-trials", args.client_data / "client" / "client-trials.jsonl"),
        ("server-events", args.host_data / "server" / "server-events.jsonl"),
        ("server-trials", args.host_data / "server" / "server-trials.jsonl"),
        ("relay", args.host_data / "relay" / "relay-ledger.jsonl"),
    ]
    ledgers = {}
    ledger_heads = {}
    for name, path in ledger_specs:
        records, ledger_errors, head = read_and_verify(path)
        ledgers[name] = records
        ledger_heads[name] = head
        for item in ledger_errors:
            errors.append("ledger-%s:%s" % (name, item))

    client_trials = ledgers["client-trials"]
    server_trials = ledgers["server-trials"]
    if len(client_trials) != len(plan["trials"]):
        errors.append("client-trial-count")
    if len(server_trials) != len(plan["trials"]):
        errors.append("server-trial-count")
    client_by_id = dict((item.get("trialId"), item) for item in client_trials)
    server_by_id = dict((item.get("trialId"), item) for item in server_trials)
    if len(client_by_id) != len(client_trials):
        errors.append("duplicate-client-trial-id")
    if len(server_by_id) != len(server_trials):
        errors.append("duplicate-server-trial-id")

    client_events = ledgers["client-events"]
    server_events = ledgers["server-events"]
    relay_events = ledgers["relay"]
    client_sends = [item for item in client_events if item.get("event") == "CLIENT_PROBE_SEND"]
    client_responses = [item for item in client_events if item.get("event") == "CLIENT_PROBE_RESPONSE"]
    server_receives = [item for item in server_events
                       if item.get("event") == "SERVER_RECEIVE" and
                       item.get("messageType") == "CLOCK_PROBE_REQUEST"]
    server_responses = [item for item in server_events if item.get("event") == "SERVER_RESPONSE"]
    relay_requests = [item for item in relay_events if item.get("event") == "RELAY_REQUEST_DECISION"]
    relay_responses = [item for item in relay_events if item.get("event") == "RELAY_RESPONSE_DECISION"]

    client_send_map = map_unique(client_sends, errors, "client-send")
    client_response_map = map_unique(client_responses, errors, "client-response")
    server_receive_map = map_unique(server_receives, errors, "server-receive")
    server_response_map = map_unique(server_responses, errors, "server-response")
    relay_request_map = map_unique(relay_requests, errors, "relay-request")
    relay_response_map = map_unique(relay_responses, errors, "relay-response")

    gates = {
        "planIdentity": 0, "ledgerIntegrity": 0, "endpointSummaries": 0,
        "packageSourceIdentity": 0, "runAttemptIdentity": 0,
        "crossHostEnvironment": 0,
        "trialsValid": 0, "terminalSemantic": 0, "exactAttempt": 0,
        "exactFaultActivation": 0, "exactIdentityMultisets": 0,
        "crossLayerPayloadContinuity": 0, "deadline": 0,
        "worstLegalAttemptNine": 0, "failClosed": 0,
    }
    if (client_summary.get("planSha256") == server_summary.get("planSha256") ==
            relay_summary.get("planSha256") == plan["planSha256"]):
        gates["planIdentity"] = 1
    else:
        errors.append("plan-identity")
    expected_heads = {
        "client-events": client_summary.get("eventChainHead"),
        "client-trials": client_summary.get("trialChainHead"),
        "server-events": server_summary.get("eventChainHead"),
        "server-trials": server_summary.get("trialChainHead"),
        "relay": relay_summary.get("ledgerChainHead"),
    }
    ledger_ok = all(ledger_heads[name] == expected_heads[name] for name in expected_heads)
    if ledger_ok and not any(item.startswith("ledger-") for item in errors):
        gates["ledgerIntegrity"] = 5
    else:
        errors.append("ledger-chain-head")
    run_id = client_summary.get("studyRunId")
    endpoint_ok = bool(
        client_summary.get("valid") and server_summary.get("valid") and relay_summary.get("valid") and
        client_meta.get("clientExitCode") == "0" and
        host_meta.get("serverExitCode") == "0" and host_meta.get("relayExitCode") == "0" and
        run_id and run_id == server_summary.get("studyRunId") == relay_summary.get("studyRunId"))
    if endpoint_ok:
        gates["endpointSummaries"] = 3
    else:
        errors.append("endpoint-summaries")
    manifest_path = ROOT / "study-manifest.json"
    manifest_sha256 = sha256_file(manifest_path) if manifest_path.is_file() else None
    source_identity_ok = bool(
        manifest_sha256 and
        client_meta.get("packageManifestSha256") == manifest_sha256 and
        host_meta.get("packageManifestSha256") == manifest_sha256)
    if source_identity_ok:
        gates["packageSourceIdentity"] = 1
    else:
        errors.append("package-source-identity")
    try:
        client_attempt_ordinal = int(client_meta.get("attemptOrdinal"))
        host_attempt_ordinal = int(host_meta.get("attemptOrdinal"))
    except (TypeError, ValueError):
        client_attempt_ordinal = None
        host_attempt_ordinal = None
    attempt_identity_ok = bool(
        client_attempt_ordinal == host_attempt_ordinal and
        client_attempt_ordinal is not None and
        1 <= client_attempt_ordinal <= plan["maximumFreshRunAttempts"])
    if attempt_identity_ok:
        gates["runAttemptIdentity"] = 1
    else:
        errors.append("run-attempt-identity")
    cross_host_environment_verified = bool(
        client_context.get("osFamily") == "Windows" and
        host_context.get("osFamily") == "Linux" and
        client_context.get("machineIdSha256") and
        host_context.get("machineIdSha256") and
        client_context.get("machineIdSha256") != "UNAVAILABLE" and
        host_context.get("machineIdSha256") != "UNAVAILABLE" and
        client_context.get("machineIdSha256") != host_context.get("machineIdSha256"))
    if cross_host_environment_verified:
        gates["crossHostEnvironment"] = 1
    elif args.require_cross_host:
        errors.append("cross-host-environment")
    client_runtime = client_summary.get("runtimeParameters", {})
    server_runtime = server_summary.get("runtimeParameters", {})
    relay_runtime = relay_summary.get("runtimeParameters", {})
    runtime_ok = bool(
        client_runtime.get("port") == plan["externalUdpPort"] and
        client_runtime.get("attemptTimeoutMs") == plan["attemptTimeoutMs"] and
        client_runtime.get("trialDeadlineMs") == plan["trialDeadlineMs"] and
        client_runtime.get("matrixDeadlineMs") == plan["matrixDeadlineMs"] and
        client_runtime.get("spacingMs") == plan["interSampleSpacingMs"] and
        server_runtime.get("port") == plan["backendUdpPort"] and
        server_runtime.get("readyTimeoutMs") == plan["serverReadyTimeoutMs"] and
        server_runtime.get("sessionTimeoutMs") == plan["hostSessionTimeoutMs"] and
        server_runtime.get("finalLingerMs") == plan["serverFinalLingerMs"] and
        relay_runtime.get("listenPort") == plan["externalUdpPort"] and
        relay_runtime.get("serverPort") == plan["backendUdpPort"] and
        relay_runtime.get("readyTimeoutMs") == plan["serverReadyTimeoutMs"] and
        relay_runtime.get("sessionTimeoutMs") == plan["hostSessionTimeoutMs"] and
        relay_runtime.get("finalLingerMs") == plan["relayFinalLingerMs"])
    if runtime_ok:
        gates["runtimeParameters"] = 1
    else:
        gates["runtimeParameters"] = 0
        errors.append("runtime-parameters")

    terminal_distribution = collections.Counter()
    target_attempt_distribution = collections.Counter()
    invalid_trials = []
    elapsed_values = []
    for trial_plan in plan["trials"]:
        trial_id = trial_plan["trialId"]
        trial_errors = []
        client = client_by_id.get(trial_id)
        server = server_by_id.get(trial_id)
        expected_probe_id = "%s:%s" % (run_id, trial_id)
        expected_multisets = expected_probe_key_multisets(
            trial_plan, run_id, expected_probe_id)
        expected_client_sequences = list(
            range(1, trial_plan["expectedCompletedSequences"] + 1))
        expected_server_sequences = sorted(
            set(key[3] for key in expected_multisets["serverReceive"]))
        if client is None or server is None:
            trial_errors.append("missing-trial-record")
        else:
            terminal_distribution[client.get("terminal")] += 1
            target_attempt_distribution[str(client.get("successfulTargetAttempt"))] += 1
            semantic_ok = bool(
                client.get("terminal") == server.get("terminal") == trial_plan["expectedTerminal"] and
                client.get("studyRunId") == server.get("studyRunId") == run_id and
                client.get("probeId") == server.get("probeId") == expected_probe_id and
                client.get("successfulTargetAttempt") ==
                server.get("successfulTargetAttempt") == trial_plan["expectedSuccessfulAttempt"] and
                client.get("completedSequences") ==
                server.get("clientReportedCompletedSequences") == expected_client_sequences and
                server.get("observedRequestSequences") == expected_server_sequences and
                client.get("finishAccepted") and server.get("accepted"))
            if semantic_ok:
                gates["terminalSemantic"] += 1
            else:
                trial_errors.append("terminal-semantic")
            attempt_ok = bool(
                client.get("clientProbeSends") == trial_plan["expectedClientProbeSends"] and
                client.get("successfulTargetAttempt") == trial_plan["expectedSuccessfulAttempt"])
            if attempt_ok:
                gates["exactAttempt"] += 1
            else:
                trial_errors.append("attempt")
            try:
                trial_elapsed_ns = int(client.get("trialElapsedNs"))
            except (TypeError, ValueError):
                trial_elapsed_ns = -1
            if trial_elapsed_ns >= 0:
                elapsed_values.append(trial_elapsed_ns)
            deadline_ok = bool(
                client.get("terminalBeforeDeadline") and
                client.get("finishBeforeDeadline") and
                client.get("elapsedWithinDeadline") and
                0 <= trial_elapsed_ns <= plan["trialDeadlineMs"] * 1000000)
            if deadline_ok:
                gates["deadline"] += 1
            else:
                trial_errors.append("deadline")

        trial_client_sends = [item for item in client_sends if item.get("trialId") == trial_id]
        trial_client_responses = [item for item in client_responses if item.get("trialId") == trial_id]
        trial_server_receives = [item for item in server_receives if item.get("trialId") == trial_id]
        trial_server_responses = [item for item in server_responses if item.get("trialId") == trial_id]
        trial_relay_requests = [item for item in relay_requests if item.get("trialId") == trial_id]
        trial_relay_responses = [item for item in relay_responses if item.get("trialId") == trial_id]
        actual_multisets = {
            "clientSend": counter_by_identity(trial_client_sends),
            "relayRequest": counter_by_identity(trial_relay_requests),
            "serverReceive": counter_by_identity(trial_server_receives),
            "serverResponse": counter_by_identity(trial_server_responses),
            "relayResponse": counter_by_identity(trial_relay_responses),
            "clientResponse": counter_by_identity(trial_client_responses),
        }
        exact_multisets_ok = all(
            actual_multisets[name] == expected_multisets[name]
            for name in expected_multisets)
        if exact_multisets_ok:
            gates["exactIdentityMultisets"] += 1
        else:
            trial_errors.append("exact-identity-multisets")
        request_drops = [item for item in trial_relay_requests if item.get("decision") == "DROP"]
        response_drops = [item for item in trial_relay_responses if item.get("decision") == "DROP"]
        decisions_ok = True
        for item in trial_relay_requests:
            key = identity(item)
            expected_decision = (
                "DROP" if key[3] == trial_plan["targetSequence"] and
                key[4] in trial_plan["requestDropAttempts"] else "FORWARD")
            if item.get("decision") not in ("DROP", "FORWARD") or item.get("decision") != expected_decision:
                decisions_ok = False
        for item in trial_relay_responses:
            key = identity(item)
            expected_decision = (
                "DROP" if key[3] == trial_plan["targetSequence"] and
                key[4] in trial_plan["responseDropAttempts"] else "FORWARD")
            if item.get("decision") not in ("DROP", "FORWARD") or item.get("decision") != expected_decision:
                decisions_ok = False
        fault_ok = bool(
            len(trial_client_sends) == trial_plan["expectedClientProbeSends"] and
            len(trial_relay_requests) == trial_plan["expectedClientProbeSends"] and
            len(request_drops) == trial_plan["expectedRequestDrops"] and
            len(trial_server_receives) == trial_plan["expectedForwardedRequests"] and
            len(trial_server_responses) == trial_plan["expectedServerResponses"] and
            len(trial_relay_responses) == trial_plan["expectedServerResponses"] and
            len(response_drops) == trial_plan["expectedResponseDrops"] and
            len(trial_client_responses) == trial_plan["expectedDeliveredResponses"])
        target_req_drop_attempts = sorted(
            item.get("attempt") for item in request_drops
            if item.get("sequence") == trial_plan["targetSequence"])
        target_resp_drop_attempts = sorted(
            item.get("attempt") for item in response_drops
            if item.get("sequence") == trial_plan["targetSequence"])
        fault_ok = bool(
            fault_ok and decisions_ok and exact_multisets_ok and
            target_req_drop_attempts == trial_plan["requestDropAttempts"] and
            target_resp_drop_attempts == trial_plan["responseDropAttempts"])
        if fault_ok:
            gates["exactFaultActivation"] += 1
        else:
            trial_errors.append("fault-activation")

        identity_ok = True
        for key, client_event in [(identity(item), item) for item in trial_client_sends]:
            relay_event = relay_request_map.get(key)
            if relay_event is None or relay_event.get("payloadSha256") != client_event.get("payloadSha256"):
                identity_ok = False
                continue
            if relay_event.get("decision") == "DROP":
                if key in server_receive_map:
                    identity_ok = False
            else:
                server_event = server_receive_map.get(key)
                if server_event is None or server_event.get("payloadSha256") != client_event.get("payloadSha256"):
                    identity_ok = False
        for key, server_event in [(identity(item), item) for item in trial_server_responses]:
            server_receive_event = server_receive_map.get(key)
            if (server_receive_event is None or
                    server_event.get("requestPayloadSha256") !=
                    server_receive_event.get("payloadSha256")):
                identity_ok = False
            relay_event = relay_response_map.get(key)
            if relay_event is None or relay_event.get("payloadSha256") != server_event.get("payloadSha256"):
                identity_ok = False
                continue
            if relay_event.get("decision") == "DROP":
                if key in client_response_map:
                    identity_ok = False
            else:
                client_event = client_response_map.get(key)
                if client_event is None or client_event.get("payloadSha256") != server_event.get("payloadSha256"):
                    identity_ok = False
        for key, server_receive_event in [(identity(item), item) for item in trial_server_receives]:
            server_response_event = server_response_map.get(key)
            if (server_response_event is None or
                    server_response_event.get("requestPayloadSha256") !=
                    server_receive_event.get("payloadSha256")):
                identity_ok = False
        if identity_ok:
            gates["crossLayerPayloadContinuity"] += 1
        else:
            trial_errors.append("cross-layer-payload-continuity")
        if (client is not None and server is not None and client.get("conformanceValid") and
                server.get("accepted") and not trial_errors):
            gates["trialsValid"] += 1
        if trial_plan["scenario"] == "B2_COMPOSED_WORST" and not trial_errors:
            if client.get("successfulTargetAttempt") == 9:
                gates["worstLegalAttemptNine"] += 1
        if trial_plan["scenario"] in ("REQUEST_EXHAUST_9", "RESPONSE_EXHAUST_9") and not trial_errors:
            if client.get("terminal") == "ASSUMPTION_BOUND_EXCEEDED":
                gates["failClosed"] += 1
        if trial_errors:
            invalid_trials.append({"trialId": trial_id, "errors": sorted(set(trial_errors))})
            for item in sorted(set(trial_errors)):
                errors.append("%s:%s" % (trial_id, item))

    expected_gates = {
        "planIdentity": 1, "ledgerIntegrity": 5, "endpointSummaries": 3,
        "packageSourceIdentity": 1,
        "runAttemptIdentity": 1,
        "runtimeParameters": 1,
        "trialsValid": plan["trialCount"],
        "terminalSemantic": plan["trialCount"],
        "exactAttempt": plan["trialCount"],
        "exactFaultActivation": plan["trialCount"],
        "exactIdentityMultisets": plan["trialCount"],
        "crossLayerPayloadContinuity": plan["trialCount"],
        "deadline": plan["trialCount"],
        "worstLegalAttemptNine": 3, "failClosed": 6,
    }
    if args.require_cross_host:
        expected_gates["crossHostEnvironment"] = 1
    for name, expected in expected_gates.items():
        if gates.get(name) != expected:
            errors.append("gate:%s:%s!=%s" % (name, gates.get(name), expected))
    if terminal_distribution != collections.Counter({
            "ROUND_TRIP_BOUND_SATISFIED": 18,
            "ASSUMPTION_BOUND_EXCEEDED": 6}):
        errors.append("terminal-distribution")

    deduplicated = []
    for item in errors:
        if item not in deduplicated:
            deduplicated.append(item)
    probe_request_bytes = sum(int(item.get("payloadBytes", 0)) for item in client_sends)
    probe_response_bytes = sum(int(item.get("payloadBytes", 0)) for item in client_responses)
    analysis_valid = not deduplicated
    instrument_fidelity = bool(
        gates["exactFaultActivation"] == plan["trialCount"] and
        gates["exactIdentityMultisets"] == plan["trialCount"] and
        gates["crossLayerPayloadContinuity"] == plan["trialCount"])
    infrastructure_eligible = bool(
        gates["planIdentity"] == 1 and gates["ledgerIntegrity"] == 5 and
        gates["endpointSummaries"] == 3 and
        gates["packageSourceIdentity"] == 1 and
        gates["runAttemptIdentity"] == 1 and
        gates["runtimeParameters"] == 1 and
        (cross_host_environment_verified or not args.require_cross_host))
    protocol_behavior_conformance = bool(
        gates["terminalSemantic"] == plan["trialCount"] and
        gates["exactAttempt"] == plan["trialCount"] and
        gates["deadline"] == plan["trialCount"] and
        gates["worstLegalAttemptNine"] == 3 and gates["failClosed"] == 6)
    if analysis_valid:
        run_classification = "ELIGIBLE_CONFIRMATORY_RUN"
    elif not instrument_fidelity:
        run_classification = "INVALID_CONFIRMATORY_RUN_INSTRUMENT_FIDELITY"
    elif not infrastructure_eligible:
        run_classification = "INVALID_CONFIRMATORY_RUN_INFRASTRUCTURE"
    else:
        run_classification = "PROTOCOL_BEHAVIOR_NONCONFORMANT"
    result = {
        "study": plan["study"], "version": plan["version"],
        "evidenceClass": plan["evidenceClass"], "planSha256": plan["planSha256"],
        "studyRunId": client_summary.get("studyRunId"),
        "attemptOrdinal": client_attempt_ordinal,
        "expectedTrials": plan["trialCount"], "observedClientTrials": len(client_trials),
        "observedServerTrials": len(server_trials), "gates": gates,
        "terminalDistribution": dict(sorted(terminal_distribution.items())),
        "targetSuccessfulAttemptDistribution": dict(sorted(target_attempt_distribution.items())),
        "maximumTrialElapsedMs": (max(elapsed_values) / 1000000.0 if elapsed_values else None),
        "medianTrialElapsedMs": (statistics.median(elapsed_values) / 1000000.0
                                 if elapsed_values else None),
        "probeRequestUdpPayloadBytesFromClient": probe_request_bytes,
        "probeResponseUdpPayloadBytesDeliveredToClient": probe_response_bytes,
        "relayCounters": relay_summary.get("counters"),
        "pcapCaptured": None,
        "invalidTrials": invalid_trials, "errors": deduplicated,
        "analysisValid": analysis_valid,
        "runClassification": run_classification,
        "infrastructureEligible": infrastructure_eligible,
        "instrumentFidelity": instrument_fidelity,
        "protocolBehaviorConformance": protocol_behavior_conformance,
        "protocolConformance": protocol_behavior_conformance,
        "crossHostEnvironmentVerified": cross_host_environment_verified,
        "applicationRelayRetryQualification": bool(
            protocol_behavior_conformance and cross_host_environment_verified and
            infrastructure_eligible and instrument_fidelity),
        "maximumFreshRunAttempts": plan["maximumFreshRunAttempts"],
        "runSelectionRule": plan["runSelectionRule"],
        "networkLossQualification": False,
        "kernelLossQualification": False,
        "formalClockQualification": False,
        "qualificationBoundary": (
            "Deterministic user-space application-relay retry conformance only; "
            "generic network-loss, clock and kernel-loss qualification remain separate."),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if analysis_valid else 1


if __name__ == "__main__":
    sys.exit(main())
