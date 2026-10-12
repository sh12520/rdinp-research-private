"""Standard-library semantic validator for the V3-B0 review-only trial plan.

This validates candidate-plan structure, source bindings, planned fault expansion,
and per-message attempt-field/direction mappings. It does not authorize execution,
prove endpoint semantics, or qualify a host/network.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple


OUTPUTS = Path(__file__).resolve().parent
REPO_ROOT = OUTPUTS.parent
PLAN_PATH = OUTPUTS / "rdinp-v3b0-crosshost-matrix-candidate-plan-v1-20260924.json"
SCHEMA_PATH = OUTPUTS / "rdinp-v3b0-crosshost-matrix-candidate-plan-v1-20260924.schema.json"
PREREG_PATH = OUTPUTS / "rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"
MAP_PATH = OUTPUTS / "rdinp-v3b0-message-attempt-reference-map-v1-20260924.json"

EXPECTED_TRIALS = (
    "V3B0Q-NO_LOSS-C1",
    "V3B0Q-RESPONSE_DROP_2-C2",
    "V3B0Q-B2_COMPOSED_WORST-C3",
)

# (group id, logical operation template, identity fields, scope, message type,
#  direction, attempt field, attempts)
EXPECTED_FAULT_GROUPS: Mapping[str, Sequence[Tuple[Any, ...]]] = {
    EXPECTED_TRIALS[0]: (),
    EXPECTED_TRIALS[1]: (
        ("C2-PROBE-RESPONSE-SEQ13-A1A2", "PROBE:{probeId}:SEQ:13",
         ("probeId", "sequence"), {"sequence": 13}, "B0_PROBE_RESPONSE",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
        ("C2-FINALIZE-SAMPLE-ACK-SEQ25-A1A2", "FINALIZE_SAMPLE:{transferId}:SEQ:25",
         ("transferId", "sequence"), {"sequence": 25}, "B0_FINALIZE_SAMPLE_ACK",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
    ),
    EXPECTED_TRIALS[2]: (
        ("C3-PROBE-REQUEST-SEQ13-A1A2A4A5A7A8", "PROBE:{probeId}:SEQ:13",
         ("probeId", "sequence"), {"sequence": 13}, "B0_PROBE_REQUEST",
         "CLIENT_TO_SERVER", "messageAttempt", (1, 2, 4, 5, 7, 8)),
        ("C3-PROBE-RESPONSE-SEQ13-A3A6", "PROBE:{probeId}:SEQ:13",
         ("probeId", "sequence"), {"sequence": 13}, "B0_PROBE_RESPONSE",
         "SERVER_TO_CLIENT", "responseToAttempt", (3, 6)),
        ("C3-FINALIZE-BEGIN-ACK-A1A2", "FINALIZE_BEGIN:{transferId}",
         ("transferId",), {}, "B0_FINALIZE_BEGIN_ACK",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
        ("C3-FINALIZE-RESULT-A1A2", "FINALIZE_COMMIT:{transferId}",
         ("transferId",), {}, "B0_FINALIZE_RESULT",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
        ("C3-CANDIDATE-GET-ACK-A1A2", "CANDIDATE_GET:{candidateTransferId}",
         ("candidateTransferId",), {}, "B0_CANDIDATE_GET_ACK",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
        ("C3-TRANSFER-CHUNK-ACK-INDEX0-A1A2", "TRANSFER_CHUNK:{transferId}:CHUNK:0",
         ("transferId", "chunkIndex"), {"chunkIndex": 0}, "B0_TRANSFER_CHUNK_ACK",
         "CLIENT_TO_SERVER", "responseToAttempt", (1, 2)),
        ("C3-CANDIDATE-RECEIVED-ACK-A1A2", "CANDIDATE_RECEIVED:{candidateTransferId}",
         ("candidateTransferId",), {}, "B0_CANDIDATE_RECEIVED_ACK",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
        ("C3-CANDIDATE-ACTIVATE-ACK-A1A2", "CANDIDATE_ACTIVATE:{candidateTransferId}",
         ("candidateTransferId",), {}, "B0_CANDIDATE_ACTIVATE_ACK",
         "SERVER_TO_CLIENT", "responseToAttempt", (1, 2)),
    ),
}

EXPECTED_NOMINAL_SUCCESS: Mapping[str, Sequence[Tuple[str, int, str]]] = {
    EXPECTED_TRIALS[0]: (),
    EXPECTED_TRIALS[1]: (
        ("PROBE:{probeId}:SEQ:13", 3, "ordinary"),
        ("FINALIZE_SAMPLE:{transferId}:SEQ:25", 3, "ordinary"),
    ),
    EXPECTED_TRIALS[2]: (
        ("PROBE:{probeId}:SEQ:13", 9, "ordinary"),
        ("FINALIZE_BEGIN:{transferId}", 3, "ordinary"),
        ("FINALIZE_COMMIT:{transferId}", 3, "ordinary"),
        ("CANDIDATE_GET:{candidateTransferId}", 3, "ordinary"),
        ("TRANSFER_CHUNK:{transferId}:CHUNK:0", 3, "ordinary"),
        ("CANDIDATE_RECEIVED:{candidateTransferId}", 3, "ordinary"),
        ("CANDIDATE_ACTIVATE:{candidateTransferId}", 3, "freshnessCriticalLifecycle"),
    ),
}


def _reject_constant(value: str) -> None:
    raise ValueError("non-standard JSON constant: " + value)


def _unique_pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def _load_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_pairs,
        parse_constant=_reject_constant,
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _require_keys(value: Mapping[str, Any], expected: Iterable[str], label: str) -> None:
    wanted = set(expected)
    actual = set(value)
    missing = sorted(wanted - actual)
    extra = sorted(actual - wanted)
    _require(not missing and not extra, "%s keys: missing=%s extra=%s" % (label, missing, extra))


def _collect_property_names(value: Any) -> set:
    found = set()
    if isinstance(value, dict):
        properties = value.get("properties")
        if isinstance(properties, dict):
            found.update(properties)
        for child in value.values():
            found.update(_collect_property_names(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_collect_property_names(child))
    return found


def _resolve_message_schema_ref(ref: str, local_root: Mapping[str, Any], root: Path,
                                cache: Dict[str, Any]) -> Tuple[Mapping[str, Any], Any]:
    _require(isinstance(ref, str) and "#" in ref, "message schema ref must include JSON pointer: " + str(ref))
    external_path, pointer = ref.split("#", 1)
    if external_path:
        _require(Path(external_path).name == external_path and ".." not in external_path,
                 "message schema ref escapes schema directory: " + ref)
        schema_path = (root / "outputs" / external_path).resolve()
        schema_dir = (root / "outputs").resolve()
        try:
            schema_path.relative_to(schema_dir)
        except ValueError:
            raise ValueError("message schema ref escapes schema directory: " + ref)
        key = str(schema_path)
        if key not in cache:
            _require(schema_path.is_file(), "missing referenced schema: " + external_path)
            cache[key] = _load_json(schema_path)
        target_root = cache[key]
    else:
        target_root = local_root
    _require(pointer.startswith("/"), "unsupported message schema ref pointer: " + ref)
    value: Any = target_root
    for raw_part in pointer[1:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        _require(isinstance(value, dict) and part in value,
                 "unresolved message schema ref: " + ref)
        value = value[part]
    return target_root, value


def _effective_message_contract(node: Mapping[str, Any], schema_root: Mapping[str, Any],
                                root: Path, cache: Dict[str, Any],
                                seen: set = None) -> Tuple[Dict[str, Any], set]:
    seen = set() if seen is None else seen
    properties: Dict[str, Any] = {}
    required = set()
    ref = node.get("$ref")
    if isinstance(ref, str) and ref not in seen:
        target_root, target = _resolve_message_schema_ref(ref, schema_root, root, cache)
        p, r = _effective_message_contract(target, target_root, root, cache, seen | {ref})
        properties.update(p)
        required.update(r)
    for child in node.get("allOf", []):
        _require(isinstance(child, dict), "allOf entries must be schema objects")
        p, r = _effective_message_contract(child, schema_root, root, cache, seen)
        properties.update(p)
        required.update(r)
    direct_properties = node.get("properties", {})
    _require(isinstance(direct_properties, dict), "message schema properties must be an object")
    properties.update(direct_properties)
    direct_required = node.get("required", [])
    _require(isinstance(direct_required, list), "message schema required must be an array")
    required.update(direct_required)
    return properties, required


def _validate_message_schema_bindings(attempt_map: Mapping[str, Any], root: Path) -> Dict[str, int]:
    rows = attempt_map.get("messages")
    schema_hashes = attempt_map.get("sourceSchemaSha256")
    _require(isinstance(rows, list) and isinstance(schema_hashes, dict),
             "attempt map needs messages and sourceSchemaSha256")
    schema_files = {row.get("schemaFile") for row in rows if isinstance(row, dict)}
    _require(all(isinstance(name, str) and Path(name).name == name for name in schema_files),
             "attempt map schemaFile must be a plain filename")
    _require(set(schema_hashes) == schema_files,
             "attempt map schema hash keys must exactly cover referenced schema files")

    cache: Dict[str, Any] = {}
    contracts: Dict[str, Tuple[Dict[str, Any], set]] = {}
    for filename, expected_hash in schema_hashes.items():
        _require(isinstance(expected_hash, str) and re.fullmatch(r"[0-9a-f]{64}", expected_hash) is not None,
                 "invalid schema hash in attempt map: " + filename)
        schema_path = root / "outputs" / filename
        _require(schema_path.is_file(), "missing message schema: " + filename)
        _require(_sha256(schema_path) == expected_hash, "message schema SHA-256 mismatch: " + filename)
        schema_root = _load_json(schema_path)
        cache[str(schema_path.resolve())] = schema_root
        defs = schema_root.get("$defs")
        nodes = defs.values() if isinstance(defs, dict) else (schema_root,)
        for node in nodes:
            if not isinstance(node, dict):
                continue
            properties, required = _effective_message_contract(node, schema_root, root, cache)
            type_schema = properties.get("type", {})
            message_type = type_schema.get("const") if isinstance(type_schema, dict) else None
            if message_type is None and isinstance(type_schema, dict):
                enum_values = type_schema.get("enum", [])
                if isinstance(enum_values, list) and len(enum_values) == 1:
                    message_type = enum_values[0]
            if isinstance(message_type, str) and message_type.startswith("B0_"):
                _require(message_type not in contracts, "duplicate schema message type: " + message_type)
                contracts[message_type] = (properties, required)

    row_by_type = {row.get("messageType"): row for row in rows if isinstance(row, dict)}
    _require(len(row_by_type) == len(rows), "duplicate or malformed attempt map message rows")
    _require(set(row_by_type) == set(contracts),
             "attempt map message coverage differs from hash-pinned schema message types")
    for message_type, row in row_by_type.items():
        properties, required = contracts[message_type]
        attempt_field = row.get("attemptField")
        declared_fields = [field for field in ("messageAttempt", "responseToAttempt") if field in properties]
        _require(declared_fields == [attempt_field],
                 "schema attempt field mismatch: " + message_type)
        _require(attempt_field in required,
                 "schema attempt field is not required: " + message_type)
    return {"schemaFiles": len(schema_hashes), "messageTypes": len(contracts)}


def _validate_schema_refs(schema: Mapping[str, Any]) -> None:
    definitions = schema.get("$defs")
    _require(isinstance(definitions, dict), "plan schema lacks $defs")
    refs: List[str] = []
    object_schemas: List[str] = []
    unsupported_keywords: List[str] = []
    supported_keywords = {
        "$schema", "$id", "$comment", "$defs", "$ref", "title", "description",
        "type", "const", "enum", "pattern", "minLength", "maxLength", "minimum",
        "maximum", "minItems", "maxItems", "uniqueItems", "items", "required",
        "additionalProperties", "properties",
    }

    def visit(node: Any, path: str = "#") -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if ref is not None:
                _require(isinstance(ref, str) and ref.startswith("#/$defs/"),
                         "only local #/$defs refs are supported at " + path)
                token = ref[len("#/$defs/"):]
                _require(token and "/" not in token, "unsupported local ref pointer: " + ref)
                refs.append(token.replace("~1", "/").replace("~0", "~"))
            if node.get("type") == "object":
                object_schemas.append(path)
                _require(node.get("additionalProperties") is False,
                         "all object schemas must be closed; missing additionalProperties=false at " + path)
            unsupported_keywords.extend(
                "%s:%s" % (path, key) for key in node if key not in supported_keywords
            )
            properties = node.get("properties", {})
            if isinstance(properties, dict):
                for name, child in properties.items():
                    visit(child, path + "/properties/" + str(name))
            definitions_node = node.get("$defs", {})
            if isinstance(definitions_node, dict):
                for name, child in definitions_node.items():
                    visit(child, path + "/$defs/" + str(name))
            items = node.get("items")
            if isinstance(items, dict):
                visit(items, path + "/items")
            additional = node.get("additionalProperties")
            if isinstance(additional, dict):
                visit(additional, path + "/additionalProperties")

    visit(schema)
    unresolved = sorted(set(refs) - set(definitions))
    _require(not unresolved, "unresolved local schema refs: %s" % unresolved)
    _require(not unsupported_keywords,
             "schema uses keywords outside the local subset validator: %s" % sorted(set(unsupported_keywords)))
    _require(bool(object_schemas), "schema has no object schemas")
    _require(schema.get("$schema") == "https://json-schema.org/draft/2020-12/schema", "unexpected schema dialect")
    _require(schema.get("additionalProperties") is False, "root schema must be closed")


def _json_equal(left: Any, right: Any) -> bool:
    """JSON value equality that does not conflate booleans and numbers."""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_json_equal(left[key], right[key]) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    return left == right


def _validate_instance_schema_subset(value: Any, schema: Mapping[str, Any], root: Mapping[str, Any], path: str = "$") -> None:
    """Fail-closed validator for the exact JSON Schema keyword subset used here.

    This is intentionally not a general Draft 2020-12 implementation. The
    keyword scan above fails closed if the plan schema adds an unsupported
    validation keyword.
    """
    _require(isinstance(schema, dict), "schema node must be an object at " + path)
    ref = schema.get("$ref")
    if ref is not None:
        token = ref[len("#/$defs/"):].replace("~1", "/").replace("~0", "~")
        definitions = root.get("$defs", {})
        _require(token in definitions, "unresolved schema ref at " + path + ": " + ref)
        _validate_instance_schema_subset(value, definitions[token], root, path)

    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        def matches_type(candidate: Any, type_name: str) -> bool:
            if type_name == "object": return isinstance(candidate, dict)
            if type_name == "array": return isinstance(candidate, list)
            if type_name == "string": return isinstance(candidate, str)
            if type_name == "integer": return isinstance(candidate, int) and not isinstance(candidate, bool)
            if type_name == "number": return isinstance(candidate, (int, float)) and not isinstance(candidate, bool)
            if type_name == "boolean": return isinstance(candidate, bool)
            if type_name == "null": return candidate is None
            raise ValueError("unsupported JSON Schema type %r at %s" % (type_name, path))
        _require(any(matches_type(value, name) for name in types),
                 "type mismatch at %s: expected %s" % (path, expected_type))

    if "const" in schema:
        _require(_json_equal(value, schema["const"]), "const mismatch at " + path)
    if "enum" in schema:
        _require(any(_json_equal(value, item) for item in schema["enum"]), "enum mismatch at " + path)

    if isinstance(value, dict):
        required = schema.get("required", [])
        missing = sorted(set(required) - set(value))
        _require(not missing, "required keys missing at %s: %s" % (path, missing))
        properties = schema.get("properties", {})
        _require(isinstance(properties, dict), "properties must be an object at " + path)
        additional = schema.get("additionalProperties", True)
        extras = sorted(set(value) - set(properties))
        if additional is False:
            _require(not extras, "additional properties at %s: %s" % (path, extras))
        elif isinstance(additional, dict):
            for key in extras:
                _validate_instance_schema_subset(value[key], additional, root, path + "." + key)
        for key, child in value.items():
            if key in properties:
                _validate_instance_schema_subset(child, properties[key], root, path + "." + key)

    if isinstance(value, list):
        if "minItems" in schema:
            _require(len(value) >= schema["minItems"], "minItems violated at " + path)
        if "maxItems" in schema:
            _require(len(value) <= schema["maxItems"], "maxItems violated at " + path)
        if schema.get("uniqueItems") is True:
            for index, item in enumerate(value):
                _require(not any(_json_equal(item, earlier) for earlier in value[:index]),
                         "uniqueItems violated at %s[%d]" % (path, index))
        items = schema.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                _validate_instance_schema_subset(item, items, root, "%s[%d]" % (path, index))

    if isinstance(value, str):
        if "minLength" in schema:
            _require(len(value) >= schema["minLength"], "minLength violated at " + path)
        if "maxLength" in schema:
            _require(len(value) <= schema["maxLength"], "maxLength violated at " + path)
        if "pattern" in schema:
            _require(re.search(schema["pattern"], value) is not None, "pattern violated at " + path)

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema:
            _require(value >= schema["minimum"], "minimum violated at " + path)
        if "maximum" in schema:
            _require(value <= schema["maximum"], "maximum violated at " + path)


def validate_candidate_plan(
    root: Path = REPO_ROOT,
    plan_path: Path = PLAN_PATH,
    schema_path: Path = SCHEMA_PATH,
) -> Dict[str, Any]:
    plan = _load_json(plan_path)
    schema = _load_json(schema_path)
    prereg_text = PREREG_PATH.read_text(encoding="utf-8")
    attempt_map = _load_json(MAP_PATH)

    _validate_schema_refs(schema)
    schema_binding_summary = _validate_message_schema_bindings(attempt_map, root)
    _require(isinstance(plan, dict), "plan root must be an object")
    _validate_instance_schema_subset(plan, schema, schema)
    _require(plan.get("$schema") == "https://json-schema.org/draft/2020-12/schema", "plan schema marker mismatch")
    _require(plan.get("planStatus") == "CANDIDATE_NOT_FROZEN", "candidate status must remain blocked")
    _require(plan.get("frozenPlanSha256") is None, "a frozen plan hash must not be claimed")
    _require(plan.get("approved") is False and plan.get("formalHostRunAllowed") is False,
             "candidate plan must not approve or authorize a host run")

    bindings = plan.get("sourceBindings")
    _require(isinstance(bindings, dict), "sourceBindings must be an object")
    binding_paths = {
        "interfaceSha256": "outputs/rdinp-v3b0-clock-qualification-v3-interface-draft.md",
        "preregistrationSha256": "outputs/rdinp-v3b0-clock-qualification-v3-preregistration-draft.md",
        "candidateProfileSha256": "outputs/rdinp-v3b0-qualification-candidate-profile-v1-20260924.json",
        "endpointTimingProfileSha256": "outputs/rdinp-v3b0-clock-qualification-v3-endpoint-typed-timing-profile-candidate-v2-20260924.json",
        "attemptReferenceMapSha256": "outputs/rdinp-v3b0-message-attempt-reference-map-v1-20260924.json",
        "clockSampleSchemaSha256": "outputs/rdinp-v3b0-clock-qualification-v3-clock-sample.schema.json",
    }
    _require_keys(bindings, binding_paths, "sourceBindings")
    for binding_name, relative_path in binding_paths.items():
        source_path = root / relative_path
        _require(source_path.is_file(), "missing bound source: " + relative_path)
        _require(bindings[binding_name] == _sha256(source_path), "source SHA-256 mismatch: " + relative_path)

    expected_prereg_rows = {
        EXPECTED_TRIALS[0]: "| V3B0Q-NO_LOSS-C1 | 无 | 无 |",
        EXPECTED_TRIALS[1]: "| V3B0Q-RESPONSE_DROP_2-C2 | sequence 13 的响应 attempts 1、2 丢失 |",
        EXPECTED_TRIALS[2]: "| V3B0Q-B2_COMPOSED_WORST-C3 | sequence 13 请求 attempts 1,2,4,5,7,8 丢失；响应 attempts 3,6 丢失 |",
    }
    for trial_id, fragment in expected_prereg_rows.items():
        _require(fragment in prereg_text, "preregistration schedule changed or missing: " + trial_id)

    reference_rows = attempt_map.get("messages")
    _require(isinstance(reference_rows, list), "attempt reference map lacks messages")
    by_message = {row.get("messageType"): row for row in reference_rows if isinstance(row, dict)}
    _require(len(by_message) == len(reference_rows), "duplicate or malformed message map entries")

    trials = plan.get("trials")
    _require(isinstance(trials, list), "trials must be an array")
    _require(tuple(t.get("trialId") for t in trials) == EXPECTED_TRIALS, "trial IDs/order differ from preregistration")
    total_groups = 0
    total_events = 0
    observed_counts: Dict[str, int] = {}
    for trial in trials:
        trial_id = trial["trialId"]
        groups = trial.get("plannedFaultGroups")
        _require(isinstance(groups, list), "plannedFaultGroups must be an array: " + trial_id)
        expected_groups = EXPECTED_FAULT_GROUPS[trial_id]
        actual_groups = []
        group_ids = set()
        event_count = 0
        for group in groups:
            _require(isinstance(group, dict), "fault group must be an object")
            group_id = group.get("faultGroupId")
            _require(isinstance(group_id, str) and group_id not in group_ids,
                     "duplicate/invalid faultGroupId in " + trial_id)
            group_ids.add(group_id)
            attempts = group.get("attemptReferences")
            _require(isinstance(attempts, list) and attempts and len(set(attempts)) == len(attempts),
                     "attemptReferences must be a nonempty unique list in " + group_id)
            _require(all(isinstance(a, int) and not isinstance(a, bool) and 1 <= a <= 9 for a in attempts),
                     "attempt reference outside 1..9 in " + group_id)
            message = by_message.get(group.get("messageType"))
            _require(message is not None, "message type absent from pinned reference map: " + str(group.get("messageType")))
            _require(group.get("direction") == message.get("direction"), "direction/map mismatch: " + group_id)
            _require(group.get("attemptField") == message.get("attemptField"), "attempt-field/map mismatch: " + group_id)
            _require(group.get("attemptReferenceSource") == "PINNED_MESSAGE_TYPE_SCHEMA_MAP", "unbound attempt source: " + group_id)
            schema_path = root / "outputs" / message["schemaFile"]
            schema_json = _load_json(schema_path)
            properties = _collect_property_names(schema_json)
            identity_fields = group.get("identityFields")
            _require(isinstance(identity_fields, list) and len(identity_fields) == len(set(identity_fields)),
                     "identityFields must be unique in " + group_id)
            _require(set(identity_fields).issubset(properties), "identity field absent from pinned schema bundle: " + group_id)
            template = group.get("logicalOperationIdTemplate", "")
            placeholders = set(re.findall(r"\{([A-Za-z][A-Za-z0-9]*)\}", template))
            scope = group.get("scope", {})
            _require(isinstance(scope, dict), "scope must be an object in " + group_id)
            _require(placeholders | set(scope) == set(identity_fields), "template/scope does not bind identity fields: " + group_id)
            actual_groups.append((
                group_id,
                template,
                tuple(identity_fields),
                scope,
                group.get("messageType"),
                group.get("direction"),
                group.get("attemptField"),
                tuple(attempts),
            ))
            event_count += len(attempts)

        _require(tuple(actual_groups) == tuple(expected_groups), "fault schedule differs from preregistered expansion: " + trial_id)
        _require(trial.get("plannedFaultGroupCount") == len(groups), "fault group count mismatch: " + trial_id)
        _require(trial.get("plannedFaultEventCount") == event_count, "fault event expansion count mismatch: " + trial_id)
        _require(trial.get("sampleCount") == 25 and trial.get("expectedAllSamplesAccepted") is True,
                 "sample completion contract mismatch: " + trial_id)
        _require(trial.get("retryAccounting") == "derive actual sends/retries from client ledger; do not gate fixed total send count",
                 "retry accounting contract mismatch: " + trial_id)
        actual_successes = tuple(
            (item.get("logicalOperationIdTemplate"), item.get("nominalFirstSuccessfulAttempt"), item.get("rtoClass"))
            for item in trial.get("nominalSuccesses", [])
        )
        _require(actual_successes == tuple(EXPECTED_NOMINAL_SUCCESS[trial_id]), "nominal success expectations mismatch: " + trial_id)
        total_groups += len(groups)
        total_events += event_count
        observed_counts[trial_id] = event_count

    aggregate = plan.get("aggregateCounts", {})
    _require(aggregate == {
        "trialCount": 3,
        "plannedFaultGroupCount": total_groups,
        "plannedFaultEventCount": total_events,
        "plannedFaultEventsExpandedFromAttempts": True,
    }, "aggregate counts mismatch")
    _require(total_groups == 10 and total_events == 24, "unexpected planned fault expansion totals")

    timing = plan.get("timingModelCandidate", {})
    _require(timing.get("perDirectionBurstBound") == 2 and timing.get("maxAttempts") == 9,
             "candidate B/A profile mismatch")
    _require(timing.get("protocolCompletionEndpoint") == "UNRESOLVED_D11" and
             timing.get("runtimeBoundStatus") == "UNPROVEN" and
             timing.get("dispatchLagBoundNs") is None and
             timing.get("completionLatencyBoundNs") is None and
             timing.get("semanticToLatchReserveNs") is None,
             "unresolved timing conditions must remain fail-closed")

    gates = plan.get("freezeGates", {})
    _require(gates.get("formalHostRun") == "BLOCKED" and gates.get("finalMachinePlanSha256") is None,
             "candidate plan must not claim a frozen plan/run gate")
    return {
        "valid": True,
        "schemaSubsetValidated": True,
        "planStatus": plan["planStatus"],
        "formalHostRunAllowed": plan["formalHostRunAllowed"],
        "trialCount": len(trials),
        "plannedFaultGroupCount": total_groups,
        "plannedFaultEventCount": total_events,
        "faultEventsByTrial": observed_counts,
        "sourceBindingsVerified": len(binding_paths),
        "attemptReferenceMapMessages": len(by_message),
        "messageSchemaFilesVerified": schema_binding_summary["schemaFiles"],
        "messageSchemaAttemptFieldsVerified": schema_binding_summary["messageTypes"],
        "runtimeBounds": "UNPROVEN",
        "d11": "OPEN",
    }


def main() -> int:
    try:
        print(json.dumps(validate_candidate_plan(), sort_keys=True))
        return 0
    except Exception as exc:  # report concise diagnostics to CLI caller
        print(json.dumps({"valid": False, "errors": [str(exc)]}, sort_keys=True))
        return 1


if __name__ == "__main__":
    sys.exit(main())
