#!/usr/bin/env python3
"""Strict evidence validator for the RDINP V3-B0 clock qualification.

The validator intentionally treats endpoint summaries as indexes, not proof.
It replays the frozen plan against six hash ledgers, candidate certificates,
all 75 sample transcripts, all 12 lifecycle observations and the external
classic-PCAP capture.  A successful result qualifies an unchanged build tuple;
the three qualification-run certificates remain non-formal candidates.
"""

from __future__ import print_function

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "common"))

from clock_math import (CANDIDATE_TYPE, ZERO_HASH, build_certificate,
                        evaluate_lifecycle, sha256_document,
                        wall_step_residual_ns)
from hash_ledger import read_and_verify
from lifecycle_model import run_model_matrix
from pcap_evidence import parse_pcap, parse_tcpdump_log
from plan import (PROTOCOL, VERSION, expected_probe_multisets, load_plan,
                  trial_by_id)


HEX64 = re.compile(r"^[0-9a-f]{64}$")
CLAIM_BOUNDARY = (
    "CONDITIONAL_CROSS_HOST_CLOCK_IMPLEMENTATION_QUALIFICATION_"
    "NOT_UTC_AUTHENTICATION_OR_KERNEL_LOSS"
)


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path, errors, label):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"),
                           parse_constant=reject_nonfinite)
    except (IOError, OSError, ValueError) as exc:
        errors.append("%s-read:%s" % (label, exc))
        return {}
    if not isinstance(value, dict):
        errors.append(label + "-not-object")
        return {}
    return value


def parse_meta(path, errors, label):
    result = {}
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (IOError, OSError) as exc:
        errors.append("%s-read:%s" % (label, exc))
        return result
    for line in lines:
        name, separator, value = line.partition("=")
        if separator and name:
            if name in result:
                errors.append("%s-duplicate:%s" % (label, name))
            result[name] = value.strip()
    return result


def identity(record):
    return (record.get("studyRunId"), record.get("trialId"),
            record.get("probeId"), record.get("sequence"),
            record.get("attempt"))


def counter_by_identity(records):
    return collections.Counter(identity(record) for record in records)


def map_unique(records, errors, label):
    result = {}
    for record in records:
        key = identity(record)
        if key in result:
            errors.append("duplicate-%s:%s" % (label, repr(key)))
        result[key] = record
    return result


def unique(values):
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def is_nonzero_digest(value):
    return bool(isinstance(value, str) and HEX64.match(value) and
                value != ZERO_HASH)


def safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _manifest_gate(path, errors, label):
    gate = read_json(path, errors, label)
    return bool(gate.get("valid") is True and gate.get("errors") == [] and
                isinstance(gate.get("checked"), int) and
                gate.get("checked") > 0)


def validate_manifest(root, plan, errors):
    """Validate the manifest content and return its exact file digest."""

    path = root / "study-manifest.json"
    manifest = read_json(path, errors, "study-manifest")
    if not manifest:
        return None, False
    binding_names = (
        ("protocol", "protocol"),
        ("version", "version"),
        ("qualificationPlanSha256", "planSha256"),
        ("v3bCompositionPlanSha256", "v3bCompositionPlanSha256"),
        ("issuerBuildSha256", "issuerBuildSha256"),
        ("verifierBuildSha256", "verifierBuildSha256"),
        ("instrumentBuildSha256", "instrumentBuildSha256"),
    )
    valid = True
    for manifest_name, plan_name in binding_names:
        if manifest.get(manifest_name) != plan.get(plan_name):
            errors.append("manifest-binding:" + manifest_name)
            valid = False
    if (manifest.get("formalNetworkQualificationRunAuthorized") is not True or
            manifest.get("v3bCompositionRunAuthorized") is not False or
            manifest.get("qualificationCertificateEmission") !=
            "CANDIDATE_ONLY"):
        errors.append("manifest-authorization-boundary")
        valid = False
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        errors.append("manifest-files")
        valid = False
        entries = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict):
            errors.append("manifest-entry-not-object")
            valid = False
            continue
        relative = entry.get("path")
        if (not isinstance(relative, str) or not relative or
                relative in seen or "\\" in relative):
            errors.append("manifest-path:%s" % relative)
            valid = False
            continue
        parts = Path(relative).parts
        if Path(relative).is_absolute() or ".." in parts:
            errors.append("manifest-path-escape:" + relative)
            valid = False
            continue
        seen.add(relative)
        source = root / relative
        if not source.is_file():
            errors.append("manifest-missing:" + relative)
            valid = False
            continue
        if source.stat().st_size != entry.get("bytes"):
            errors.append("manifest-bytes:" + relative)
            valid = False
        if sha256_file(source) != entry.get("sha256"):
            errors.append("manifest-sha256:" + relative)
            valid = False
    try:
        digest = sha256_file(path)
    except (IOError, OSError):
        digest = None
        valid = False
    return digest, valid


