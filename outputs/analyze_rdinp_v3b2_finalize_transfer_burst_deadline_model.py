#!/usr/bin/env python3
"""Finite B=2 burst-replication and conditional deadline model for v3b2.

No networking is performed. The model treats a request/response transfer as
contiguous three-copy bursts and composes explicit packet-service, path-delay,
endpoint-work, and immutable deadline bounds.
"""
from __future__ import print_function

import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
TRIAL_TIME_INPUT = HERE / "rdinp-v3b0-attempt3-trial-times-v1-20260924.json"
WIRE_LEDGER = HERE / "rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json"
BURST_BOUND = 2
COPY_COUNT = BURST_BOUND + 1
RTO_NS = 250_000_000
ONE_WAY_DELAY_NS = 100_000_000
SERVER_BATCH_WCET_NS = 100_000_000
ENDPOINT_WORK_WCET_NS = 100_000_000
CLIENT_UPLINK_BPS = 25_000_000
SERVER_DOWNLINK_BPS = 10_000_000
IPV6_UDP_OVERHEAD_BYTES = 48
PHASE_DEADLINE_NS = 800_000_000
PHASE_DEADLINES_NS = {
    "BEGIN": 800_000_000,
    "SAMPLE_BATCH": 800_000_000,
    "COMMIT": 800_000_000,
    "CERTIFICATE_GET": 1_000_000_000,
}
MAX_CERTIFICATE_BYTES = 65_536
CERTIFICATE_CHUNK_RAW_BYTES = 384
MAX_CERTIFICATE_CHUNKS = (MAX_CERTIFICATE_BYTES + CERTIFICATE_CHUNK_RAW_BYTES - 1) // CERTIFICATE_CHUNK_RAW_BYTES
PHASE_NAMES = ("BEGIN", "SAMPLE_BATCH", "COMMIT", "CERTIFICATE_GET")
WORK_DEADLINE_NS = 18_200_000_000
TERMINAL_DEADLINE_NS = 19_000_000_000
QUALIFICATION_TRIAL_COUNT = 15
MATRIX_DEADLINE_NS = 300_000_000_000
SERVER_SESSION_TIMEOUT_NS = 360_000_000_000


def legal_loss_words(length, burst_bound):
    words = []

    def visit(prefix, loss_run):
        if len(prefix) == length:
            words.append(prefix)
            return
        visit(prefix + "D", 0)
        if loss_run < burst_bound:
            visit(prefix + "L", loss_run + 1)

    visit("", 0)
    return words


def ceil_div(numerator, denominator):
    return (numerator + denominator - 1) // denominator


def serialization_ns(application_bytes, datagrams, service_rate_bps):
    ip_bytes = application_bytes + datagrams * IPV6_UDP_OVERHEAD_BYTES
    return ceil_div(ip_bytes * 8 * 1_000_000_000, service_rate_bps), ip_bytes


def phase_bound(name, logical_pairs, request_payload_max, response_payload_max):
    request_datagrams = logical_pairs * COPY_COUNT
    response_datagrams = logical_pairs * COPY_COUNT
    request_app_bytes = request_datagrams * request_payload_max
    response_app_bytes = response_datagrams * response_payload_max
    request_serial_ns, request_ip_bytes = serialization_ns(
        request_app_bytes, request_datagrams, CLIENT_UPLINK_BPS)
    response_serial_ns, response_ip_bytes = serialization_ns(
        response_app_bytes, response_datagrams, SERVER_DOWNLINK_BPS)
    path_ns = 2 * ONE_WAY_DELAY_NS
    endpoint_ns = SERVER_BATCH_WCET_NS + ENDPOINT_WORK_WCET_NS
    total_ns = request_serial_ns + response_serial_ns + path_ns + endpoint_ns
    deadline_ns = PHASE_DEADLINES_NS[name]
    return {
        "phase": name,
        "logicalPairs": logical_pairs,
        "exchangeMode": "BATCHED_PIPELINED_ONE_PHASE_RTT",
        "perOperationStopAndWait": False,
        "requestCopies": request_datagrams,
        "responseCopies": response_datagrams,
        "requestPayloadMaximumBytes": request_payload_max,
        "responsePayloadMaximumBytes": response_payload_max,
        "requestApplicationBytes": request_app_bytes,
        "responseApplicationBytes": response_app_bytes,
        "requestIpBytesAt48ByteOverhead": request_ip_bytes,
        "responseIpBytesAt48ByteOverhead": response_ip_bytes,
        "requestSerializationNsAt25Mbps": request_serial_ns,
        "responseSerializationNsAt10Mbps": response_serial_ns,
        "oneWayPathDelayTotalNs": path_ns,
        "endpointWorkTotalNs": endpoint_ns,
        "conditionalCompletionBoundNs": total_ns,
        "phaseDeadlineNs": deadline_ns,
        "strictlyBeforePhaseDeadline": total_ns < deadline_ns,
        "remainingPhaseMarginNs": deadline_ns - total_ns,
    }


