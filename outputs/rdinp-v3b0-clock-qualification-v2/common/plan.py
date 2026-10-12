#!/usr/bin/env python3
from __future__ import print_function

import collections
import hashlib
import json
from pathlib import Path


PROTOCOL = "6G-RDINP"
VERSION = "clock-implementation-qualification-v3b0"

ISSUER_FILES = [
    "common/clock_math.py",
    "common/clock_server.py",
    "common/hash_ledger.py",
    "common/plan.py",
    "common/qualification_report.py",
]
VERIFIER_FILES = [
    "analyze_qualification.py",
    "common/clock_client.py",
    "common/clock_math.py",
    "common/hash_ledger.py",
    "common/lifecycle_model.py",
    "common/pcap_evidence.py",
    "common/plan.py",
    "common/qualification_report.py",
]
INSTRUMENT_FILES = [
    "common/hash_ledger.py",
    "common/loss_relay.py",
    "common/plan.py",
    "linux/run-host-once.sh",
]

SCENARIOS = [
    ("NO_LOSS", [], [], 1),
    ("RESPONSE_DROP_2", [], [1, 2], 3),
    ("B2_COMPOSED_WORST", [1, 2, 4, 5, 7, 8], [3, 6], 9),
]

OBSERVATIONS = [
    {"name": "ISSUE", "targetAgeMs": 0, "expectedTemporalValid": True,
     "expectedProfileAdmissibleIfQualified": True, "expectedPrimaryReason": "ACCEPT"},
    {"name": "MID", "targetAgeMs": 1000, "expectedTemporalValid": True,
     "expectedProfileAdmissibleIfQualified": True, "expectedPrimaryReason": "ACCEPT"},
    {"name": "PRE_EXPIRY", "targetAgeMs": 9200, "expectedTemporalValid": True,
     "expectedProfileAdmissibleIfQualified": False,
     "expectedPrimaryReason": "INSUFFICIENT_REMAINING_VALIDITY"},
    {"name": "POST_EXPIRY", "targetAgeMs": 10200, "expectedTemporalValid": False,
     "expectedProfileAdmissibleIfQualified": False,
     "expectedPrimaryReason": "CERTIFICATE_EXPIRED"},
]


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_digest(root, relative_paths):
    records = []
    for relative in sorted(relative_paths):
        path = root / relative
        if not path.is_file():
            raise ValueError("missing build input: " + relative)
        records.append({"path": relative, "bytes": path.stat().st_size, "sha256": sha256_file(path)})
    return hashlib.sha256(canonical_bytes(records)).hexdigest()


def plan_digest(document):
    material = dict(document)
    material.pop("planSha256", None)
    return hashlib.sha256(canonical_bytes(material)).hexdigest()