def _read_ledgers(client_data, host_data, errors):
    specs = [
        ("client-events", client_data / "client" / "client-events.jsonl"),
        ("client-trials", client_data / "client" / "client-trials.jsonl"),
        ("server-events", host_data / "server" / "server-events.jsonl"),
        ("server-trials", host_data / "server" / "server-trials.jsonl"),
        ("server-nonces", host_data / "server" / "nonce-ledger.jsonl"),
        ("relay", host_data / "relay" / "relay-ledger.jsonl"),
    ]
    ledgers = {}
    heads = {}
    valid_count = 0
    for name, path in specs:
        if not path.is_file():
            errors.append("ledger-%s:missing" % name)
            ledgers[name] = []
            heads[name] = None
            continue
        try:
            records, ledger_errors, head = read_and_verify(path)
        except (IOError, OSError, ValueError) as exc:
            errors.append("ledger-%s:read:%s" % (name, exc))
            records, ledger_errors, head = [], ["read"], None
        ledgers[name] = records
        heads[name] = head
        if ledger_errors:
            for item in ledger_errors:
                errors.append("ledger-%s:%s" % (name, item))
        else:
            valid_count += 1
    return ledgers, heads, valid_count


def _find_evidence_file(host_data, explicit, suffixes, preferred_names):
    if explicit is not None:
        return Path(explicit)
    for relative in preferred_names:
        candidate = host_data / relative
        if candidate.is_file():
            return candidate
    matches = []
    if host_data.is_dir():
        for path in host_data.rglob("*"):
            if path.is_file() and any(
                    path.name.lower().endswith(suffix) for suffix in suffixes):
                matches.append(path)
    return sorted(matches)[0] if len(matches) == 1 else None


