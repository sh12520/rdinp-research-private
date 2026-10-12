#!/usr/bin/env python3
"""Build one block candidate directly from manifest-bound endpoint ledgers.

Synthetic candidate only. It verifies byte bindings, parses/reduces the
initiator ledger, performs exact endpoint pairing, and feeds derived fields to
the block verifier. It does not bind claim content to preregistration or
qualify a host/network.
"""
from __future__ import print_function

import hashlib
import json
from pathlib import Path

import join_rdinp_v3b0_endpoint_operation_ledgers as endpoint_joiner
import reduce_rdinp_v3b0_operation_timing_ledger as operation_reducer
import verify_rdinp_v3b0_operation_timing_block as block_verifier
import verify_rdinp_v3b0_timing_event_ledger as ledger_verifier
import aggregate_rdinp_v3b0_block_plan as claim_registry_verifier


ROOT = Path(__file__).resolve().parent
PROFILE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json"
PROFILE_SCHEMA_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json"
INVENTORY_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
PREREGISTRATION_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"
BLOCK_SCHEMA_PATH = ROOT / "rdinp-v3b0-operation-timing-block-evidence.schema.json"


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _claim_input_sha256(claim):
    raw = json.dumps(claim, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    return _sha256(raw)


def _event_id(row):
    return "%s:%s" % (row["recordIndex"], row["recordSha256"])


def _fail(errors, manifest_verification=None, operation_reduction=None, endpoint_join=None):
    return {
        "evaluable": False,
        "errors": list(errors),
        "blockRecord": None,
        "blockEvaluation": None,
        "manifestVerification": manifest_verification,
        "operationReduction": operation_reduction,
        "endpointJoin": endpoint_join,
        "rawEventContentCrossChecked": False,
        "claimInputSha256": None,
        "claimRegistrySha256": None,
        "hostEvidenceQualified": False,
        "scope": "RAW_LEDGER_TO_BLOCK_CANDIDATE_ONLY; claim input digest absent on failure; no host/network qualification",
    }


def _load_rows(raw):
    return [json.loads(line.decode("utf-8")) for line in raw[:-1].split(b"\n")]


def _record_sequence(event_id):
    return int(event_id.split(":", 1)[0])


def build_block_from_ledgers(evidence_root, expected_manifest_sha256,
                             client_path, server_path, logical_operation_id,
                             claim, profile=None, inventory=None):
    """Build and evaluate one schema-v2 block from exact raw ledger bytes."""
    root = Path(evidence_root)
    try:
        claim_input_sha = _claim_input_sha256(claim)
    except (TypeError, ValueError):
        return _fail(["claim input is not canonical JSON"])
    pinned_profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    pinned_inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    if profile is not None and profile != pinned_profile:
        return _fail(["supplied timing profile differs from hash-bound local profile"])
    if inventory is not None and inventory != pinned_inventory:
        return _fail(["supplied inventory differs from hash-bound local inventory"])
    profile = pinned_profile
    inventory = pinned_inventory
    profile_sha = block_verifier.sha256_file(PROFILE_PATH)
    prereg_sha = block_verifier.sha256_file(PREREGISTRATION_PATH)
    inventory_sha = block_verifier.sha256_file(INVENTORY_PATH)
    profile_schema_sha = block_verifier.sha256_file(PROFILE_SCHEMA_PATH)

    manifest_result = block_verifier.manifest_verifier.verify_evidence_root(
        root, expected_manifest_sha256
    )
    if not manifest_result["valid"]:
        return _fail(["evidence manifest verification failed: %s" % "; ".join(manifest_result["errors"])],
                     manifest_result)
    manifest_path = root / block_verifier.manifest_verifier.MANIFEST_NAME
    manifest_raw = manifest_path.read_bytes()
    if _sha256(manifest_raw) != expected_manifest_sha256:
        return _fail(["manifest bytes changed after verification"], manifest_result)
    manifest = json.loads(manifest_raw.decode("utf-8"))

    expected_bindings = {
        "preregistrationSha256": prereg_sha,
        "timingProfileSha256": profile_sha,
        "timingProfileSchemaSha256": profile_schema_sha,
        "operationInventorySha256": inventory_sha,
    }
    binding_errors = ["manifest %s does not bind current source" % name
                      for name, digest in expected_bindings.items()
                      if manifest["sourceBindings"].get(name) != digest]
    if binding_errors:
        return _fail(binding_errors, manifest_result)

    manifest_index, verified_manifest, manifest_errors = block_verifier._manifest_index_from_verified_root(
        root, expected_manifest_sha256
    )
    if manifest_errors:
        return _fail(manifest_errors, manifest_result)
    client_entry = manifest_index.get(client_path)
    server_entry = manifest_index.get(server_path)
    if client_entry is None or client_entry.get("role") != "client_event_log":
        return _fail(["client ledger path is not bound as client_event_log"], manifest_result)
    if server_entry is None or server_entry.get("role") != "server_event_log":
        return _fail(["server ledger path is not bound as server_event_log"], manifest_result)
    if client_path == server_path:
        return _fail(["client and server ledger paths must differ"], manifest_result)
    client_file = root.joinpath(*client_path.split("/"))
    server_file = root.joinpath(*server_path.split("/"))
    client_raw = client_file.read_bytes()
    server_raw = server_file.read_bytes()
    if _sha256(client_raw) != client_entry["sha256"] or _sha256(server_raw) != server_entry["sha256"]:
        return _fail(["ledger bytes differ from verified manifest entries"], manifest_result)

    join_result = endpoint_joiner.join_endpoint_ledgers(
        client_raw, server_raw, logical_operation_id, inventory,
        claim.get("operationClassId")
    )
    if not join_result["evaluable"]:
        return _fail(["endpoint identity/content join failed: %s" % "; ".join(join_result["errors"])],
                     manifest_result, endpoint_join=join_result)
    if not join_result["endpointRecordPairingComplete"]:
        return _fail(["endpoint packet records are unmatched; cause remains unknown and block will not be synthesized"],
                     manifest_result, endpoint_join=join_result)

    identity = join_result["sharedOperationIdentity"]
    if manifest["studyRunId"] != identity["studyRunId"]:
        return _fail(["manifest studyRunId differs from endpoint ledger identity"], manifest_result,
                     endpoint_join=join_result)
    if manifest["attemptOrdinal"] != identity["attemptOrdinal"]:
        return _fail(["manifest attemptOrdinal differs from endpoint ledger identity"], manifest_result,
                     endpoint_join=join_result)

    family = next((item for item in inventory["operationFamilies"]
                   if item["operationClassId"] == identity["operationClassId"]), None)
    if family is None:
        return _fail(["operation family is absent from inventory"], manifest_result,
                     endpoint_join=join_result)
    initiator_role = "CLIENT" if family["initiator"] == "client_to_server" else "SERVER"
    initiator_raw = client_raw if initiator_role == "CLIENT" else server_raw
    peer_raw = server_raw if initiator_role == "CLIENT" else client_raw
    initiator_path = client_path if initiator_role == "CLIENT" else server_path
    peer_path = server_path if initiator_role == "CLIENT" else client_path
    initiator_manifest_role = "CLIENT_EVENT_LOG" if initiator_role == "CLIENT" else "SERVER_EVENT_LOG"
    peer_manifest_role = "SERVER_EVENT_LOG" if initiator_role == "CLIENT" else "CLIENT_EVENT_LOG"

    reduction = operation_reducer.reduce_operation_ledger(
        initiator_raw, logical_operation_id, profile
    )
    if not reduction["evaluable"]:
        return _fail(["initiator operation reduction failed: %s" % "; ".join(reduction["errors"])],
                     manifest_result, reduction, join_result)
    reduced = reduction["reducedOperation"]

    initiator_rows = _load_rows(initiator_raw)
    peer_rows = _load_rows(peer_raw)
    by_id = dict((_event_id(row), row) for row in initiator_rows + peer_rows)
    initiator_operation_rows = [row for row in initiator_rows
                                if row.get("logicalOperationId") == logical_operation_id]
    peer_operation_rows = [row for row in peer_rows
                           if row.get("logicalOperationId") == logical_operation_id]
    request_peer_ids = {}
    response_peer_ids = {}
    for pair in join_result["matchedPairs"]:
        # Resolve event roles from their parsed message types, never timestamps.
        left = by_id.get(pair["initiatorEventRecordId"])
        right = by_id.get(pair["peerEventRecordId"])
        if left is None or right is None:
            return _fail(["join result references an event ID absent from raw ledgers"],
                         manifest_result, reduction, join_result)
        if left["messageType"] == family["requestType"]:
            request_peer_ids[left["messageAttempt"]] = pair["peerEventRecordId"]
        elif left["messageType"] == family["responseType"]:
            response_peer_ids[left["responseToAttempt"]] = pair["peerEventRecordId"]
        else:
            return _fail(["join result contains an unexpected initiator-side message type"],
                         manifest_result, reduction, join_result)

    send_attempt_records = []
    for item in reduced["sendAttempts"]:
        attempt = item["messageAttempt"]
        peer_request_id = request_peer_ids.get(attempt)
        if peer_request_id is None:
            return _fail(["a successful request send has no exact peer-receive pairing"],
                         manifest_result, reduction, join_result)
        send_attempt_records.append({
            "messageAttempt": attempt,
            "sendtoReturnMonoNs": item["sendtoReturnMonoNs"],
            "initiatorEventRecordId": item["eventRecordId"],
            "initiatorEventSequence": _record_sequence(item["eventRecordId"]),
            "requestPayloadSha256": item["requestPayloadSha256"],
            "peerRequestEventRecordId": peer_request_id,
        })

    accepted_response_record = None
    accepted = reduced["acceptedResponse"]
    if accepted is not None:
        peer_response_id = response_peer_ids.get(accepted["responseToAttempt"])
        if peer_response_id is None:
            return _fail(["accepted response has no exact peer-send pairing"],
                         manifest_result, reduction, join_result)
        response_event = by_id.get(accepted["initiatorEventRecordId"])
        if response_event is None or not response_event.get("accepted"):
            return _fail(["reduced accepted response does not resolve to an accepted raw event"],
                         manifest_result, reduction, join_result)
        accepted_response_record = {
            "responseToAttempt": accepted["responseToAttempt"],
            "receiveMonoNs": accepted["receiveMonoNs"],
            "semanticDecisionMonoNs": accepted["semanticDecisionMonoNs"],
            "initiatorEventRecordId": accepted["initiatorEventRecordId"],
            "initiatorEventSequence": _record_sequence(accepted["initiatorEventRecordId"]),
            "peerResponseEventRecordId": peer_response_id,
            "requestPayloadSha256": accepted["requestPayloadSha256"],
            "responsePayloadSha256": accepted["responsePayloadSha256"],
            "identityMatched": True,
            "semanticValidated": True,
        }

    record = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "recordType": "OPERATION_TIMING_BLOCK",
        "recordVersion": "rdinp-v3b0-operation-timing-block-v2",
        "protocolVersion": "v3b0q-qualification-v3",
        "studyRunId": identity["studyRunId"],
        "attemptOrdinal": identity["attemptOrdinal"],
        "independentBlockId": identity["independentBlockId"],
        "runtimeStratumId": identity["runtimeStratumId"],
        "claimId": claim["claimId"],
        "operationClassId": identity["operationClassId"],
        "initiator": initiator_role,
        "logicalOperationId": logical_operation_id,
        "claimMetric": claim["claimMetric"],
        "timingProfileSha256": profile_sha,
        "preregistrationSha256": prereg_sha,
        "operationInventorySha256": inventory_sha,
        "initiatorClockDomainId": reduced["identity"]["localClockDomainId"],
        "operationStartMonoNs": reduced["operationStartMonoNs"],
        "operationDeadlineMonoNs": reduced["operationDeadlineMonoNs"],
        "sourceReferences": [
            {"role": initiator_manifest_role, "path": initiator_path,
             "sha256": _sha256(initiator_raw),
             "recordIds": reduced["sourceEventRecordIds"]},
            {"role": peer_manifest_role, "path": peer_path,
             "sha256": _sha256(peer_raw),
             "recordIds": [_event_id(row) for row in peer_operation_rows]},
        ],
        "sendAttempts": send_attempt_records,
        "terminalState": reduced["terminal"]["state"],
        "terminalSemantic": reduced["terminal"]["semantic"],
        "failureCode": reduced["terminal"]["semantic"] if reduced["terminal"]["state"] == "FAILED" else None,
        "acceptedResponse": accepted_response_record,
    }
    block_eval = block_verifier.evaluate_block(
        record, claim, profile, inventory, manifest_index,
        profile_sha, prereg_sha, inventory_sha
    )
    return {
        "evaluable": block_eval["evaluable"],
        "errors": block_eval["errors"],
        "blockRecord": record,
        "blockEvaluation": block_eval,
        "manifestVerification": {
            "valid": manifest_result["valid"],
            "manifestSha256": manifest_result["manifestSha256"],
            "runIdentityMatched": True,
            "sourceBindingsMatched": True,
            "sourcePackageBindingIndependentlyResolved": False,
        },
        "operationReduction": reduction,
        "endpointJoin": join_result,
        "rawEventContentCrossChecked": block_eval["evaluable"],
        "claimInputSha256": claim_input_sha,
        "claimRegistrySha256": None,
        "hostEvidenceQualified": False,
        "scope": "ONE_BLOCK_BUILT_FROM_MANIFEST_BOUND_SYNTHETIC_ENDPOINT_LEDGERS; claim input digest is exposed for comparison with an independently hash-bound registry; no PCAP/loss attribution or host qualification",
    }