def build_frozen_plan(root):
    trials = []
    for index, item in enumerate(SCENARIOS, 1):
        scenario, request_drops, response_drops, success_attempt = item
        target_sends = success_attempt
        forwarded_target = [attempt for attempt in range(1, target_sends + 1)
                            if attempt not in request_drops]
        active_response_drops = [attempt for attempt in response_drops
                                 if attempt in forwarded_target]
        trials.append({
            "order": index,
            "trialId": "V3B0Q-%s-C%d" % (scenario, index),
            "scenario": scenario,
            "sampleTarget": 25,
            "targetSequence": 13,
            "requestDropAttempts": list(request_drops),
            "responseDropAttempts": list(response_drops),
            "expectedSuccessfulTargetAttempt": success_attempt,
            "expectedClientProbeSends": 24 + target_sends,
            "expectedRequestDrops": len(request_drops),
            "expectedServerProbeReceives": 24 + len(forwarded_target),
            "expectedServerProbeResponses": 24 + len(forwarded_target),
            "expectedResponseDrops": len(active_response_drops),
            "expectedClientProbeResponses": 25,
            "observations": list(OBSERVATIONS),
        })
    document = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "study": "RDINP V3-B0 cross-host composable clock implementation qualification",
        "evidenceClass": "CROSS_HOST_APPLICATION_GATEWAY_CLOCK_IMPLEMENTATION_QUALIFICATION_NOT_UTC_OR_KERNEL_LOSS",
        "profile": {
            "profileId": "RDINP-V3B-CLOCK-100MS-10S-8S",
            "certificateValidityNs": 10000000000,
            "minimumRemainingValidityNsAtV3BStart": 8000000000,
            "profileMaximumAbsoluteOffsetNs": 100000000,
            "maximumOneWayDelayNs": 100000000,
            "maximumTimestampErrorNs": 2000000,
            "maximumRelativeDriftPpb": 100000,
            "maximumWallMonotonicDivergenceNs": 2000000,
        },
        "burstBound": 2,
        "maxAttemptsPerRoundTrip": 9,
        "attemptBudgetDerivation": "(B+1)^2",
        "attemptTimeoutMs": 250,
        "controlAttempts": 9,
        "interSampleSpacingMs": 5,
        "externalUdpPort": 46071,
        "backendUdpPort": 46072,
        "serverReadyTimeoutMs": 600000,
        "hostSessionTimeoutMs": 120000,
        "serverFinalLingerMs": 3500,
        "relayFinalLingerMs": 4000,
        "perCertificateDeadlineMs": 15000,
        "matrixDeadlineMs": 60000,
        "trialCount": len(trials),
        "liveObservationCount": len(trials) * len(OBSERVATIONS),
        "maximumFreshRunAttempts": 3,
        "runSelectionRule": "FIRST_FULL_RUN_PASSING_ALL_ELIGIBILITY_AND_INSTRUMENT_FIDELITY_GATES",
        "issuerBuildSha256": source_digest(root, ISSUER_FILES),
        "verifierBuildSha256": source_digest(root, VERIFIER_FILES),
        "instrumentBuildSha256": source_digest(root, INSTRUMENT_FILES),
        "v3bCompositionPlanSha256": "a98dc75a06dd20082f6ea2d9ee3a4a583974878dff52c189f936e26953c09ae2",
        "trials": trials,
    }
    document["planSha256"] = plan_digest(document)
    return document


def validate_plan(document, root):
    errors = []
    expected = build_frozen_plan(root)
    if set(document) != set(expected):
        errors.append("top-level-fields")
    for key in sorted(expected):
        if document.get(key) != expected[key]:
            errors.append("frozen-field:" + key)
    if document.get("planSha256") != plan_digest(document):
        errors.append("plan-sha256")
    return errors


def load_plan(path):
    document = json.loads(path.read_text(encoding="utf-8-sig"),
                          parse_constant=reject_nonfinite)
    root = path.resolve().parent
    errors = validate_plan(document, root)
    if errors:
        raise ValueError("invalid qualification plan: " + ",".join(errors))
    return document


def trial_by_id(plan):
    return dict((item["trialId"], item) for item in plan["trials"])


def expected_probe_multisets(trial, study_run_id):
    probe_id = "%s:%s" % (study_run_id, trial["trialId"])
    client_send = []
    for sequence in range(1, trial["sampleTarget"] + 1):
        attempts = (range(1, trial["expectedSuccessfulTargetAttempt"] + 1)
                    if sequence == trial["targetSequence"] else (1,))
        for attempt in attempts:
            client_send.append((study_run_id, trial["trialId"], probe_id, sequence, attempt))
    server_receive = [key for key in client_send
                      if not (key[3] == trial["targetSequence"] and
                              key[4] in trial["requestDropAttempts"])]
    client_response = [key for key in server_receive
                       if not (key[3] == trial["targetSequence"] and
                               key[4] in trial["responseDropAttempts"])]
    return {
        "clientSend": collections.Counter(client_send),
        "relayRequest": collections.Counter(client_send),
        "serverReceive": collections.Counter(server_receive),
        "serverResponse": collections.Counter(server_receive),
        "relayResponse": collections.Counter(server_receive),
        "clientResponse": collections.Counter(client_response),
    }