def _candidate_is_exact(certificate, trial_record, server_record, plan,
                        run_id, errors, trial_id):
    prefix = trial_id + ":"
    if not isinstance(certificate, dict):
        errors.append(prefix + "candidate-not-object")
        return False
    candidate_sha = trial_record.get("candidateCertificateSha256")
    if (not is_nonzero_digest(candidate_sha) or
            sha256_document(certificate) != candidate_sha or
            server_record.get("candidateCertificateSha256") != candidate_sha or
            server_record.get("candidateCertificate") != certificate):
        errors.append(prefix + "candidate-digest-or-copy")
        return False
    candidate_contract = bool(
        certificate.get("formalQualification") is False and
        certificate.get("qualificationCandidate") is True and
        certificate.get("certificateType") == CANDIDATE_TYPE and
        certificate.get("qualificationReportSha256") == ZERO_HASH and
        certificate.get("studyRunId") == run_id and
        certificate.get("trialId") == trial_id and
        certificate.get("profileId") == plan["profile"]["profileId"] and
        certificate.get("qualificationPlanSha256") == plan["planSha256"] and
        certificate.get("planSha256") == plan["v3bCompositionPlanSha256"] and
        certificate.get("issuerBuildSha256") == plan["issuerBuildSha256"] and
        certificate.get("verifierBuildSha256") == plan["verifierBuildSha256"] and
        certificate.get("sampleCount") == 25 and
        certificate.get("wallClockStepDetected") is False)
    if not candidate_contract:
        errors.append(prefix + "candidate-contract")
        return False

    samples = trial_record.get("samples")
    if not isinstance(samples, list) or len(samples) != 25:
        errors.append(prefix + "samples")
        return False
    issuance_names = (
        "certificateId", "studyRunId", "trialId", "challengeRequestId",
        "challengeNonce", "clientId", "serverId", "clientBootId",
        "serverBootId", "issuedClientWallNs", "issuedClientMonotonicNs",
        "issuedServerWallNs", "issuedServerMonotonicNs",
    )
    try:
        issuance = dict((name, certificate[name]) for name in issuance_names)
        rebuilt = build_certificate(
            samples, issuance, plan, certificate["evidenceSha256"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        errors.append(prefix + "candidate-rebuild:" + str(exc))
        return False
    if rebuilt != certificate:
        errors.append(prefix + "candidate-rebuild-mismatch")
        return False
    evidence_document = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "studyRunId": run_id,
        "trialId": trial_id,
        "qualificationPlanSha256": plan["planSha256"],
        "targetV3BPlanSha256": plan["v3bCompositionPlanSha256"],
        "challengeRequestId": certificate["challengeRequestId"],
        "challengeNonce": certificate["challengeNonce"],
        "clientId": certificate["clientId"],
        "serverId": certificate["serverId"],
        "clientBootId": certificate["clientBootId"],
        "serverBootId": certificate["serverBootId"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "samples": samples,
        "issuedClientWallNs": int(certificate["issuedClientWallNs"]),
        "issuedClientMonotonicNs": int(certificate["issuedClientMonotonicNs"]),
        "issuedServerWallNs": int(certificate["issuedServerWallNs"]),
        "issuedServerMonotonicNs": int(certificate["issuedServerMonotonicNs"]),
    }
    if (sha256_document(evidence_document) != certificate["evidenceSha256"] or
            server_record.get("evidenceSha256") != certificate["evidenceSha256"]):
        errors.append(prefix + "evidence-digest")
        return False
    return True


def _validate_lifecycle(certificate, client_record, server_record, trial_plan,
                        plan, errors):
    trial_id = trial_plan["trialId"]
    client_items = client_record.get("lifecycleObservations")
    server_items = server_record.get("lifecycleObservations")
    if not isinstance(client_items, list) or not isinstance(server_items, list):
        errors.append(trial_id + ":lifecycle-shape")
        return 0
    if (len(client_items) != len(trial_plan["observations"]) or
            len(server_items) != len(trial_plan["observations"])):
        errors.append(trial_id + ":lifecycle-count")
        return 0
    valid = 0
    for index, expected in enumerate(trial_plan["observations"]):
        client_item = client_items[index]
        server_item = server_items[index]
        decision = client_item.get("decision", {})
        server_decision = server_item.get("decision", {})
        response = server_item.get("response", {})
        observation_ok = bool(
            client_item.get("name") == expected["name"] and
            client_item.get("targetAgeMs") == expected["targetAgeMs"] and
            client_item.get("matchesFrozenOracle") is True and
            response.get("observation") == expected["name"] and
            response.get("accepted") is True and
            decision == server_decision == response.get("decision") and
            decision.get("temporalValid") ==
                expected["expectedTemporalValid"] and
            decision.get("profileAdmissibleIfQualified") ==
                expected["expectedProfileAdmissibleIfQualified"])
        if expected["expectedPrimaryReason"] != "ACCEPT":
            reason = expected["expectedPrimaryReason"]
            observation_ok = bool(
                observation_ok and
                (reason in decision.get("temporalReasons", []) or
                 reason in decision.get("admissionReasons", [])))
        try:
            context = {
                "studyRunId": certificate["studyRunId"],
                "trialId": certificate["trialId"],
                "planSha256": certificate["planSha256"],
                "qualificationPlanSha256":
                    certificate["qualificationPlanSha256"],
                "challengeNonce": certificate["challengeNonce"],
                "clientId": certificate["clientId"],
                "serverId": certificate["serverId"],
                "clientBootId": certificate["clientBootId"],
                "serverBootId": certificate["serverBootId"],
                "issuerBuildSha256": certificate["issuerBuildSha256"],
                "verifierBuildSha256": certificate["verifierBuildSha256"],
                "evidenceSha256": certificate["evidenceSha256"],
                "clientNowWallNs": int(client_item["clientNowWallNs"]),
                "clientNowMonotonicNs":
                    int(client_item["clientNowMonotonicNs"]),
                "serverNowWallNs": int(client_item["serverNowWallNs"]),
                "serverNowMonotonicNs":
                    int(client_item["serverNowMonotonicNs"]),
            }
            recomputed = evaluate_lifecycle(
                certificate, context, plan, allow_candidate=True)
            if recomputed != decision:
                observation_ok = False
        except (KeyError, TypeError, ValueError, OverflowError):
            observation_ok = False
        if observation_ok:
            valid += 1
        else:
            errors.append("%s:lifecycle:%s" %
                          (trial_id, expected["name"]))
    return valid


def analyze_evidence(plan, client_data, host_data, package_root,
                     pcap_path=None, tcpdump_log_path=None,
                     require_cross_host=True):
    errors = []
    client_data = Path(client_data)
    host_data = Path(host_data)
    package_root = Path(package_root)
    trial_plans = trial_by_id(plan)

    client_summary = read_json(
        client_data / "client" / "client-summary.json", errors,
        "client-summary")
    server_summary = read_json(
        host_data / "server" / "server-summary.json", errors,
        "server-summary")
    relay_summary = read_json(
        host_data / "relay" / "relay-summary.json", errors,
        "relay-summary")
    client_meta = parse_meta(
        client_data / "client-run.meta", errors, "client-meta")
    host_meta = parse_meta(
        host_data / "host-run.meta", errors, "host-meta")
    client_context = parse_meta(
        client_data / "client-context.txt", errors, "client-context")
    host_context = parse_meta(
        host_data / "host-context.txt", errors, "host-context")

    gates = {
        "planIdentity": 0,
        "buildIdentity": 0,
        "manifestIntegrity": 0,
        "runAttemptIdentity": 0,
        "crossHostContext": 0,
        "endpointSummaries": 0,
        "runtimeParameters": 0,
        "ledgerIntegrity": 0,
        "nonceFreshness": 0,
        "candidateCertificates": 0,
        "samples": 0,
        "wallMonotonicContinuity": 0,
        "lifecycleObservations": 0,
        "modelMatrix": 0,
        "exactProbeAccounting": 0,
        "exactIdentityMultisets": 0,
        "payloadContinuity": 0,
        "deadlines": 0,
        "pcapIntegrity": 0,
    }

    run_id = client_summary.get("studyRunId")
    plan_identity = bool(
        run_id and run_id == server_summary.get("studyRunId") ==
            relay_summary.get("studyRunId") and
        client_summary.get("planSha256") ==
            server_summary.get("planSha256") ==
            relay_summary.get("planSha256") == plan["planSha256"] and
        client_summary.get("targetV3BPlanSha256") ==
            server_summary.get("targetV3BPlanSha256") ==
            plan["v3bCompositionPlanSha256"])
    if plan_identity:
        gates["planIdentity"] = 1
    else:
        errors.append("plan-or-run-identity")

    manifest_sha, manifest_valid = validate_manifest(
        package_root, plan, errors)
    client_manifest_gate = _manifest_gate(
        client_data / "package-manifest-gate.json", errors,
        "client-manifest-gate")
    host_manifest_gate = _manifest_gate(
        host_data / "package-manifest-gate.json", errors,
        "host-manifest-gate")
    manifest_ok = bool(
        manifest_valid and client_manifest_gate and host_manifest_gate and
        manifest_sha and
        client_meta.get("packageManifestSha256") == manifest_sha and
        host_meta.get("packageManifestSha256") == manifest_sha)
    if manifest_ok:
        gates["manifestIntegrity"] = 1
    else:
        errors.append("manifest-integrity")

    builds_ok = bool(
        client_summary.get("issuerBuildSha256") ==
            server_summary.get("issuerBuildSha256") ==
            plan["issuerBuildSha256"] and
        client_summary.get("verifierBuildSha256") ==
            server_summary.get("verifierBuildSha256") ==
            plan["verifierBuildSha256"] and
        relay_summary.get("instrumentBuildSha256") ==
            plan["instrumentBuildSha256"])
    if builds_ok:
        gates["buildIdentity"] = 1
    else:
        errors.append("build-identity")

    client_ordinal = safe_int(client_meta.get("attemptOrdinal"))
    host_ordinal = safe_int(host_meta.get("attemptOrdinal"))
    attempt_ok = bool(
        client_ordinal is not None and
        client_ordinal == host_ordinal and
        1 <= client_ordinal <= plan["maximumFreshRunAttempts"])
    if attempt_ok:
        gates["runAttemptIdentity"] = 1
    else:
        errors.append("run-attempt-identity")

    client_machine = client_context.get("machineIdSha256")
    host_machine = host_context.get("machineIdSha256")
    context_ok = bool(
        client_context.get("osFamily") == "Windows" and
        host_context.get("osFamily") == "Linux" and
        is_nonzero_digest(client_machine) and
        is_nonzero_digest(host_machine) and
        client_machine != host_machine and
        client_context.get("utc") and host_context.get("utc") and
        isinstance(client_summary.get("clientBootId"), str) and
        client_summary.get("clientBootId") and
        isinstance(server_summary.get("serverBootId"), str) and
        server_summary.get("serverBootId"))
    if host_context.get("bootId") is not None:
        context_ok = bool(
            context_ok and host_context.get("bootId") ==
            server_summary.get("serverBootId"))
    context_client_boot = (client_context.get("clientBootId") or
                           client_context.get("bootId"))
    if context_client_boot is not None:
        context_ok = bool(
            context_ok and context_client_boot ==
            client_summary.get("clientBootId"))
    if context_ok:
        gates["crossHostContext"] = 1
    elif require_cross_host:
        errors.append("cross-host-context")
    else:
        errors.append("cross-host-context-required-for-formal-qualification")

    endpoint_ok = bool(
        client_summary.get("valid") is True and
        server_summary.get("valid") is True and
        relay_summary.get("valid") is True and
        client_summary.get("errors") == [] and
        server_summary.get("errors") == [] and
        relay_summary.get("errors") == [] and
        client_meta.get("clientExitCode") == "0" and
        host_meta.get("serverExitCode") == "0" and
        host_meta.get("relayExitCode") == "0" and
        client_summary.get("matrixAcknowledged") is True and
        server_summary.get("matrixAckSeen") is True and
        relay_summary.get("matrixAckSeen") is True)
    if endpoint_ok:
        gates["endpointSummaries"] = 3
    else:
        errors.append("endpoint-summaries")

    client_runtime = client_summary.get("runtimeParameters", {})
    server_runtime = server_summary.get("runtimeParameters", {})
    relay_runtime = relay_summary.get("runtimeParameters", {})
    runtime_ok = bool(
        client_runtime.get("port") == plan["externalUdpPort"] and
        client_runtime.get("attemptTimeoutMs") == plan["attemptTimeoutMs"] and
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
        errors.append("runtime-parameters")

    ledgers, heads, valid_ledgers = _read_ledgers(
        client_data, host_data, errors)
    expected_heads = {
        "client-events": client_summary.get("eventChainHead"),
        "client-trials": client_summary.get("trialChainHead"),
        "server-events": server_summary.get("eventChainHead"),
        "server-trials": server_summary.get("trialChainHead"),
        "server-nonces": server_summary.get("nonceChainHead"),
        "relay": relay_summary.get("ledgerChainHead"),
    }
    head_ok = all(
        is_nonzero_digest(heads.get(name)) and
        heads.get(name) == expected
        for name, expected in expected_heads.items())
    if valid_ledgers == 6 and head_ok:
        gates["ledgerIntegrity"] = 6
    else:
        errors.append("ledger-chain-heads")

    client_trials = ledgers["client-trials"]
    server_trials = ledgers["server-trials"]
    client_by_id = dict((item.get("trialId"), item)
                        for item in client_trials)
    server_by_id = dict((item.get("trialId"), item)
                        for item in server_trials)
    expected_trial_ids = [item["trialId"] for item in plan["trials"]]
    if ([item.get("trialId") for item in client_trials] !=
            expected_trial_ids or
            [item.get("trialId") for item in server_trials] !=
            expected_trial_ids or
            len(client_by_id) != len(client_trials) or
            len(server_by_id) != len(server_trials)):
        errors.append("trial-ledger-shape")

    client_events = ledgers["client-events"]
    server_events = ledgers["server-events"]
    relay_events = ledgers["relay"]
    client_sends = [item for item in client_events
                    if item.get("event") == "CLIENT_PROBE_SEND"]
    client_responses = [item for item in client_events
                        if item.get("event") == "CLIENT_PROBE_RESPONSE"]
    server_receives = [item for item in server_events
                       if item.get("event") == "SERVER_PROBE_RECEIVE"]
    server_responses = [item for item in server_events
                        if item.get("event") == "SERVER_PROBE_RESPONSE"]
    relay_requests = [item for item in relay_events
                      if item.get("event") == "RELAY_REQUEST_DECISION"]
    relay_responses = [item for item in relay_events
                       if item.get("event") == "RELAY_RESPONSE_DECISION"]

    client_send_map = map_unique(client_sends, errors, "client-send")
    client_response_map = map_unique(
        client_responses, errors, "client-response")
    server_receive_map = map_unique(
        server_receives, errors, "server-receive")
    server_response_map = map_unique(
        server_responses, errors, "server-response")
    relay_request_map = map_unique(
        relay_requests, errors, "relay-request")
    relay_response_map = map_unique(
        relay_responses, errors, "relay-response")

    expected_counts = {
        "clientProbeSends": 85,
        "requestDrops": 6,
        "serverProbeReceives": 79,
        "serverProbeResponses": 79,
        "responseDrops": 4,
        "clientProbeResponses": 75,
    }
    actual_counts = {
        "clientProbeSends": len(client_sends),
        "requestDrops": sum(item.get("decision") == "DROP"
                            for item in relay_requests),
        "serverProbeReceives": len(server_receives),
        "serverProbeResponses": len(server_responses),
        "responseDrops": sum(item.get("decision") == "DROP"
                             for item in relay_responses),
        "clientProbeResponses": len(client_responses),
    }
    relay_counters = relay_summary.get("counters", {})
    server_counters = server_summary.get("counters", {})
    counters_ok = bool(
        actual_counts == expected_counts and
        relay_counters.get("requestIngress") == 85 and
        relay_counters.get("requestDropped") == 6 and
        relay_counters.get("requestForwarded") == 79 and
        relay_counters.get("responseIngress") == 79 and
        relay_counters.get("responseDropped") == 4 and
        relay_counters.get("responseForwarded") == 75 and
        server_counters.get("probeRequestReceived") == 79 and
        server_counters.get("probeResponseSent") == 79 and
        server_counters.get("challengeIssued") == 3 and
        server_counters.get("nonceBurned") == 3 and
        server_counters.get("certificateCandidatesIssued") == 3 and
        server_counters.get("lifecycleEvaluations") == 12 and
        server_counters.get("trialsAccepted") == 3 and
        client_summary.get("observedTrials") == 3 and
        client_summary.get("observedSamples") == 75 and
        client_summary.get("observedLifecycleEvaluations") == 12)
    if counters_ok:
        gates["exactProbeAccounting"] = 1
    else:
        errors.append("exact-probe-accounting")

    exact_streams = dict((name, True) for name in (
        "clientSend", "relayRequest", "serverReceive", "serverResponse",
        "relayResponse", "clientResponse"))
    candidate_count = 0
    sample_count = 0
    wall_monotonic_continuity = 0
    lifecycle_count = 0
    deadline_count = 0
    certificate_ids = set()
    challenge_nonces = set()

    for trial_plan in plan["trials"]:
        trial_id = trial_plan["trialId"]
        client_record = client_by_id.get(trial_id)
        server_record = server_by_id.get(trial_id)
        if client_record is None or server_record is None:
            errors.append(trial_id + ":missing-trial-record")
            continue
        expected = expected_probe_multisets(trial_plan, run_id)
        actual = {
            "clientSend": counter_by_identity(
                [item for item in client_sends
                 if item.get("trialId") == trial_id]),
            "relayRequest": counter_by_identity(
                [item for item in relay_requests
                 if item.get("trialId") == trial_id]),
            "serverReceive": counter_by_identity(
                [item for item in server_receives
                 if item.get("trialId") == trial_id]),
            "serverResponse": counter_by_identity(
                [item for item in server_responses
                 if item.get("trialId") == trial_id]),
            "relayResponse": counter_by_identity(
                [item for item in relay_responses
                 if item.get("trialId") == trial_id]),
            "clientResponse": counter_by_identity(
                [item for item in client_responses
                 if item.get("trialId") == trial_id]),
        }
        for name in exact_streams:
            if actual[name] != expected[name]:
                exact_streams[name] = False
                errors.append("%s:identity-multiset:%s" %
                              (trial_id, name))

        record_ok = bool(
            client_record.get("studyRunId") ==
                server_record.get("studyRunId") == run_id and
            client_record.get("scenario") ==
                server_record.get("scenario") == trial_plan["scenario"] and
            client_record.get("probeId") ==
                server_record.get("probeId") ==
                "%s:%s" % (run_id, trial_id) and
            client_record.get("accepted") is True and
            server_record.get("accepted") is True and
            client_record.get("sampleCount") == trial_plan["sampleTarget"] and
            client_record.get("clientProbeSends") ==
                trial_plan["expectedClientProbeSends"] and
            client_record.get("successfulTargetAttempt") ==
                trial_plan["expectedSuccessfulTargetAttempt"] and
            server_record.get("probeAttemptCount") ==
                trial_plan["expectedServerProbeReceives"] and
            client_record.get("challengeNonce") ==
                server_record.get("challengeNonce") and
            client_record.get("clientBootId") ==
                server_record.get("clientBootId") ==
                client_summary.get("clientBootId") and
            client_record.get("serverBootId") ==
                server_record.get("serverBootId") ==
                server_summary.get("serverBootId"))
        if not record_ok:
            errors.append(trial_id + ":trial-record-contract")

        certificate = client_record.get("candidateCertificate")
        if _candidate_is_exact(certificate, client_record, server_record,
                               plan, run_id, errors, trial_id):
            candidate_path = (client_data / "client" / "candidates" /
                              (trial_id + ".json"))
            candidate_file = read_json(
                candidate_path, errors, "candidate-file:" + trial_id)
            if candidate_file == certificate:
                candidate_count += 1
            else:
                errors.append(trial_id + ":candidate-file-mismatch")
            certificate_ids.add(certificate.get("certificateId"))
            challenge_nonces.add(certificate.get("challengeNonce"))

        samples = client_record.get("samples", [])
        samples_ok = isinstance(samples, list) and len(samples) == 25
        for sequence, sample in enumerate(samples if samples_ok else [], 1):
            try:
                key = (run_id, trial_id, client_record["probeId"],
                       int(sample["sequence"]), int(sample["attempt"]))
                if int(sample["sequence"]) != sequence:
                    samples_ok = False
                send_event = client_send_map[key]
                receive_event = client_response_map[key]
                if (sample["requestPayloadSha256"] !=
                        send_event.get("payloadSha256") or
                        sample["responsePayloadSha256"] !=
                        receive_event.get("payloadSha256")):
                    samples_ok = False
                tolerance = int(
                    plan["profile"]["maximumWallMonotonicDivergenceNs"])
                client_residual = wall_step_residual_ns(
                    sample["clientReceiveWallNs"],
                    sample["clientSendWallNs"],
                    sample["clientReceiveMonotonicNs"],
                    sample["clientSendMonotonicNs"])
                server_residual = wall_step_residual_ns(
                    sample["serverSendWallNs"],
                    sample["serverReceiveWallNs"],
                    sample["serverSendMonotonicNs"],
                    sample["serverReceiveMonotonicNs"])
                if abs(client_residual) <= tolerance:
                    wall_monotonic_continuity += 1
                else:
                    samples_ok = False
                if abs(server_residual) <= tolerance:
                    wall_monotonic_continuity += 1
                else:
                    samples_ok = False
            except (KeyError, TypeError, ValueError, OverflowError):
                samples_ok = False
        if samples_ok:
            sample_count += len(samples)
        else:
            errors.append(trial_id + ":sample-transcript")

        if isinstance(certificate, dict):
            lifecycle_count += _validate_lifecycle(
                certificate, client_record, server_record, trial_plan,
                plan, errors)

        elapsed = safe_int(client_record.get("trialElapsedNs"))
        if (elapsed is not None and 0 <= elapsed <=
                plan["perCertificateDeadlineMs"] * 1000000):
            deadline_count += 1
        else:
            errors.append(trial_id + ":deadline")

    if candidate_count == 3 and len(certificate_ids) == 3 and None not in certificate_ids:
        gates["candidateCertificates"] = candidate_count
    else:
        errors.append("candidate-certificate-count-or-freshness")
    if sample_count == 75:
        gates["samples"] = sample_count
    else:
        errors.append("sample-count")
    if wall_monotonic_continuity == 150:
        gates["wallMonotonicContinuity"] = wall_monotonic_continuity
    else:
        errors.append("wall-monotonic-continuity-count")
    if lifecycle_count == 12:
        gates["lifecycleObservations"] = lifecycle_count
    else:
        errors.append("lifecycle-observation-count")
    if deadline_count == 3 and safe_int(client_summary.get("matrixElapsedNs")) is not None and safe_int(client_summary.get("matrixElapsedNs")) <= plan["matrixDeadlineMs"] * 1000000:
        gates["deadlines"] = deadline_count
    else:
        errors.append("deadline-gate")
    if all(exact_streams.values()):
        gates["exactIdentityMultisets"] = 6

    nonce_records = ledgers["server-nonces"]
    nonce_ok = len(nonce_records) == 6 and len(challenge_nonces) == 3
    for trial_id in expected_trial_ids:
        issued = [item for item in nonce_records
                  if item.get("trialId") == trial_id and
                  item.get("event") == "NONCE_ISSUED"]
        burned = [item for item in nonce_records
                  if item.get("trialId") == trial_id and
                  item.get("event") == "NONCE_BURNED"]
        client_record = client_by_id.get(trial_id, {})
        nonce = client_record.get("challengeNonce")
        nonce_ok = bool(
            nonce_ok and len(issued) == 1 and len(burned) == 1 and
            issued[0].get("studyRunId") ==
                burned[0].get("studyRunId") == run_id and
            issued[0].get("challengeNonce") ==
                burned[0].get("challengeNonce") == nonce and
            issued[0].get("challengeRequestId") ==
                client_record.get("challengeRequestId") and
            burned[0].get("evidenceSha256") ==
                client_record.get("candidateCertificate", {}).get(
                    "evidenceSha256") and
            burned[0].get("candidateCertificateSha256") ==
                client_record.get("candidateCertificateSha256"))
    if nonce_ok:
        gates["nonceFreshness"] = 3
    else:
        errors.append("nonce-freshness")

    model_result = {
        "records": [], "total": 0, "accepted": 0, "rejected": 0,
        "oldV2Rejected": 0, "valid": False,
    }
    model_candidates = [
        client_by_id.get(item, {}).get("candidateCertificate")
        for item in expected_trial_ids]
    model_candidate = next(
        (item for item in model_candidates if isinstance(item, dict)), None)
    if model_candidate is not None:
        try:
            model_result = run_model_matrix(model_candidate, plan)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            errors.append("model-matrix:" + str(exc))
    if (model_result.get("valid") is True and
            model_result.get("total") == 66 and
            model_result.get("accepted") == 9 and
            model_result.get("rejected") == 57 and
            model_result.get("oldV2Rejected") == 3):
        gates["modelMatrix"] = 66
    else:
        errors.append("model-matrix-distribution")

    all_payloads_ok = True
    for key, client_event in client_send_map.items():
        relay_event = relay_request_map.get(key)
        if (relay_event is None or
                relay_event.get("payloadSha256") !=
                client_event.get("payloadSha256")):
            all_payloads_ok = False
            continue
        server_event = server_receive_map.get(key)
        if relay_event.get("decision") == "DROP":
            if server_event is not None:
                all_payloads_ok = False
        elif (relay_event.get("decision") != "FORWARD" or
              server_event is None or
              server_event.get("payloadSha256") !=
              client_event.get("payloadSha256")):
            all_payloads_ok = False
    for key, server_event in server_response_map.items():
        receive_event = server_receive_map.get(key)
        relay_event = relay_response_map.get(key)
        if (receive_event is None or relay_event is None or
                server_event.get("requestPayloadSha256") !=
                receive_event.get("payloadSha256") or
                relay_event.get("payloadSha256") !=
                server_event.get("payloadSha256")):
            all_payloads_ok = False
            continue
        client_event = client_response_map.get(key)
        if relay_event.get("decision") == "DROP":
            if client_event is not None:
                all_payloads_ok = False
        elif (relay_event.get("decision") != "FORWARD" or
              client_event is None or
              client_event.get("payloadSha256") !=
              server_event.get("payloadSha256")):
            all_payloads_ok = False

    continuity_checks = 0
    for key, client_response in client_response_map.items():
        request_ok = bool(
            key in client_send_map and key in relay_request_map and
            key in server_receive_map and
            relay_request_map[key].get("decision") == "FORWARD" and
            client_send_map[key].get("payloadSha256") ==
                relay_request_map[key].get("payloadSha256") ==
                server_receive_map[key].get("payloadSha256"))
        response_ok = bool(
            key in server_response_map and key in relay_response_map and
            relay_response_map[key].get("decision") == "FORWARD" and
            server_response_map[key].get("payloadSha256") ==
                relay_response_map[key].get("payloadSha256") ==
                client_response.get("payloadSha256"))
        if request_ok:
            continuity_checks += 1
        if response_ok:
            continuity_checks += 1
    if all_payloads_ok and continuity_checks == 150:
        gates["payloadContinuity"] = continuity_checks
    else:
        errors.append("payload-continuity")

    pcap_file = _find_evidence_file(
        host_data, pcap_path, (".pcap",),
        ("capture/qualification.pcap", "capture/clock-external.pcap",
         "capture/external.pcap",
         "pcap/clock-external.pcap", "clock-external.pcap",
         "external.pcap"))
    tcpdump_file = _find_evidence_file(
        host_data, tcpdump_log_path, ("tcpdump.log", ".tcpdump.log"),
        ("capture/tcpdump.log", "capture/clock-external.tcpdump.log",
         "pcap/tcpdump.log", "tcpdump.log"))
    pcap_errors = []
    pcap_records = []
    tcpdump_counts = {"captured": None, "received": None,
                      "dropped": None, "receivedMinusCaptured": None}
    if pcap_file is None:
        pcap_errors.append("pcap-file-not-unique-or-missing")
    else:
        pcap_records = parse_pcap(
            pcap_file, pcap_errors,
            external_port=plan["externalUdpPort"])
    if tcpdump_file is None:
        pcap_errors.append("tcpdump-log-not-unique-or-missing")
    else:
        tcpdump_counts = parse_tcpdump_log(tcpdump_file, pcap_errors)
    capture_summary = read_json(
        host_data / "capture" / "capture-summary.json", pcap_errors,
        "capture-summary")

    external_ingress = [item for item in relay_events
                        if item.get("event") == "RELAY_EXTERNAL_INGRESS"]
    external_egress = [item for item in relay_events
                       if item.get("event") == "RELAY_EXTERNAL_EGRESS"]
    capture_ingress = [item for item in pcap_records
                       if item.get("destinationPort") ==
                       plan["externalUdpPort"]]
    capture_egress = [item for item in pcap_records
                      if item.get("sourcePort") ==
                      plan["externalUdpPort"]]
    ingress_hashes = collections.Counter(
        item.get("payloadSha256") for item in external_ingress)
    egress_hashes = collections.Counter(
        item.get("payloadSha256") for item in external_egress)
    capture_ingress_hashes = collections.Counter(
        item.get("payloadSha256") for item in capture_ingress)
    capture_egress_hashes = collections.Counter(
        item.get("payloadSha256") for item in capture_egress)
    pcap_ok = bool(
        not pcap_errors and pcap_records and
        len(capture_ingress) + len(capture_egress) == len(pcap_records) and
        capture_ingress_hashes == ingress_hashes and
        capture_egress_hashes == egress_hashes and
        tcpdump_counts.get("captured") == len(pcap_records) and
        tcpdump_counts.get("received") == len(pcap_records) and
        tcpdump_counts.get("receivedMinusCaptured") == 0 and
        tcpdump_counts.get("dropped") == 0 and
        capture_summary.get("valid") is True and
        capture_summary.get("errors") == [] and
        capture_summary.get("capturedPcapRecords") == len(pcap_records) and
        capture_summary.get("externalUdpPort") == plan["externalUdpPort"] and
        capture_summary.get("tcpdump") == tcpdump_counts and
        relay_counters.get("externalClientIngress") == len(external_ingress) and
        relay_counters.get("externalClientEgress") == len(external_egress) and
        all(item.get("message", {}).get("protocol") == PROTOCOL and
            item.get("message", {}).get("version") == VERSION and
            item.get("message", {}).get("studyRunId") == run_id
            for item in pcap_records))
    if pcap_ok:
        gates["pcapIntegrity"] = len(pcap_records)
    else:
        errors.append("pcap-integrity")
        errors.extend("pcap:" + item for item in pcap_errors)

    deduplicated = unique(errors)
    analysis_valid = not deduplicated
    qualified_cases = expected_trial_ids if analysis_valid else []
    result = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "study": plan["study"],
        "evidenceClass": plan["evidenceClass"],
        "profileId": plan["profile"]["profileId"],
        "qualificationPlanSha256": plan["planSha256"],
        "v3bCompositionPlanSha256": plan["v3bCompositionPlanSha256"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "instrumentBuildSha256": plan["instrumentBuildSha256"],
        "studyRunId": run_id,
        "attemptOrdinal": client_ordinal,
        "maximumFreshRunAttempts": plan["maximumFreshRunAttempts"],
        "runSelectionRule": plan["runSelectionRule"],
        "expectedTrials": 3,
        "observedClientTrials": len(client_trials),
        "observedServerTrials": len(server_trials),
        "candidateCertificatesValidated": candidate_count,
        "formalCertificatesIssued": 0,
        "samplesValidated": sample_count,
        "wallMonotonicContinuityChecks": wall_monotonic_continuity,
        "lifecycleObservationsValidated": lifecycle_count,
        "modelMatrix": {
            "total": model_result.get("total"),
            "accepted": model_result.get("accepted"),
            "rejected": model_result.get("rejected"),
            "oldV2Rejected": model_result.get("oldV2Rejected"),
            "valid": model_result.get("valid"),
        },
        "expectedProbeAccounting": expected_counts,
        "observedProbeAccounting": actual_counts,
        "payloadContinuityChecks": continuity_checks,
        "pcap": {
            "path": (pcap_file.name if pcap_file is not None else None),
            "sha256": (sha256_file(pcap_file)
                       if pcap_file is not None and pcap_file.is_file()
                       else None),
            "records": len(pcap_records),
            "externalIngress": len(capture_ingress),
            "externalEgress": len(capture_egress),
            "tcpdumpLog": (tcpdump_file.name
                           if tcpdump_file is not None else None),
            "tcpdump": tcpdump_counts,
        },
        "gates": gates,
        "qualifiedCases": qualified_cases,
        "crossHostEnvironmentVerified": context_ok,
        "instrumentFidelity": bool(
            gates["ledgerIntegrity"] == 6 and
            gates["exactProbeAccounting"] == 1 and
            gates["exactIdentityMultisets"] == 6 and
            gates["payloadContinuity"] == 150 and
            gates["pcapIntegrity"] > 0),
        "protocolBehaviorConformance": bool(
            gates["candidateCertificates"] == 3 and
            gates["samples"] == 75 and
            gates["wallMonotonicContinuity"] == 150 and
            gates["lifecycleObservations"] == 12 and
            gates["modelMatrix"] == 66 and
            gates["nonceFreshness"] == 3 and
            gates["deadlines"] == 3),
        "qualificationRunCertificateClass": "CANDIDATE_ONLY",
        "networkLossQualification": False,
        "kernelLossQualification": False,
        "utcSynchronizationQualification": False,
        "claimBoundary": CLAIM_BOUNDARY,
        "errors": deduplicated,
        "analysisValid": analysis_valid,
        "formalNetworkQualification": analysis_valid,
        "reportEligible": analysis_valid,
    }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--client-data", type=Path, required=True,
                        help="Windows data directory")
    parser.add_argument("--host-data", type=Path, required=True,
                        help="Linux data directory")
    parser.add_argument("--pcap", type=Path,
                        help="external-interface classic PCAP; auto-detected if omitted")
    parser.add_argument("--tcpdump-log", type=Path,
                        help="tcpdump terminal log; auto-detected if omitted")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--require-cross-host", action="store_true",
                        help="retained for explicit runbooks; formal analysis always requires it")
    args = parser.parse_args(argv)
    if args.output.exists():
        raise SystemExit("refusing to overwrite qualification analysis")
    try:
        plan = load_plan(args.plan)
        result = analyze_evidence(
            plan, args.client_data, args.host_data,
            args.plan.resolve().parent, args.pcap, args.tcpdump_log,
            require_cross_host=True)
    except Exception as exc:
        result = {
            "protocol": PROTOCOL,
            "version": VERSION,
            "analysisValid": False,
            "formalNetworkQualification": False,
            "reportEligible": False,
            "errors": ["analysis-exception:" + str(exc)],
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("analysisValid") is True else 1


if __name__ == "__main__":
    sys.exit(main())

