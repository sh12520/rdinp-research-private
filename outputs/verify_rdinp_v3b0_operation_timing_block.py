#!/usr/bin/env python3
"""Recompute candidate D/Rmax observations for one independent operation block.

The verifier validates a derived record, timing arithmetic, source-file bindings
to a byte-verified manifest, and block-level thresholds. It deliberately does
not parse the referenced raw event ledgers or qualify a host.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

import verify_rdinp_v3b0_timing_evidence_manifest as manifest_verifier


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-block-evidence.schema.json"
INVENTORY_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
PROFILE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
PREREG_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DECIMAL_NS_RE = re.compile(r"^(0|[1-9][0-9]{0,19})$")
ROLE_TO_MANIFEST_ROLE = {
    "CLIENT_EVENT_LOG": "client_event_log",
    "SERVER_EVENT_LOG": "server_event_log",
    "RELAY_EVENT_LOG": "relay_event_log",
    "PACKET_CAPTURE": "packet_capture",
}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _manifest_index_from_verified_root(root, expected_sha256):
    check = manifest_verifier.verify_evidence_root(root, expected_sha256)
    if not check["valid"]:
        return None, check, ["evidence manifest verification failed: %s" % "; ".join(check["errors"])]
    manifest_path = Path(root) / manifest_verifier.MANIFEST_NAME
    raw = manifest_path.read_bytes()
    if sha256_bytes(raw) != check["manifestSha256"]:
        return None, check, ["evidence manifest changed after byte verification"]
    document = json.loads(raw.decode("utf-8"))
    return dict((item["path"], item) for item in document["files"]), check, []


def evaluate_block(record, claim, profile, inventory, manifest_index,
                   profile_sha256, preregistration_sha256, inventory_sha256):
    """Return an explicit block outcome; failures remain in the denominator."""
    schema = load_json(SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    schema_errors = list(Draft202012Validator(schema).iter_errors(record))
    errors = ["schema: %s" % error.message for error in schema_errors]
    violations = []
    metrics = {
        "observedRetryDispatchLagNs": None,
        "observedSuccessfulResponseLatencyNs": None,
        "attemptCount": None,
    }
    if errors:
        return _result(False, False, errors, violations, metrics, None)

    family_by_id = {row["operationClassId"]: row for row in inventory["operationFamilies"]}
    operation_id = record["operationClassId"]
    family = family_by_id.get(operation_id)
    if family is None:
        errors.append("operationClassId is absent from the bound inventory")
    else:
        expected_initiator = "CLIENT" if family["initiator"] == "client_to_server" else "SERVER"
        if record["initiator"] != expected_initiator:
            errors.append("initiator does not match operation inventory")

    for field in ("claimId", "operationClassId", "runtimeStratumId", "initiator", "claimMetric"):
        if record.get(field) != claim.get(field):
            errors.append("record/registered claim mismatch: %s" % field)
    if record.get("timingProfileSha256") != profile_sha256:
        errors.append("timing profile digest mismatch")
    if record.get("preregistrationSha256") != preregistration_sha256:
        errors.append("preregistration digest mismatch")
    if record.get("operationInventorySha256") != inventory_sha256:
        errors.append("operation inventory digest mismatch")

    try:
        rto = int(profile["rtoNs"])
        max_attempts = int(profile["maxAttempts"])
        d_cap = int(claim["maxRetryDispatchLagNs"])
        rmax_cap = int(claim["maxSuccessfulResponseLatencyNs"])
        claim_rto = int(claim["rtoNs"])
        if (rto != claim_rto or d_cap != int(profile["maxRetryDispatchLagNs"]) or
                rmax_cap != int(profile["maxSuccessfulResponseLatencyNs"])):
            errors.append("registered RTO/D/Rmax do not match the bound timing profile")
        if 8 * d_cap + rmax_cap >= rto:
            errors.append("registered timing caps violate the strict A=9 budget 8D+Rmax<RTO")
        minimum_retry_transitions = claim.get("minimumRetryTransitions")
        if (not isinstance(minimum_retry_transitions, int) or isinstance(minimum_retry_transitions, bool) or
                minimum_retry_transitions < 0 or minimum_retry_transitions > max_attempts - 1):
            errors.append("minimumRetryTransitions must be an integer in [0, A-1]")
        elif claim.get("claimMetric") in ("JOINT_D_AND_RMAX", "RETRY_DISPATCH_LAG") and minimum_retry_transitions < 1:
            errors.append("joint/dispatch claim must preregister a positive retry-transition count per block")
    except (KeyError, TypeError, ValueError):
        return _result(False, False, errors + ["invalid registered timing parameters"], violations, metrics, None)

    refs = record["sourceReferences"]
    refs_by_role = {}
    for ref in refs:
        if ref["role"] in refs_by_role:
            errors.append("duplicate source reference role: %s" % ref["role"])
        refs_by_role[ref["role"]] = ref
    required_roles = {"CLIENT_EVENT_LOG", "SERVER_EVENT_LOG"}
    if not required_roles.issubset(set(refs_by_role)):
        errors.append("both client and server event ledgers are required")
    initiator_role = record["initiator"] + "_EVENT_LOG"
    peer_role = "SERVER_EVENT_LOG" if record["initiator"] == "CLIENT" else "CLIENT_EVENT_LOG"
    initiator_ref = refs_by_role.get(initiator_role)
    peer_ref = refs_by_role.get(peer_role)
    if manifest_index is None:
        errors.append("source references are not resolved against a byte-verified manifest")
    else:
        for ref in refs:
            item = manifest_index.get(ref["path"])
            if item is None:
                errors.append("source path is not present in verified manifest: %s" % ref["path"])
                continue
            if item.get("sha256") != ref["sha256"]:
                errors.append("source reference digest differs from manifest: %s" % ref["path"])
            if item.get("role") != ROLE_TO_MANIFEST_ROLE[ref["role"]]:
                errors.append("source role differs from manifest role: %s" % ref["path"])

    attempts = record["sendAttempts"]
    metrics["attemptCount"] = len(attempts)
    attempt_map = {}
    previous_send = None
    previous_event_sequence = -1
    dispatch_values = []
    initiator_record_ids = set(initiator_ref["recordIds"]) if initiator_ref else set()
    peer_record_ids = set(peer_ref["recordIds"]) if peer_ref else set()
    for index, item in enumerate(attempts):
        expected_attempt = index + 1
        if item["messageAttempt"] != expected_attempt:
            errors.append("messageAttempt values must be contiguous starting at 1")
        if item["initiatorEventSequence"] <= previous_event_sequence:
            errors.append("initiator event sequence is not strictly increasing across sends")
        previous_event_sequence = item["initiatorEventSequence"]
        if initiator_ref and item["initiatorEventRecordId"] not in initiator_record_ids:
            errors.append("send event ID is absent from the initiator ledger reference")
        peer_request_id = item["peerRequestEventRecordId"]
        if peer_request_id is not None and peer_ref and peer_request_id not in peer_record_ids:
            errors.append("peer request event ID is absent from the peer ledger reference")
        send_ns = int(item["sendtoReturnMonoNs"])
        attempt_map[item["messageAttempt"]] = item
        if previous_send is None:
            if send_ns != int(record["operationStartMonoNs"]):
                errors.append("operationStartMonoNs must equal first sendtoReturnMonoNs")
        else:
            delta = send_ns - previous_send - rto
            dispatch_values.append(delta)
            if delta < 0:
                violations.append("retry was dispatched before the prior RTO deadline")
            elif delta > d_cap:
                violations.append("retry dispatch lag exceeded the registered cap")
        if send_ns >= int(record["operationDeadlineMonoNs"]):
            violations.append("send attempt occurred at or after the immutable operation deadline")
        if previous_send is not None and send_ns <= previous_send:
            errors.append("sendtoReturnMonoNs must strictly increase between attempts")
        previous_send = send_ns
    if dispatch_values:
        metrics["observedRetryDispatchLagNs"] = str(max(dispatch_values))
    minimum_retry_transitions = claim.get("minimumRetryTransitions", 0)
    if isinstance(minimum_retry_transitions, int) and len(dispatch_values) < minimum_retry_transitions:
        violations.append("observed retry transitions are fewer than the preregistered per-block minimum")

    expected_start = int(record["operationStartMonoNs"])
    expected_deadline = expected_start + max_attempts * rto
    if int(record["operationDeadlineMonoNs"]) != expected_deadline:
        errors.append("operation deadline differs from immutable start+A*RTO")

    accepted = record["acceptedResponse"]
    if record["terminalState"] == "FAILED":
        violations.append("operation ended without an accepted valid response: %s" % record["failureCode"])
    else:
        if record["terminalSemantic"] not in claim.get("allowedTerminalSemantics", []):
            violations.append("terminal semantic is not allowed by the preregistered claim")
        if accepted is not None:
            response_attempt = accepted["responseToAttempt"]
            sent = attempt_map.get(response_attempt)
            if sent is None:
                errors.append("accepted response points to an unsent attempt")
            else:
                if accepted["requestPayloadSha256"] != sent["requestPayloadSha256"]:
                    errors.append("accepted response request digest does not match its attempt")
                receive_ns = int(accepted["receiveMonoNs"])
                decision_ns = int(accepted["semanticDecisionMonoNs"])
                if decision_ns < receive_ns:
                    errors.append("semantic decision precedes receive return")
                latency = decision_ns - int(sent["sendtoReturnMonoNs"])
                metrics["observedSuccessfulResponseLatencyNs"] = str(latency)
                if latency < 0:
                    errors.append("response semantic decision precedes matched send")
                matched_deadline = min(int(sent["sendtoReturnMonoNs"]) + rto,
                                       int(record["operationDeadlineMonoNs"]))
                if decision_ns >= matched_deadline:
                    violations.append("response was accepted at or after the strict attempt/deadline cutoff")
                if latency > rmax_cap:
                    violations.append("successful-response latency exceeded the registered Rmax cap")
                if accepted["initiatorEventSequence"] <= previous_event_sequence:
                    errors.append("accepted response does not follow all send events in initiator event order")
                if initiator_ref and accepted["initiatorEventRecordId"] not in initiator_record_ids:
                    errors.append("response receive event ID is absent from initiator ledger reference")
                if accepted["peerResponseEventRecordId"] not in peer_record_ids:
                    errors.append("peer response event ID is absent from peer ledger reference")
                if sent["peerRequestEventRecordId"] is None:
                    errors.append("matched response has no peer request event reference")
        if accepted is None:
            violations.append("completed operation has no accepted response record")

    if claim.get("claimMetric") == "RETRY_DISPATCH_LAG" and not dispatch_values:
        violations.append("retry-dispatch claim has no observed retry")
    if claim.get("claimMetric") == "SUCCESSFUL_RESPONSE_LATENCY" and metrics["observedSuccessfulResponseLatencyNs"] is None:
        violations.append("successful-response-latency claim has no successful response observation")

    evaluable = not errors
    claim_pass = evaluable and not violations
    return _result(evaluable, claim_pass, errors, violations, metrics,
                   manifest_index is not None and not any("manifest" in error or "source path" in error or "source reference digest" in error for error in errors))


def _result(evaluable, claim_pass, errors, violations, metrics, ledger_bindings_resolved):
    return {
        "evaluable": bool(evaluable),
        "claimPass": bool(claim_pass),
        "countAsViolation": not bool(claim_pass),
        "errors": errors,
        "violations": violations,
        "metrics": metrics,
        "ledgerFileBindingsResolvedAgainstVerifiedManifest": bool(ledger_bindings_resolved),
        "registeredClaimBoundToPreregistration": False,
        "rawEventContentCrossChecked": False,
        "hostEvidenceQualified": False,
        "scope": "ONE_BLOCK_TIMING_RECOMPUTATION_ONLY; successful response latency ends at semantic decision; claim JSON is not extracted from or verified against preregistration; no raw-event semantic join and no host qualification",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True)
    parser.add_argument("--claim", required=True, help="Frozen report claim-unit object as a JSON file")
    parser.add_argument("--evidence-root", required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--profile", default=str(PROFILE_PATH))
    parser.add_argument("--inventory", default=str(INVENTORY_PATH))
    parser.add_argument("--preregistration", default=str(PREREG_PATH))
    args = parser.parse_args()
    record = load_json(args.record)
    claim = load_json(args.claim)
    profile = load_json(args.profile)
    inventory = load_json(args.inventory)
    manifest_index, manifest_check, manifest_errors = _manifest_index_from_verified_root(
        args.evidence_root, args.expected_manifest_sha256
    )
    result = evaluate_block(
        record, claim, profile, inventory, manifest_index,
        sha256_file(args.profile), sha256_file(args.preregistration), sha256_file(args.inventory)
    )
    if manifest_errors:
        result["evaluable"] = False
        result["claimPass"] = False
        result["countAsViolation"] = True
        result["errors"] = manifest_errors + result["errors"]
        result["ledgerFileBindingsResolvedAgainstVerifiedManifest"] = False
    result["manifestVerification"] = {
        "valid": manifest_check["valid"],
        "manifestSha256": manifest_check["manifestSha256"],
        "hostEvidenceQualified": False,
        "registeredClaimBoundToPreregistration": False,
    }
    print(json.dumps(result, sort_keys=True))
    return 0 if result["evaluable"] else 1


if __name__ == "__main__":
    sys.exit(main())
