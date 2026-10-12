#!/usr/bin/env python3
"""Build a deterministic, not-yet-frozen V3-B0 v3b2 qualification plan."""
import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2.schema.json"
WIRE_LEDGER_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json"
MAX_CERTIFICATE_BYTES = 65_536
CERTIFICATE_CHUNK_RAW_BYTES = 384
MAX_CERTIFICATE_CHUNKS = (MAX_CERTIFICATE_BYTES + CERTIFICATE_CHUNK_RAW_BYTES - 1) // CERTIFICATE_CHUNK_RAW_BYTES
SUCCESS_FIXED_LOGICAL_OPERATIONS = 27  # BEGIN + 25 SAMPLE + COMMIT
SCENARIOS = (
    {
        "name": "NO_LOSS",
        "probeRequestDropAttempts": [],
        "probeResponseDropAttempts": [],
        "transferFaultScope": "NONE",
        "terminal": "COMMITTED",
        "successCertificate": True,
    },
    {
        "name": "PROBE_RESPONSE_B2",
        "probeRequestDropAttempts": [],
        "probeResponseDropAttempts": [1, 2],
        "transferFaultScope": "NONE",
        "terminal": "COMMITTED",
        "successCertificate": True,
    },
    {
        "name": "FINALIZE_GLOBAL_B2",
        "probeRequestDropAttempts": [],
        "probeResponseDropAttempts": [],
        "transferFaultScope": "ALL_FINALIZE_LOGICAL_MESSAGES",
        "terminal": "COMMITTED",
        "successCertificate": True,
    },
    {
        "name": "COMPOSED_B2",
        "probeRequestDropAttempts": [1, 2, 4, 5, 7, 8],
        "probeResponseDropAttempts": [3, 6],
        "transferFaultScope": "ALL_FINALIZE_LOGICAL_MESSAGES",
        "terminal": "COMMITTED",
        "successCertificate": True,
    },
    {
        "name": "ABORT_B2",
        "probeRequestDropAttempts": [],
        "probeResponseDropAttempts": [],
        "transferFaultScope": "B0_FINALIZE_ABORT_ONLY",
        "terminal": "ABORTED",
        "successCertificate": False,
    },
)


