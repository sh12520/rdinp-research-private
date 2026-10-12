#!/usr/bin/env python3
"""Build a closed, synthetic per-operation timing profile registry candidate."""
from __future__ import print_function

import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
INVENTORY = HERE / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
PREREG = HERE / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"
INTERFACE = HERE / "rdinp-v3b0-clock-qualification-v3-interface-draft.md"
ATTEMPT_MAP = HERE / "rdinp-v3b0-message-attempt-reference-map-v1-20260924.json"
SCHEMA = HERE / "rdinp-v3b0-operation-timing-profile-registry-v2.schema.json"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-operation-timing-profile-registry-v2-20260924.json"

ORDINARY = set(["certificate_start", "probe", "trial_finish", "matrix_finish", "finalize_begin",
                "finalize_sample", "finalize_commit", "candidate_get", "transfer_chunk", "candidate_received"])
FRESHNESS = set(["lifecycle_observe", "candidate_activate"])
RTO_CONFIG = {
    "ORDINARY_250MS_CANDIDATE": 250_000_000,
    "FRESHNESS_CRITICAL_80MS_CANDIDATE": 80_000_000,
}


def sha256(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_registry(inventory, prereg_text, interface_text, attempt_map, schema):
    rows = inventory.get("operationFamilies")
    expected_ids = ORDINARY | FRESHNESS
    actual_ids = [row.get("operationClassId") for row in rows] if isinstance(rows, list) else []
    if set(actual_ids) != expected_ids or len(actual_ids) != len(expected_ids):
        raise ValueError("timing-claim inventory must contain the exact 12 registered operation families")
    ordinary_row = next((line for line in prereg_text.splitlines()
                         if line.startswith("| ordinary |")), "")
    freshness_row = next((line for line in prereg_text.splitlines()
                          if line.startswith("| freshness-critical |")), "")
    if "MATRIX_FINISH" not in ordinary_row:
        raise ValueError("MATRIX_FINISH must be explicitly listed in the ordinary RTO row")
    if not all(token in ordinary_row for token in ("START", "PROBE", "TRIAL_FINISH", "MATRIX_FINISH")):
        raise ValueError("ordinary profile row is missing a registered operation name")
    if not all(token in freshness_row for token in ("CANDIDATE_ACTIVATE", "生命周期 observation")):
        raise ValueError("freshness-critical profile row is incomplete")
    if "matrix finish 往返 2250 ms" not in prereg_text:
        raise ValueError("matrix finish budget and ordinary RTO row must be reconciled")
    attempt_messages = attempt_map.get("messages", [])
    attempt_map_types = [row.get("messageType") for row in attempt_messages]
    expected_message_types = set()
    for family in rows:
        expected_message_types.add(family["requestType"])
        expected_message_types.add(family["responseType"])
    if len(attempt_map_types) != 24 or len(set(attempt_map_types)) != 24 or set(attempt_map_types) != expected_message_types:
        raise ValueError("attempt reference map must cover the exact 24 unique inventoried wire message types")
    for schema_name, expected_digest in attempt_map.get("sourceSchemaSha256", {}).items():
        schema_path = HERE / schema_name
        if not schema_path.is_file() or sha256(schema_path) != expected_digest:
            raise ValueError("attempt reference map does not match current message schema bytes: " + schema_name)
    families = []
    for family in rows:
        operation_id = family["operationClassId"]
        if operation_id in ORDINARY:
            profile_id = "ORDINARY_250MS_CANDIDATE"
        else:
            profile_id = "FRESHNESS_CRITICAL_80MS_CANDIDATE"
        rto_ns = RTO_CONFIG[profile_id]
        if family["requestType"] not in attempt_map_types or family["responseType"] not in attempt_map_types:
            raise ValueError("operation family has a message absent from the attempt reference map: " + operation_id)
        families.append({
            "operationClassId": operation_id,
            "initiator": family["initiator"],
            "requestType": family["requestType"],
            "responseType": family["responseType"],
            "rtoProfileId": profile_id,
            "rtoAssignmentBasis": "EXPLICIT_PREREGISTRATION_TABLE_ROW",
            "rtoNsCandidate": str(rto_ns),
            "maxAttemptsCandidate": 9,
            "operationDeadlineCapNsCandidate": str(9 * rto_ns),
            "protocolCompletionEndpoint": "UNRESOLVED_D11",
            "timingClaimEndpoint": "SEMANTIC_DECISION",
            "maxRetryDispatchLagNs": None,
            "maxSemanticResponseLatencyNs": None,
            "maxSemanticToTerminalLatchLatencyNs": None,
            "strictA9ProtocolCompletionGate": "BLOCKED_D11_AND_UNPROVEN_D_R",
            "hostBoundEvidenceStatus": "UNPROVEN_NO_HOST_BOUND",
            "qualificationEligible": False,
        })
    registry = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://rdinp.example/profiles/v3b0-operation-timing-profile-registry-v1.json",
        "registryId": "RDINP-V3B0-PER-OPERATION-TIMING-PROFILE-REGISTRY-V2",
        "registryVersion": "rdinp-v3b0-operation-timing-profile-registry-v2",
        "registryStatus": "DRAFT_NOT_FROZEN",
        "protocolVersion": "v3b0q-qualification-v3",
        "profileClass": "SYNTHETIC_CANDIDATE_ONLY",
        "sourceHashes": {
            "timingClaimInventorySha256": sha256(INVENTORY),
            "preregistrationDraftSha256": sha256(PREREG),
            "interfaceDraftSha256": sha256(INTERFACE),
            "messageAttemptReferenceMapSha256": sha256(ATTEMPT_MAP),
        },
        "operationFamilies": families,
        "coverageSummary": {
            "inventoryFamilyCount": len(rows),
            "profiledFamilyCount": len(families),
            "ordinaryCandidateFamilyCount": len([row for row in families if row["rtoProfileId"] == "ORDINARY_250MS_CANDIDATE"]),
            "freshnessCriticalCandidateFamilyCount": len([row for row in families if row["rtoProfileId"] == "FRESHNESS_CRITICAL_80MS_CANDIDATE"]),
            "familiesWithoutExplicitRtoRow": 0,
            "familiesWithoutDOrRBounds": len(families),
            "familiesBlockedByUnresolvedD11": len(families),
        },
        "candidateDecisionApproved": False,
        "qualificationEligible": False,
        "formalHostRunAllowed": False,
        "scope": "Per-operation inventory reconciliation and candidate RTO/deadline mapping only; D, R endpoint bounds and D11 are intentionally unresolved, and no host timing qualification is implied.",
    }
    errors = list(Draft202012Validator(schema).iter_errors(registry))
    if errors:
        raise ValueError("generated registry fails schema: " + "; ".join(error.message for error in errors))
    return registry


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new registry JSON path; existing paths are refused")
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit("refusing to overwrite operation profile registry: " + str(output))
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    attempt_map = json.loads(ATTEMPT_MAP.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    registry = build_registry(inventory, PREREG.read_text(encoding="utf-8"),
                              INTERFACE.read_text(encoding="utf-8"), attempt_map, schema)
    with open(str(output), "x", encoding="utf-8") as stream:
        json.dump(registry, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps({
        "registryStatus": registry["registryStatus"],
        "operationFamilies": registry["coverageSummary"]["profiledFamilyCount"],
        "ordinaryCandidates": registry["coverageSummary"]["ordinaryCandidateFamilyCount"],
        "freshnessCriticalCandidates": registry["coverageSummary"]["freshnessCriticalCandidateFamilyCount"],
        "familiesWithoutDOrRBounds": registry["coverageSummary"]["familiesWithoutDOrRBounds"],
        "protocolDeadlineGate": "BLOCKED_D11_AND_UNPROVEN_D_R",
        "output": str(output),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