def resolve_claim_from_registry(registry_raw, expected_registry_sha256, claim_id):
    """Resolve one claim only from exact, externally hash-pinned frozen registry bytes."""
    registry_sha = _sha256(registry_raw)
    if not claim_registry_verifier._is_sha(expected_registry_sha256):
        return None, registry_sha, None, ["expected registry SHA-256 is invalid"]
    if registry_sha != expected_registry_sha256:
        return None, registry_sha, None, ["registry exact-byte SHA-256 mismatch"]
    try:
        registry = claim_registry_verifier._decode_json(registry_raw, "frozen claim registry JSON")
    except claim_registry_verifier.AggregationError as error:
        return None, registry_sha, None, [str(error)]
    errors = claim_registry_verifier._validate_claim_registry(registry)
    if errors:
        return None, registry_sha, registry.get("sourcePreregistrationSha256"), errors
    matches = [claim for claim in registry["claims"] if claim.get("claimId") == claim_id]
    if len(matches) != 1:
        return None, registry_sha, registry["sourcePreregistrationSha256"], ["claimId must resolve to exactly one registered claim"]
    return matches[0], registry_sha, registry["sourcePreregistrationSha256"], []


def build_block_from_registered_registry(evidence_root, expected_manifest_sha256,
                                         client_path, server_path, logical_operation_id,
                                         registry_raw, expected_registry_sha256, claim_id,
                                         profile=None, inventory=None):
    """Resolve the block claim from pinned registry bytes, then build the block."""
    claim, registry_sha, source_preregistration_sha, registry_errors = resolve_claim_from_registry(
        registry_raw, expected_registry_sha256, claim_id
    )
    if registry_errors:
        return _fail(["registered claim resolution failed: %s" % "; ".join(registry_errors)])
    current_preregistration_sha = block_verifier.sha256_file(PREREGISTRATION_PATH)
    if source_preregistration_sha != current_preregistration_sha:
        return _fail(["claim registry source preregistration SHA-256 differs from the builder's bound preregistration"])
    result = build_block_from_ledgers(
        evidence_root, expected_manifest_sha256, client_path, server_path,
        logical_operation_id, claim, profile=profile, inventory=inventory
    )
    result["claimRegistrySha256"] = registry_sha
    return result
