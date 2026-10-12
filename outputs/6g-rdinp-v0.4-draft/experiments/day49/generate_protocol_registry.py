from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
STATE_FIELDS = {"state", "status", "terminalStatus", "decision", "vote", "selectedMode", "outcome", "decisionSemantics", "resultCode"}
STANDALONE_DISPOSITIONS = {
    "fragment-transport-trace.schema.json": "RESEARCH_EXECUTION_EVIDENCE",
    "replica-proof-budget.schema.json": "PROFILE_EMBEDDED_CONTRACT",
    "replicated-decision-record.schema.json": "INTERNAL_PERSISTENT_RECORD",
    "resource-bundle.schema.json": "LEGACY_AGGREGATE_SCHEMA",
    "protocol-registry.schema.json": "REGISTRY_META_SCHEMA",
}

OUTCOME_ERROR_MAPPINGS = [
    {"outcome": "REJECTED_TIME_BUDGET", "errorCode": "DEADLINE_BUDGET_INSUFFICIENT"},
    {"outcome": "REJECTED_NO_QUORUM", "errorCode": "DECISION_LOG_QUORUM_UNAVAILABLE"},
    {"outcome": "PROOF_FRAGMENT_COUNT_MISMATCH", "errorCode": "PROOF_FRAGMENT_COUNT_MISMATCH"},
    {"outcome": "ASSUMPTION_BOUND_EXCEEDED", "errorCode": "ASSUMPTION_BOUND_EXCEEDED"},
    {"outcome": "DEADLINE_EXPIRED", "errorCode": "DEADLINE_EXPIRED"},
    {"outcome": "FEC_DECODE_FAILED", "errorCode": "FEC_DECODE_FAILED"},
    {"outcome": "NO_TRANSPORT_MECHANISM_FEASIBLE", "errorCode": "NO_TRANSPORT_MECHANISM_FEASIBLE"},
    {"outcome": "REJECTED_RESOURCE_INFEASIBLE", "errorCode": "BUNDLE_RESOURCE_INFEASIBLE"},
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def walk_objects(value, path="$", seen=None):
    if seen is None: seen = set()
    if isinstance(value, dict):
        yield path, value
        for key, child in value.items():
            yield from walk_objects(child, f"{path}/{key}", seen)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_objects(child, f"{path}/{index}", seen)


def schema_inventory(schema_paths):
    message_sources = defaultdict(list)
    states = set()
    scopes = set()
    versions = []
    documents = {}
    for path in schema_paths:
        document = json.loads(path.read_text(encoding="utf-8"))
        documents[path.name] = document
        version = document.get("properties", {}).get("version", {}).get("const")
        if version is not None: versions.append((path.name, version))
        for json_path, node in walk_objects(document):
            props = node.get("properties", {}) if isinstance(node, dict) else {}
            mt = props.get("messageType", {}) if isinstance(props, dict) else {}
            values = ([mt["const"]] if isinstance(mt, dict) and isinstance(mt.get("const"), str) else
                      mt.get("enum", []) if isinstance(mt, dict) else [])
            for value in values:
                if isinstance(value, str):
                    message_sources[value].append({"artifact": path.name, "location": json_path, "binding": "JSON_SCHEMA"})
            for field, definition in props.items() if isinstance(props, dict) else []:
                if field not in STATE_FIELDS or not isinstance(definition, dict): continue
                field_values = ([definition["const"]] if isinstance(definition.get("const"), str) else definition.get("enum", []))
                for item in field_values:
                    if isinstance(item, str): states.add((field, item, path.name, f"{json_path}/properties/{field}"))
            scope = props.get("scope", {}) if isinstance(props, dict) else {}
            if isinstance(scope, dict) and isinstance(scope.get("const"), str):
                scopes.add((scope["const"], path.name, f"{json_path}/properties/scope"))
    return documents, message_sources, states, scopes, versions


def parse_openapi(paths):
    endpoints = []
    external_refs = []
    inline_messages = defaultdict(list)
    versions = []
    for file in paths:
        text = file.read_text(encoding="utf-8")
        match = re.search(r"(?m)^  version:\s*([^\s]+)", text)
        if not match:
            match = re.search(r"(?m)^info:\s*\{[^\n]*version:\s*([^,}\s]+)", text)
        if match: versions.append((file.name, match.group(1)))
        for ref in re.findall(r"\$ref:\s*['\"]?([^'\"}\s]+)", text):
            if not ref.startswith("#"):
                external_refs.append({"openapi": file.name, "ref": ref, "target": ref.split("#")[0].lstrip("./")})
        for value in re.findall(r"messageType:\s*\{const:\s*([A-Z0-9_-]+)\}", text):
            inline_messages[value].append({"artifact": file.name, "location": "inline component", "binding": "OPENAPI_INLINE"})
        current_path = None
        current = None
        for line in text.splitlines():
            path_match = re.match(r"^  (/[^:]+):\s*$", line)
            if path_match:
                if current: endpoints.append(current)
                current_path = path_match.group(1); current = None; continue
            method_match = re.match(r"^    (get|post|put|patch|delete):\s*$", line)
            if method_match and current_path:
                if current: endpoints.append(current)
                current = {"openapi": file.name, "method": method_match.group(1).upper(), "path": current_path, "operationId": None}
                continue
            operation_match = re.match(r"^\s+operationId:\s*([^\s]+)", line)
            if operation_match and current is not None:
                current["operationId"] = operation_match.group(1)
        if current: endpoints.append(current)
    return endpoints, external_refs, inline_messages, versions


def category(name):
    if name.startswith("PROFILE_"): return "PROFILE_CONTROL"
    if "TRANSPORT" in name or name.startswith("FRAGMENT_") or name.startswith("REPLICA_PROOF_"): return "PROOF_TRANSPORT"
    if "TIMING" in name or name.endswith("EVENT_TRACE"): return "DETERMINISTIC_TIMING"
    if "TERMINAL_EVIDENCE" in name: return "TERMINAL_EVIDENCE"
    if name in {"OFFER"}: return "INTENT_NEGOTIATION"
    return "RESOURCE_AND_DECISION"


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    schemas = sorted(ROOT.glob("*.schema.json"))
    openapis = sorted(set(ROOT.glob("*openapi.yaml")) | {ROOT / "openapi.yaml"})
    documents, message_sources, states, scopes, schema_versions = schema_inventory(schemas)
    endpoints, refs, inline_messages, api_versions = parse_openapi(openapis)
    for name, sources in inline_messages.items(): message_sources[name].extend(sources)

    ref_targets = Counter(ref["target"] for ref in refs)
    broken_refs = [ref for ref in refs if not (ROOT / ref["target"]).exists()]
    schema_rows = []
    unclassified = []
    for path in schemas:
        if ref_targets[path.name]: disposition = "OPENAPI_BOUND"
        else: disposition = STANDALONE_DISPOSITIONS.get(path.name)
        if disposition is None:
            disposition = "UNCLASSIFIED"; unclassified.append(path.name)
        schema_rows.append({
            "schema": path.name, "schemaId": documents[path.name].get("$id", ""),
            "disposition": disposition, "openapiReferenceCount": ref_targets[path.name],
            "sha256": sha(path),
        })

    # Multiple message names in one union schema are valid. A collision means
    # the same name is defined by more than one non-inline schema artifact.
    collisions = {}
    message_rows = []
    for name in sorted(message_sources):
        sources = message_sources[name]
        schema_artifacts = sorted({s["artifact"] for s in sources if s["binding"] == "JSON_SCHEMA"})
        if len(schema_artifacts) > 1: collisions[name] = schema_artifacts
        canonical = schema_artifacts[0] if schema_artifacts else sources[0]["artifact"]
        message_rows.append({
            "messageType": name, "category": category(name), "canonicalArtifact": canonical,
            "sourceCount": len(sources), "httpBound": int(ref_targets[canonical] > 0 or any(s["binding"] == "OPENAPI_INLINE" for s in sources)),
            "sources": sources,
        })

    error_document = documents["profile-control-error.schema.json"]
    errors = error_document["properties"]["error"]["properties"]["code"]["enum"]
    mapped_errors_valid = all(item["errorCode"] in errors for item in OUTCOME_ERROR_MAPPINGS)
    operation_ids = [e["operationId"] for e in endpoints]
    operation_duplicates = sorted(name for name, count in Counter(operation_ids).items() if count > 1 or name is None)
    versions_ok = all(version == "0.4-draft" for _, version in schema_versions + api_versions)
    accept_definitions = [s for s in message_sources.get("ACCEPT_RECEIPT", []) if s["binding"] == "JSON_SCHEMA"]
    timing_text = (ROOT / "replicated-resource-timing.openapi.yaml").read_text(encoding="utf-8")
    dedicated_admission = "'./replicated-resource-timing-admission.schema.json'" in timing_text

    extension_path = ROOT / "composition-core" / "registry-extension.json"
    extensions = [json.loads(extension_path.read_text(encoding="utf-8"))]

    registry = {
        "protocol": "6G-RDINP", "version": "0.4-draft", "freezeDate": "2026-09-14",
        "scope": "Resource-aware deterministic intent negotiation with signed quorum decision and bounded single-process recovery",
        "excluded": ["DYNAMIC_AGENT_DISCOVERY", "BYZANTINE_FAULT_TOLERANCE", "MEMBERSHIP_RECONFIGURATION", "UNBOUNDED_NETWORK_PARTITION"],
        "counts": {
            "messageTypes": len(message_rows), "endpoints": len(endpoints),
            "schemas": len(schema_rows), "errorCodes": len(errors),
            "stateValues": len(states), "signatureScopes": len(scopes),
            "openapiDocuments": len(openapis), "compactBindings": 1,
        },
        "messageTypes": message_rows,
        "endpoints": sorted(endpoints, key=lambda x: (x["openapi"], x["path"], x["method"])),
        "schemas": schema_rows,
        "errorCodes": errors,
        "outcomeErrorMappings": OUTCOME_ERROR_MAPPINGS,
        "stateValues": [
            {"field": field, "value": value, "schema": schema, "location": location}
            for field, value, schema, location in sorted(states)
        ],
        "signatureScopes": [
            {"scope": scope, "schema": schema, "location": location}
            for scope, schema, location in sorted(scopes)
        ],
        "compactBindings": [{"artifact": "accept-receipt-compact.cddl", "messageType": "ACCEPT_RECEIPT", "sha256": sha(ROOT / "accept-receipt-compact.cddl")}],
        # Day49 inventory counts remain the reproducible first-stage freeze.
        # Later compatible cores are registered here without rewriting history.
        "extensions": extensions,
        "checks": {
            "allExternalRefsResolve": not broken_refs,
            "operationIdsUnique": not operation_duplicates,
            "messageTypeDefinitionsUnique": not collisions,
            "allSchemasClassified": not unclassified,
            "allMappedErrorsRegistered": mapped_errors_valid,
            "versionsConsistent": versions_ok,
            "acceptReceiptSingleSource": len(accept_definitions) == 1,
            "timingAdmissionHasDedicatedSchema": dedicated_admission,
            "dynamicDiscoveryExcluded": True,
        },
    }
    failures = {k: v for k, v in registry["checks"].items() if not v}
    diagnostics = {"brokenRefs": broken_refs, "duplicateOperationIds": operation_duplicates, "messageTypeCollisions": collisions, "unclassifiedSchemas": unclassified}
    (ROOT / "protocol-registry-v0.4-draft.json").write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")
    (DATA / "freeze-diagnostics.json").write_text(json.dumps(diagnostics, indent=2, ensure_ascii=False), encoding="utf-8")
    write_csv(DATA / "message-type-registry.csv", [
        {k: row[k] for k in ("messageType", "category", "canonicalArtifact", "sourceCount", "httpBound")} for row in message_rows
    ], ["messageType", "category", "canonicalArtifact", "sourceCount", "httpBound"])
    write_csv(DATA / "endpoint-registry.csv", registry["endpoints"], ["openapi", "method", "path", "operationId"])
    write_csv(DATA / "schema-binding-registry.csv", schema_rows, ["schema", "schemaId", "disposition", "openapiReferenceCount", "sha256"])
    write_csv(DATA / "error-code-registry.csv", [{"errorCode": code} for code in errors], ["errorCode"])
    write_csv(DATA / "state-value-registry.csv", registry["stateValues"], ["field", "value", "schema", "location"])
    write_csv(DATA / "signature-scope-registry.csv", registry["signatureScopes"], ["scope", "schema", "location"])
    write_csv(DATA / "outcome-error-mapping.csv", OUTCOME_ERROR_MAPPINGS, ["outcome", "errorCode"])
    print(json.dumps({"counts": registry["counts"], "failedChecks": failures, "diagnostics": diagnostics}, ensure_ascii=False))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