def canonical_bytes(document):
    return json.dumps(document, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def build_plan():
    if not SCHEMA_PATH.is_file() or not WIRE_LEDGER_PATH.is_file():
        raise AssertionError("v3b2 schema and generated wire-vector ledger are required")
    schema_sha256 = hashlib.sha256(SCHEMA_PATH.read_bytes()).hexdigest()
    wire_ledger_bytes = WIRE_LEDGER_PATH.read_bytes()
    wire_ledger = json.loads(wire_ledger_bytes.decode("utf-8"))
    if wire_ledger.get("allAtOrBelowLimit") is not True:
        raise AssertionError("wire-vector ledger does not satisfy the payload cap")
    if wire_ledger.get("schemaSha256") != schema_sha256:
        raise AssertionError("wire-vector ledger was built from a different schema")
    wire_sizes = {
        "beginRequest": "B0_FINALIZE_BEGIN",
        "beginAck": "B0_FINALIZE_BEGIN_ACK",
        "sampleRequest": "B0_FINALIZE_SAMPLE",
        "sampleAck": "B0_FINALIZE_SAMPLE_ACK",
        "commitRequest": "B0_FINALIZE_COMMIT",
        "commitAck": "B0_FINALIZE_COMMIT_ACK",
        "certificateGet": "B0_CERTIFICATE_GET",
        "certificateChunk": "B0_CERTIFICATE_CHUNK",
        "abortRequest": "B0_FINALIZE_ABORT",
        "abortAck": "B0_FINALIZE_ABORT_ACK",
    }
    max_payloads = {
        key: wire_ledger["messages"][message_type]["maximumCanonicalUtf8Bytes"]
        for key, message_type in wire_sizes.items()
    }
    if any(not isinstance(size, int) or size <= 0 or size > 1000
           for size in max_payloads.values()):
        raise AssertionError("a v3b2 message vector exceeds the 1000-byte cap")

    trials = []
    order = 1
    for scenario in SCENARIOS:
        for repetition in (1, 2, 3):
            request_drops = scenario["probeRequestDropAttempts"]
            response_drops = scenario["probeResponseDropAttempts"]
            probe_sends = 33 if request_drops else (27 if response_drops else 25)
            server_receives = probe_sends - len(request_drops)
            server_responses = server_receives
            client_responses = server_responses - len(response_drops)
            if client_responses != 25:
                raise AssertionError("probe fault vector does not deliver 25 samples")
            trials.append({
                "order": order,
                "trialId": "V3B2Q-%s-R%d" % (scenario["name"], repetition),
                "scenario": scenario["name"],
                "repetition": repetition,
                "expectedTerminal": scenario["terminal"],
                "expectsCandidateCertificate": scenario["successCertificate"],
                "probe": {
                    "targetSequence": 13,
                    "requestDropAttempts": request_drops,
                    "responseDropAttempts": response_drops,
                    "expectedClientSends": probe_sends,
                    "expectedServerReceives": server_receives,
                    "expectedServerResponses": server_responses,
                    "expectedClientResponses": client_responses,
                    "expectedSuccessfulTargetAttempt": (9 if request_drops else (3 if response_drops else 1)),
                },
                "finalizeTransfer": {
                    "faultScope": scenario["transferFaultScope"],
                    "droppedCopyOrdinals": ([1, 2] if scenario["transferFaultScope"] != "NONE" else []),
                    "certificateChunkCountRule": ({
                        "formula": "ceil(certificatePayloadBytes / 384)",
                        "minimum": 1,
                        "maximum": MAX_CERTIFICATE_CHUNKS,
                        "source": "accepted, transfer-identity-bound B0_FINALIZE_COMMIT_ACK",
                    } if scenario["successCertificate"] else None),
                    "expectedLogicalOperations": (2 if not scenario["successCertificate"] else None),
                    "expectedLogicalOperationsFormula": (None if not scenario["successCertificate"] else
                                                          "27 + certificateChunkCount"),
                    "expectedLogicalOperationsMaximum": (2 if not scenario["successCertificate"] else
                                                          SUCCESS_FIXED_LOGICAL_OPERATIONS + MAX_CERTIFICATE_CHUNKS),
                    "expectedClientRequestDatagrams": (6 if not scenario["successCertificate"] else None),
                    "expectedClientRequestDatagramsFormula": (None if not scenario["successCertificate"] else
                                                              "81 + 3 * certificateChunkCount"),
                    "expectedClientRequestDatagramsMaximum": (6 if not scenario["successCertificate"] else
                                                              3 * (SUCCESS_FIXED_LOGICAL_OPERATIONS + MAX_CERTIFICATE_CHUNKS)),
                    "expectedServerAckDatagrams": (6 if not scenario["successCertificate"] else None),
                    "expectedServerAckDatagramsFormula": (None if not scenario["successCertificate"] else
                                                          "81 + 3 * certificateChunkCount"),
                    "expectedServerAckDatagramsMaximum": (6 if not scenario["successCertificate"] else
                                                          3 * (SUCCESS_FIXED_LOGICAL_OPERATIONS + MAX_CERTIFICATE_CHUNKS)),
                    "expectedTransferDatagrams": (12 if not scenario["successCertificate"] else None),
                    "expectedTransferDatagramsFormula": (None if not scenario["successCertificate"] else
                                                         "162 + 6 * certificateChunkCount"),
                    "expectedTransferDatagramsMaximum": (12 if not scenario["successCertificate"] else
                                                         6 * (SUCCESS_FIXED_LOGICAL_OPERATIONS + MAX_CERTIFICATE_CHUNKS)),
                    "expectedExternalCaptureRecordsFormula": (
                        "10" if not scenario["successCertificate"] else
                        ("2 * (81 + 3 * certificateChunkCount)"
                         if scenario["transferFaultScope"] == "NONE" else
                         "108 + 4 * certificateChunkCount")),
                    "abortTrigger": ("after accepted BEGIN, before first SAMPLE; LOCAL_RESOURCE_ADMISSION_FAILED"
                                     if not scenario["successCertificate"] else None),
                },
            })
            order += 1

    success_count = sum(1 for trial in trials if trial["expectsCandidateCertificate"])
    abort_count = len(trials) - success_count
    # Derive counters from each preregistered trial vector. Request-drop and
    # response-drop retries both create client sends; do not infer one from the
    # other or treat request ingress as forwarded traffic.
    probe_requests = sum(trial["probe"]["expectedClientSends"] for trial in trials)
    probe_request_drops = sum(len(trial["probe"]["requestDropAttempts"]) for trial in trials)
    probe_request_forwarded = probe_requests - probe_request_drops
    probe_responses = sum(trial["probe"]["expectedServerResponses"] for trial in trials)
    probe_response_drops = sum(len(trial["probe"]["responseDropAttempts"]) for trial in trials)
    probe_responses_forwarded = probe_responses - probe_response_drops

    global_b2_success_trials = sum(
        1 for trial in trials
        if trial["finalizeTransfer"]["faultScope"] == "ALL_FINALIZE_LOGICAL_MESSAGES")
    no_fault_success_trials = success_count - global_b2_success_trials
    abort_b2_trials = sum(
        1 for trial in trials
        if trial["finalizeTransfer"]["faultScope"] == "B0_FINALIZE_ABORT_ONLY")
    probe_client_request_pcap = probe_requests
    probe_server_response_pcap = probe_responses - probe_response_drops
    min_success_logical_operations = SUCCESS_FIXED_LOGICAL_OPERATIONS + 1
    max_success_logical_operations = SUCCESS_FIXED_LOGICAL_OPERATIONS + MAX_CERTIFICATE_CHUNKS
    min_success_request_datagrams = 3 * min_success_logical_operations
    max_success_request_datagrams = 3 * max_success_logical_operations
    min_success_transfer_datagrams = 2 * min_success_request_datagrams
    max_success_transfer_datagrams = 2 * max_success_request_datagrams
    min_success_capture_records_no_fault = 2 * min_success_request_datagrams
    max_success_capture_records_no_fault = 2 * max_success_request_datagrams
    min_success_capture_records_global_b2 = min_success_request_datagrams + min_success_logical_operations
    max_success_capture_records_global_b2 = max_success_request_datagrams + max_success_logical_operations
    min_abort_capture_records = 10
    max_abort_capture_records = 10
    min_expected_pcap_records = (
        probe_client_request_pcap + probe_server_response_pcap +
        no_fault_success_trials * min_success_capture_records_no_fault +
        global_b2_success_trials * min_success_capture_records_global_b2 +
        abort_count * min_abort_capture_records)
    max_expected_pcap_records = (
        probe_client_request_pcap + probe_server_response_pcap +
        no_fault_success_trials * max_success_capture_records_no_fault +
        global_b2_success_trials * max_success_capture_records_global_b2 +
        abort_count * max_abort_capture_records)

    successful_transfer_request_bytes = (
        3 * max_payloads["beginRequest"] + 75 * max_payloads["sampleRequest"] +
        3 * max_payloads["commitRequest"] +
        MAX_CERTIFICATE_CHUNKS * 3 * max_payloads["certificateGet"])
    successful_transfer_response_bytes = (
        3 * max_payloads["beginAck"] + 75 * max_payloads["sampleAck"] +
        3 * max_payloads["commitAck"] +
        MAX_CERTIFICATE_CHUNKS * 3 * max_payloads["certificateChunk"])
    abort_trial_request_bytes = 3 * (max_payloads["beginRequest"] + max_payloads["abortRequest"])
    abort_trial_response_bytes = 3 * (max_payloads["beginAck"] + max_payloads["abortAck"])
    aggregate_finalize_request_bytes_max = success_count * successful_transfer_request_bytes + abort_count * abort_trial_request_bytes
    aggregate_finalize_response_bytes_max = success_count * successful_transfer_response_bytes + abort_count * abort_trial_response_bytes

    transfer_request_ingress_max = success_count * max_success_request_datagrams + abort_count * 6
    transfer_response_ingress_max = transfer_request_ingress_max
    transfer_request_drops_max = global_b2_success_trials * 2 * max_success_logical_operations + abort_b2_trials * 2
    transfer_response_drops_max = transfer_request_drops_max
    transfer_request_forwarded_max = transfer_request_ingress_max - transfer_request_drops_max
    transfer_response_forwarded_max = transfer_response_ingress_max - transfer_response_drops_max
    transfer_datagrams_max = success_count * max_success_transfer_datagrams + abort_count * 12
    transfer_datagrams_min = success_count * min_success_transfer_datagrams + abort_count * 12
    transfer_request_pcap_min = success_count * min_success_request_datagrams + abort_count * 6
    transfer_request_pcap_max = success_count * max_success_request_datagrams + abort_count * 6
    transfer_response_pcap_min = (
        no_fault_success_trials * min_success_request_datagrams +
        global_b2_success_trials * min_success_logical_operations + abort_count * 4)
    transfer_response_pcap_max = (
        no_fault_success_trials * max_success_request_datagrams +
        global_b2_success_trials * max_success_logical_operations + abort_count * 4)

    plan = {
        "study": "RDINP V3-B0 cross-host bounded finalize-transfer qualification",
        "protocol": "6G-RDINP",
        "version": "clock-implementation-qualification-v3b2-candidate-v8",
        "planStatus": "UNFROZEN_LOCAL_PREREGISTRATION_CANDIDATE",
        "evidenceClass": "CROSS_HOST_APPLICATION_GATEWAY_CLOCK_IMPLEMENTATION_QUALIFICATION_NOT_HARD_REAL_TIME_OR_KERNEL_LOSS",
        "claimBoundary": [
            "Tests application-level clock-probe retry plus bounded finalize-transfer and terminalization behavior.",
            "Does not establish UTC accuracy, production WCET, wireless/6G bearer guarantees, or generic UDP reliability.",
            "Conditional B=2 claim applies only to the registered study-flow datagram sequence and contiguous three-copy groups.",
        ],
        "attemptPolicy": {
            "maximumFreshRunAttempts": 1,
            "runAttemptOrdinal": 1,
            "automaticRetryAfterFailure": False,
            "failureDisposition": "stop, preserve all evidence, archive as failed; any fix requires a new version and preregistration",
            "successSelectionRule": "all exact-count, semantic, terminal, deadline, capture and instrument-fidelity gates pass in this single attempt",
        },
        "runtimeProfile": {
            "externalUdpPort": 46071,
            "backendUdpPort": 46072,
            "ipFamily": "IPv4 only for the registered capture parser",
            "probeRtoMs": 250,
            "probeMaxAttempts": 9,
            "probeTargetSequence": 13,
            "burstBoundPerDirection": 2,
            "finalizeCopiesPerLogicalMessage": 3,
            "copyOrder": "ordinals 1,2,3 are contiguous within each logical request and ACK group; operations are not interleaved within a copy group",
            "applicationPayloadCapBytes": 1000,
            "minimumEffectivePmtuBytes": 1048,
            "transferPhaseDeadlinesMs": {
                "BEGIN": 800,
                "SAMPLE_BATCH": 800,
                "COMMIT": 800,
                "CERTIFICATE_GET": 1000,
            },
            "normalTransferPhaseDeadlineBudgetMs": 3400,
            "abortTerminalizationReserveMs": 800,
            "transferLeaseSlackAfterPhaseAndAbortMs": 800,
            "phaseExecutionMode": "BATCHED_PIPELINED_ONE_PHASE_RTT",
            "perOperationStopAndWait": False,
            "sampleGroupOrder": "sampleIndex 1..25; each operation sends copies 1,2,3 contiguously; collect each unique ACK in the same fixed absolute phase deadline",
            "certificateGetBatchOrder": "chunkIndex ascending; each GET sends copies 1,2,3 contiguously; collect all unique chunks in the same fixed absolute phase deadline",
            "perTrialWorkDeadlineMs": 18200,
            "perTrialTerminalDeadlineMs": 19000,
            "transferLeaseFromFirstBeginMs": 5000,
            "matrixDeadlineMs": 300000,
            "serverSessionTimeoutMs": 360000,
            "maximumConcurrentTransfers": 1,
            "maximumRetainedTransfers": 15,
            "maximumCertificateBytes": MAX_CERTIFICATE_BYTES,
            "certificateChunkRawBytes": CERTIFICATE_CHUNK_RAW_BYTES,
            "maximumCertificateChunks": MAX_CERTIFICATE_CHUNKS,
            "schemaSha256": schema_sha256,
            "wireVectorLedgerSha256": hashlib.sha256(wire_ledger_bytes).hexdigest(),
        },
        "wireSizeContract": {
            "schemaSha256": schema_sha256,
            "canonicalization": wire_ledger["canonicalization"],
            "maximumUdpPayloadBytes": wire_ledger["maximumUdpPayloadBytes"],
            "maximumCanonicalUtf8BytesByMessageType": max_payloads,
            "successfulTransferApplicationBytesUpperBound": {
                "request": successful_transfer_request_bytes,
                "response": successful_transfer_response_bytes,
                "total": successful_transfer_request_bytes + successful_transfer_response_bytes,
            },
            "successfulTransferApplicationBytesFormula": {
                "request": "3*BEGIN + 75*SAMPLE + 3*COMMIT + 3*C*CERTIFICATE_GET",
                "response": "3*BEGIN_ACK + 75*SAMPLE_ACK + 3*COMMIT_ACK + 3*C*CERTIFICATE_CHUNK",
                "certificateChunkCountC": "ceil(certificatePayloadBytes / 384), 1..171",
            },
            "abortScenarioApplicationBytesUpperBound": {
                "request": abort_trial_request_bytes,
                "response": abort_trial_response_bytes,
                "total": abort_trial_request_bytes + abort_trial_response_bytes,
            },
            "failureAbortOnlyApplicationBytesUpperBound": 3 * (max_payloads["abortRequest"] + max_payloads["abortAck"]),
            "status": "LOCAL_SCHEMA_VALID_MAX_VECTORS_NOT_CROSS_RUNTIME_VERIFIED",
        },
        "resourceAssumptionsToVerifyBeforeRun": {
            "oneWayDelayEachDirectionMaximumMs": 100,
            "serverBatchWorkWcetMs": 100,
            "clientDispatchValidationLedgerWcetMs": 100,
            "clientToServerServiceFloorBps": 25000000,
            "serverToClientServiceFloorBps": 10000000,
            "note": "These are model assumptions, not established by this preregistration or the prior three observed trials.",
        },
        "matrix": {
            "scenarioCount": len(SCENARIOS),
            "repetitionsPerScenario": 3,
            "expectedTrials": len(trials),
            "successCertificatesExpected": success_count,
            "sharedAbortTerminalsExpected": abort_count,
            "trials": trials,
        },
        "expectedAggregate": {
            "probeSequences": len(trials) * 25,
            "probeRequestDatagramsIngress": probe_requests,
            "probeResponseDatagramsIngress": probe_responses,
            "probeRequestDatagramsDropped": probe_request_drops,
            "probeResponseDatagramsDropped": probe_response_drops,
            "probeRequestDatagramsForwarded": probe_request_forwarded,
            "probeResponseDatagramsForwarded": probe_responses_forwarded,
            "certificateChunkCountSource": "accepted COMMIT_ACK certificatePayloadBytes, bound to transfer identity and certificateSha256",
            "certificateChunkCountFormula": "ceil(certificatePayloadBytes / 384), constrained to 1..171",
            "finalizeLogicalOperationsFormula": "sum(27 + C_i for each COMMITTED trial) + 2 per ABORTED trial",
            "finalizeLogicalOperationsMaximum": success_count * max_success_logical_operations + abort_count * 2,
            "finalizeRequestDatagramsIngressFormula": "sum(81 + 3*C_i for each COMMITTED trial) + 6 per ABORTED trial",
            "finalizeRequestDatagramsIngressMaximum": transfer_request_ingress_max,
            "finalizeResponseDatagramsIngressFormula": "same as request ingress; one three-copy ACK group per logical request",
            "finalizeResponseDatagramsIngressMaximum": transfer_response_ingress_max,
            "finalizeRequestDatagramsDroppedFormula": "2*(27 + C_i) per ALL_FINALIZE_LOGICAL_MESSAGES trial; 2 per ABORT_B2 trial",
            "finalizeRequestDatagramsDroppedMaximum": transfer_request_drops_max,
            "finalizeResponseDatagramsDroppedFormula": "same count in the response direction under registered B=2 placements",
            "finalizeResponseDatagramsDroppedMaximum": transfer_response_drops_max,
            "finalizeRequestDatagramsForwardedFormula": "ingress minus dropped, evaluated per trial from C_i",
            "finalizeRequestDatagramsForwardedMaximum": transfer_request_forwarded_max,
            "finalizeResponseDatagramsForwardedFormula": "ingress minus dropped, evaluated per trial from C_i",
            "finalizeResponseDatagramsForwardedMaximum": transfer_response_forwarded_max,
            "finalizeTransferDatagramsAttemptedFormula": "sum(162 + 6*C_i for each COMMITTED trial) + 12 per ABORTED trial",
            "finalizeTransferDatagramsAttemptedMinimum": transfer_datagrams_min,
            "finalizeTransferDatagramsAttemptedMaximum": transfer_datagrams_max,
            "finalizeRequestApplicationBytesAttemptedFormula": "sum per message type using C_i and canonical serialized length",
            "finalizeResponseApplicationBytesAttemptedFormula": "sum per message type using C_i and canonical serialized length",
            "finalizeRequestApplicationBytesAttemptedMaximum": aggregate_finalize_request_bytes_max,
            "finalizeResponseApplicationBytesAttemptedMaximum": aggregate_finalize_response_bytes_max,
            "finalizeApplicationBytesAttemptedMaximum": aggregate_finalize_request_bytes_max + aggregate_finalize_response_bytes_max,
            "relayDatagramsIngressTotalMaximum": probe_requests + probe_responses + transfer_request_ingress_max + transfer_response_ingress_max,
            "relayDatagramsDroppedTotalMaximum": (probe_request_drops + probe_response_drops +
                                                   transfer_request_drops_max + transfer_response_drops_max),
            "relayDatagramsForwardedTotalMaximum": (probe_request_forwarded + probe_responses_forwarded +
                                                     transfer_request_forwarded_max + transfer_response_forwarded_max),
            "pcapRecordsAtExternalPortCapture": {
                "clientRequestIngressFormula": "fixed probe request ingress + per-trial finalize formula using C_i",
                "clientRequestIngressMinimum": probe_client_request_pcap + transfer_request_pcap_min,
                "clientRequestIngressMaximum": probe_client_request_pcap + transfer_request_pcap_max,
                "forwardedServerResponseEgressFormula": "fixed probe forwarded responses + per-trial finalize formula using C_i",
                "forwardedServerResponseEgressMinimum": probe_server_response_pcap + transfer_response_pcap_min,
                "forwardedServerResponseEgressMaximum": probe_server_response_pcap + transfer_response_pcap_max,
                "expectedAggregateRecordsFormula": "sum per-trial formula bound to each accepted COMMIT_ACK chunkCount; aggregate min/max are bounds, not a fixed count",
                "minimumAggregateRecords": min_expected_pcap_records,
                "maximumAggregateRecords": max_expected_pcap_records,
                "expectedIpv4Fragments": 0,
                "tcpdumpCapturedFormula": "exact expectedAggregateRecordsFormula",
                "tcpdumpReceivedByFilterFormula": "exact expectedAggregateRecordsFormula",
                "tcpdumpDroppedByKernel": 0,
            },
            "terminalDistribution": {"COMMITTED": success_count, "ABORTED": abort_count},
            "lifecycleObservations": success_count * 4,
        },
        "captureContract": {
            "interface": "any",
            "filter": "udp port 46071 or (ip[6:2] & 0x1fff != 0)",
            "reason": "capture non-initial IPv4 fragments as well as target-port UDP, so fragmentation cannot disappear behind a port-only BPF filter",
            "requiredCaptureOptions": ["--immediate-mode", "-U", "-s 0", "-nn"],
            "parserPolicy": "fail on any IPv4 fragment, truncation, malformed UDP record, non-target port, or exact multiset mismatch",
        },
        "gates": [
            "fresh empty output directory; exact package/plan/build hashes recorded on both hosts",
            "all cross-host time/path/service assumptions measured or explicitly rejected before formal run",
            "15/15 exact trial identities, 375/375 probe sequences, exact probe attempt multisets",
            "12/12 committed certificate trials and 3/3 confirmed ABORTED trials; zero ABORT_UNCONFIRMED",
            "each committed trial has 25 unique samples, matching canonical transcript digest and expected certificate chunks",
            "BEGIN/SAMPLE_BATCH/COMMIT finish before 800ms and the max-171-chunk CERTIFICATE_GET batch before 1000ms; each trial shared terminal before 19s; full matrix before 300s",
            "exact relay directional counters and PCAP record count are recomputed per trial from the accepted COMMIT_ACK chunkCount using the fixed formulas in this plan; relay/capture identity multisets match",
            "zero IPv4 fragments, zero truncated packets, tcpdump captured=received=the preregistered per-trial formula total and dropped=0",
            "48/48 certificate lifecycle observations and the existing 66-case offline clock oracle pass",
            "no candidate is labelled formal-clock-qualified unless its separate activation gate and claim boundary pass",
        ],
        "notes": [
            "All values here are a candidate plan. Package implementation, host resource checks and cross-runtime tests remain prerequisites to freezing.",
            "Wire sizes are canonical UTF-8 maxima over locally schema-valid v3b2 vectors bound by the schema and ledger hashes; they are not yet verified on the server or Windows runtimes.",
            "The largest legal vector is a certificate chunk at exactly 1000 bytes. Any future schema or envelope change must regenerate the vectors and pass the pre-send 1000-byte gate.",
            "Certificate GET count is outcome-sized but not post-hoc selected: C is fixed by the accepted certificatePayloadBytes and exact certificate digest in COMMIT_ACK; all packet/capture totals are derived by the preregistered formulas and bounded by C<=171.",
            "No server or Windows command is authorized by this artifact; both hosts must be coordinated by the user after a separately reviewed frozen package is produced.",
        ],
    }
    plan_hash = hashlib.sha256(canonical_bytes(plan)).hexdigest()
    plan["planSha256"] = plan_hash
    return plan


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="rdinp-v3b0-finalize-transfer-v3b2-preregistration-candidate-v8-20260924.json")
    args = parser.parse_args(argv)
    target = Path(args.output)
    rendered = json.dumps(build_plan(), ensure_ascii=False, indent=2,
                          sort_keys=True, allow_nan=False) + "\n"
    with target.open("x", encoding="utf-8") as handle:
        handle.write(rendered)
    print("wrote=%s" % target)
    print("bytes=%d" % target.stat().st_size)
    return 0


if __name__ == "__main__":
    main()