def load_wire_payload_maxima():
    if not WIRE_LEDGER.is_file():
        raise AssertionError("v3b2 exact wire-vector ledger is missing")
    ledger_bytes = WIRE_LEDGER.read_bytes()
    ledger = json.loads(ledger_bytes.decode("utf-8"))
    if ledger.get("allAtOrBelowLimit") is not True or ledger.get("maximumUdpPayloadBytes") != 1000:
        raise AssertionError("wire-vector ledger does not satisfy the 1000-byte cap")
    messages = ledger.get("messages", {})
    names = {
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
    maxima = {}
    for key, message_type in names.items():
        value = messages.get(message_type, {}).get("maximumCanonicalUtf8Bytes")
        if not isinstance(value, int) or value <= 0 or value > 1000:
            raise AssertionError("wire-vector ledger lacks a bounded size for " + message_type)
        maxima[key] = value
    schema_digest = ledger.get("schemaSha256")
    if not isinstance(schema_digest, str) or len(schema_digest) != 64:
        raise AssertionError("wire-vector ledger does not bind the source schema")
    return maxima, hashlib.sha256(ledger_bytes).hexdigest(), schema_digest


def verify_contiguous_burst_loss_bound():
    words = legal_loss_words(COPY_COUNT, BURST_BOUND)
    if words != ["DDD", "DDL", "DLD", "DLL", "LDD", "LDL", "LLD"]:
        raise AssertionError("unexpected B=2 length-3 loss words")
    if any("D" not in word for word in words):
        raise AssertionError("a contiguous B+1 request group can be fully lost")

    request_response_pairs = 0
    for request_word in words:
        delivered_request_copies = [index + 1 for index, value in enumerate(request_word)
                                    if value == "D"]
        accepted_copy = min(delivered_request_copies)
        for response_word in words:
            delivered_response_copies = [index + 1 for index, value in enumerate(response_word)
                                         if value == "D"]
            if not delivered_response_copies:
                raise AssertionError("a contiguous B+1 response group can be fully lost")
            request_response_pairs += 1
            yield_result = {
                "requestLossWord": request_word,
                "serverAcceptsCopyOrdinal": accepted_copy,
                "responseLossWord": response_word,
                "clientReceivesAtLeastOneAckCopy": True,
            }
            if yield_result["serverAcceptsCopyOrdinal"] not in delivered_request_copies:
                raise AssertionError("server accepted a lost request copy")
    return {
        "burstBoundPerDirection": BURST_BOUND,
        "copiesPerLogicalMessage": COPY_COUNT,
        "legalLength3LossWords": words,
        "requestAndResponseLossWordPairsChecked": request_response_pairs,
        "everyLogicalRequestHasAtLeastOneDeliveredCopy": True,
        "everyLogicalResponseHasAtLeastOneDeliveredCopy": True,
        "compositionalForContiguousGroups": True,
        "requiredOrdering": "each logical operation's three copies are contiguous in that direction's study-flow datagram stream",
    }


def read_observed_trial_times():
    if not TRIAL_TIME_INPUT.is_file():
        raise AssertionError("the bundled attempt3 timing projection is missing")
    payload = json.loads(TRIAL_TIME_INPUT.read_text(encoding="utf-8"))
    expected_ids = {
        "V3B0Q-NO_LOSS-C1",
        "V3B0Q-RESPONSE_DROP_2-C2",
        "V3B0Q-B2_COMPOSED_WORST-C3",
    }
    if not isinstance(payload, dict):
        raise AssertionError("attempt3 timing projection must be an object")
    source_digest = payload.get("sourceEvidenceSha256")
    if (not isinstance(source_digest, str) or len(source_digest) != 64 or
            any(char not in "0123456789abcdef" for char in source_digest)):
        raise AssertionError("attempt3 timing projection lacks a source evidence digest")
    rows = payload.get("trials")
    if not isinstance(rows, list) or len(rows) != 3:
        raise AssertionError("expected exactly three bundled attempt3 client trials")
    if any(not isinstance(row, dict) or set(row) != {"trialId", "trialElapsedNs"}
           for row in rows):
        raise AssertionError("attempt3 timing projection has an unexpected row shape")
    if {row["trialId"] for row in rows} != expected_ids:
        raise AssertionError("attempt3 timing projection trial identities differ")
    trials = []
    for row in rows:
        elapsed_ns = row["trialElapsedNs"]
        if isinstance(elapsed_ns, bool) or not isinstance(elapsed_ns, int) or elapsed_ns <= 0:
            raise AssertionError("attempt3 trialElapsedNs must be a positive integer")
        trials.append({"trialId": row["trialId"], "trialElapsedNs": elapsed_ns})
    return trials


def build_report():
    loss = verify_contiguous_burst_loss_bound()
    wire_max, wire_ledger_sha256, schema_sha256 = load_wire_payload_maxima()
    trial_count = 25
    phases = [
        phase_bound("BEGIN", 1, wire_max["beginRequest"], wire_max["beginAck"]),
        phase_bound("SAMPLE_BATCH", trial_count, wire_max["sampleRequest"], wire_max["sampleAck"]),
        phase_bound("COMMIT", 1, wire_max["commitRequest"], wire_max["commitAck"]),
        phase_bound("CERTIFICATE_GET", MAX_CERTIFICATE_CHUNKS, wire_max["certificateGet"], wire_max["certificateChunk"]),
    ]
    if tuple(item["phase"] for item in phases) != PHASE_NAMES:
        raise AssertionError("phase order drifted")
    if not all(item["strictlyBeforePhaseDeadline"] for item in phases):
        raise AssertionError("a candidate phase cannot meet the declared phase deadline")

    transfer_phase_deadline_total_ns = sum(PHASE_DEADLINES_NS[name] for name in PHASE_NAMES)
    abort_reserve_ns = PHASE_DEADLINE_NS
    observed_trials = read_observed_trial_times()
    observed_max_trial_ns = max(item["trialElapsedNs"] for item in observed_trials)
    candidate_observed_worst_ns = observed_max_trial_ns + transfer_phase_deadline_total_ns
    candidate_failure_terminal_worst_ns = candidate_observed_worst_ns + abort_reserve_ns
    if candidate_failure_terminal_worst_ns >= WORK_DEADLINE_NS:
        raise AssertionError("conservative attempt3 + transfer + abort projection exceeds work deadline")
    if WORK_DEADLINE_NS + abort_reserve_ns != TERMINAL_DEADLINE_NS:
        raise AssertionError("terminal reserve does not meet the fixed hard deadline")
    matrix_max_trial_projection_ns = QUALIFICATION_TRIAL_COUNT * TERMINAL_DEADLINE_NS
    if matrix_max_trial_projection_ns >= MATRIX_DEADLINE_NS:
        raise AssertionError("preregistered matrix hard-deadline projection exceeds matrix deadline")
    if MATRIX_DEADLINE_NS >= SERVER_SESSION_TIMEOUT_NS:
        raise AssertionError("server session timeout must exceed the matrix hard deadline")

    messages = {
        "beginRequestCopies": COPY_COUNT,
        "beginAckCopies": COPY_COUNT,
        "sampleRequestCopies": trial_count * COPY_COUNT,
        "sampleAckCopies": trial_count * COPY_COUNT,
        "commitRequestCopies": COPY_COUNT,
        "commitAckCopies": COPY_COUNT,
        "certificateGetRequestCopies": MAX_CERTIFICATE_CHUNKS * COPY_COUNT,
        "certificateChunkResponseCopies": MAX_CERTIFICATE_CHUNKS * COPY_COUNT,
    }
    total_datagrams = sum(messages.values())
    if total_datagrams != 1188:
        raise AssertionError("unexpected triplicate message budget")
    app_bytes = {
        "requestBytes": (COPY_COUNT * wire_max["beginRequest"] +
                         trial_count * COPY_COUNT * wire_max["sampleRequest"] +
                         COPY_COUNT * wire_max["commitRequest"] +
                         MAX_CERTIFICATE_CHUNKS * COPY_COUNT * wire_max["certificateGet"]),
        "responseBytes": (COPY_COUNT * wire_max["beginAck"] +
                          trial_count * COPY_COUNT * wire_max["sampleAck"] +
                          COPY_COUNT * wire_max["commitAck"] +
                          MAX_CERTIFICATE_CHUNKS * COPY_COUNT * wire_max["certificateChunk"]),
    }
    app_bytes["totalBytes"] = app_bytes["requestBytes"] + app_bytes["responseBytes"]
    ip_bytes = {
        "requestBytesAt48ByteHeader": app_bytes["requestBytes"] +
                                        (messages["beginRequestCopies"] + messages["sampleRequestCopies"] +
                                         messages["commitRequestCopies"] + messages["certificateGetRequestCopies"]) * IPV6_UDP_OVERHEAD_BYTES,
        "responseBytesAt48ByteHeader": app_bytes["responseBytes"] +
                                         (messages["beginAckCopies"] + messages["sampleAckCopies"] +
                                          messages["commitAckCopies"] + messages["certificateChunkResponseCopies"]) * IPV6_UDP_OVERHEAD_BYTES,
    }
    ip_bytes["totalBytes"] = ip_bytes["requestBytesAt48ByteHeader"] + ip_bytes["responseBytesAt48ByteHeader"]

    return {
        "study": "RDINP V3-B0 finalize transfer v3b2 global burst-loss/deadline model",
        "status": "PASS_FINITE_BURST_COMPOSITION_AND_CONDITIONAL_BUDGET_NOT_RUNTIME_QUALIFICATION",
        "model": {
            "requestAndResponseLossModel": "global per-direction study-flow datagram loss runs of at most B=2",
            "copies": COPY_COUNT,
            "copyOrdering": "three same-semantics datagrams contiguous per logical message; server emits exactly one contiguous three-copy ACK group on first acceptance",
            "duplicateHandling": "copyOrdinal is excluded from semantic digest; first accepted request copy commits semantic state once; the server emits one contiguous three-copy ACK group and does not re-evaluate request duplicates",
            "failureBehavior": "on any invalid response or deadline, enter ABORTING; send one bounded triplicate abort group inside the reserved terminalization window; if its ACK is not received, record terminal state as unconfirmed and fail the trial",
            "phaseExecution": {
                "mode": "BATCHED_PIPELINED_ONE_PHASE_RTT",
                "requestGroups": "send logical operation groups consecutively in deterministic order; copies 1,2,3 within each group are contiguous; do not wait one RTT between operations",
                "responseGroups": "server emits one contiguous ACK group for each first-accepted logical request; client correlates and collects responses until the single fixed absolute phase deadline",
                "sampleOrder": "sampleIndex 1..25 in order; all 25 request groups are emitted in SAMPLE_BATCH and all unique ACKs are collected within that same phase",
                "certificateGetOrder": "chunkIndex 0..chunkCount-1 in order after COMMIT_ACK; all GET groups are emitted and all unique chunks collected within one phase",
                "pathDelayAccounting": "one bounded request/response path traversal per batch phase, not one RTT per logical operation",
            },
            "perDirectionLossLemma": "no length-3 consecutive-copy group can be all lost when the maximum consecutive loss run is 2",
            "lossEnumeration": loss,
            "limitations": [
                "The burst guarantee is conditional on B=2 applying to the registered study-flow datagram stream and on copy groups remaining contiguous at the fault/capture point.",
                "B=2 does not bound packet delay; the separate one-way delay and endpoint-work caps must also hold.",
                "A process crash/restart is not recoverable within a transfer; boot identity changes invalidate the attempt and the server has a finite local lease.",
                "The mode is not host-qualified and does not establish any clock assumption or production WCET."
            ]
        },
        "frozenCandidateTimingParameters": {
            "probeRtoNs": RTO_NS,
            "probeMaxAttempts": 9,
            "probeTimingProfileIsUnchanged": True,
            "transferCopiesPerLogicalMessage": COPY_COUNT,
            "oneWayDelayBoundEachDirectionNs": ONE_WAY_DELAY_NS,
            "serverBatchValidationAndResponseWcetNs": SERVER_BATCH_WCET_NS,
            "clientDispatchValidationAndLedgerWcetNs": ENDPOINT_WORK_WCET_NS,
            "uplinkServiceFloorBps": CLIENT_UPLINK_BPS,
            "downlinkServiceFloorBps": SERVER_DOWNLINK_BPS,
            "udpIpv6BaseHeaderOverheadBytes": IPV6_UDP_OVERHEAD_BYTES,
            "effectivePmtuMinimumBytes": 1048,
            "datagramApplicationPayloadCapBytes": 1000,
            "phaseDeadlinesNs": PHASE_DEADLINES_NS,
            "maximumCertificateBytes": MAX_CERTIFICATE_BYTES,
            "certificateChunkRawBytes": CERTIFICATE_CHUNK_RAW_BYTES,
            "maximumCertificateChunks": MAX_CERTIFICATE_CHUNKS,
            "batchPhasesUsePerOperationStopAndWait": False,
            "phaseCount": len(phases),
            "qualificationTrialCount": QUALIFICATION_TRIAL_COUNT,
            "normalTransferPhaseDeadlineBudgetNs": transfer_phase_deadline_total_ns,
            "abortTerminalizationReserveNs": abort_reserve_ns,
            "workDeadlineNs": WORK_DEADLINE_NS,
            "hardPerCertificateTerminalDeadlineNs": TERMINAL_DEADLINE_NS,
            "matrixDeadlineNs": MATRIX_DEADLINE_NS,
            "serverSessionTimeoutNs": SERVER_SESSION_TIMEOUT_NS
        },
        "phaseBounds": phases,
        "transferMessageCountPerTrial": messages,
        "transferDatagramCountPerTrial": total_datagrams,
        "wireVectorLedger": {
            "path": str(WIRE_LEDGER),
            "sha256": wire_ledger_sha256,
            "schemaSha256": schema_sha256,
            "maximumPayloadBytes": max(wire_max.values()),
            "perMessageMaximumCanonicalUtf8Bytes": wire_max,
            "status": "SCHEMA_VALID_LOCAL_CANONICAL_VECTORS_NOT_CROSS_RUNTIME_VERIFIED",
        },
        "wireByteUpperBoundPerTrial": {
            "applicationBytes": app_bytes,
            "ipBytesAt48ByteHeadersOnly": ip_bytes,
            "l2TunnelAndQueueOverheadIncluded": False,
            "failedTrialAbortDatagramsAtMost": 6,
            "failedTrialAbortApplicationBytesUpperBound": 3 * wire_max["abortRequest"] + 3 * wire_max["abortAck"]
        },
        "observedAttempt3TimingProjection": {
            "source": str(TRIAL_TIME_INPUT),
            "trials": observed_trials,
            "observedWorstTrialNs": observed_max_trial_ns,
            "candidateNormalWorstPlusFourPhaseDeadlinesNs": candidate_observed_worst_ns,
            "candidateFailureWorstPlusAbortReserveNs": candidate_failure_terminal_worst_ns,
            "workDeadlineSlackNs": WORK_DEADLINE_NS - candidate_failure_terminal_worst_ns,
            "normalPhaseBoundProjectionMs": round(sum(item["conditionalCompletionBoundNs"] for item in phases) / 1_000_000, 6),
            "observedThreeTrialSumNs": sum(item["trialElapsedNs"] for item in observed_trials),
            "preregisteredMatrixHardDeadlineProjectionNs": matrix_max_trial_projection_ns,
            "matrixDeadlineSlackNs": MATRIX_DEADLINE_NS - matrix_max_trial_projection_ns,
            "isWorstCaseExecutionProof": False
        },
        "checks": {
            "every_phase_bound_strictly_before_its_declared_deadline": all(item["strictlyBeforePhaseDeadline"] for item in phases),
            "maximum_65k_certificate_get_batch_strictly_before_1000ms": phases[-1]["strictlyBeforePhaseDeadline"],
            "preregistered_15_trial_hard_deadline_projection_below_300s": matrix_max_trial_projection_ns < MATRIX_DEADLINE_NS,
            "server_session_exceeds_matrix_deadline": MATRIX_DEADLINE_NS < SERVER_SESSION_TIMEOUT_NS,
            "three_copy_per_direction_delivery_under_registered_burst_bound": True,
            "protocol_cap_requires_no_ip_fragmentation": True
        }
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="optional new output path; refuses overwrite")
    args = parser.parse_args(argv)
    report = build_report()
    rendered = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as stream:
            stream.write(rendered)
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError, AssertionError) as error:
        sys.stderr.write("v3b2 finalize burst/deadline model failed: %s\n" % error)
        sys.exit(1)

