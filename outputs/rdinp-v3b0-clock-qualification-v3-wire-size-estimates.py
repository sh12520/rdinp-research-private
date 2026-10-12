#!/usr/bin/env python3
"""Read-only CJSON draft wire-size calculator; not a JSON Schema validator."""
from __future__ import print_function

import base64
import json
import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parent
CONTROL_NAME = "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"
LEDGER_NAME = "rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json"
SCHEMA_NAMES = [
    "rdinp-v3b0-clock-qualification-v3-clock-sample.schema.json",
    CONTROL_NAME,
    "rdinp-v3b0-clock-qualification-v3-finalize-sample-ack.schema.json",
    "rdinp-v3b0-clock-qualification-v3-finalize-sample-message.schema.json",
    "rdinp-v3b0-clock-qualification-v3-transfer-chunk-ack.schema.json",
    "rdinp-v3b0-clock-qualification-v3-transfer-chunk.schema.json",
    "rdinp-v3b0-clock-qualification-v3-lifecycle-messages.schema.json",
    "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json",
    "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json",
]


def read_json(path):
    with path.open("r", encoding="utf-8") as source:
        return json.load(source)


DOCS = dict((name, read_json(ROOT / name)) for name in SCHEMA_NAMES)


def resolve(source_name, reference):
    path_part, marker, fragment = reference.partition("#")
    target_name = path_part or source_name
    if target_name not in DOCS:
        candidate = (ROOT / target_name).resolve()
        if not candidate.is_file():
            raise ValueError("unresolved schema file: " + reference)
        document = read_json(candidate)
    else:
        document = DOCS[target_name]
    if marker and fragment:
        if not fragment.startswith("/"):
            raise ValueError("unsupported schema fragment: " + reference)
        for raw_token in fragment[1:].split("/"):
            token = raw_token.replace("~1", "/").replace("~0", "~")
            if not isinstance(document, dict) or token not in document:
                raise ValueError("unresolved schema pointer: " + reference)
            document = document[token]
    return target_name, document


def merged_properties(source_name, schema, depth=0):
    if depth > 24:
        raise ValueError("schema reference nesting exceeded")
    result = {}
    if "$ref" in schema:
        target_name, target = resolve(source_name, schema["$ref"])
        result.update(merged_properties(target_name, target, depth + 1))
    result.update(schema.get("properties", {}))
    for child in schema.get("allOf", []):
        result.update(merged_properties(source_name, child, depth + 1))
    return result


def maximum_value(source_name, schema, depth=0):
    if depth > 24:
        raise ValueError("nested value generation exceeded")
    if "$ref" in schema:
        target_name, target = resolve(source_name, schema["$ref"])
        return maximum_value(target_name, target, depth + 1)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return max(schema["enum"], key=lambda value: (len(value), value))
    kind = schema.get("type")
    if kind == "string":
        limit = schema.get("maxLength", schema.get("minLength", 1))
        pattern = schema.get("pattern", "")
        if "A-Za-z0-9+/" in pattern:
            return base64.b64encode(bytes(512)).decode("ascii")
        if "0-9]{0," in pattern or "0-9]{1," in pattern:
            return "9" * limit
        if "0-9a-f" in pattern:
            return "a" * limit
        if "A-Za-z0-9" in pattern:
            return "a" * limit
        return "a" * limit
    if kind == "integer":
        return schema.get("maximum", schema.get("minimum", 0))
    if kind == "boolean":
        return True
    if kind == "object":
        properties = merged_properties(source_name, schema)
        required = schema.get("required", list(properties.keys()))
        return dict((name, maximum_value(source_name, properties[name], depth + 1))
                    for name in required)
    if kind == "array":
        count = schema.get("maxItems", schema.get("minItems", 1))
        if "prefixItems" in schema:
            if len(schema["prefixItems"]) != count:
                raise ValueError("prefixItems must account for the full maxItems bound")
            return [maximum_value(source_name, item, depth + 1)
                    for item in schema["prefixItems"]]
        item_schema = schema["items"]
        if schema.get("uniqueItems"):
            resolved_item = item_schema
            if "$ref" in item_schema:
                target_name, resolved_item = resolve(source_name, item_schema["$ref"])
            else:
                target_name = source_name
            choices = resolved_item.get("enum")
            if choices is not None:
                if len(choices) < count:
                    raise ValueError("unique enum array cannot reach maxItems")
                choices = sorted(choices, key=lambda value: (canonical_size(value), value), reverse=True)
                return choices[:count]
            base = maximum_value(target_name, resolved_item, depth + 1)
            if not isinstance(base, str) or len(base) < count:
                raise ValueError("unsupported uniqueItems maximum-value construction")
            values = []
            for index in range(count):
                suffix = str(index)
                values.append(base[:-len(suffix)] + suffix)
            return values
        value = maximum_value(source_name, item_schema, depth + 1)
        return [value for _ in range(count)]
    raise ValueError("cannot construct maximum value for schema: " + repr(schema))


def canonical_size(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
    return len(encoded)


def control_variant_for_type(message_type):
    document = DOCS[CONTROL_NAME]
    for entry in document["oneOf"]:
        source_name, variant = resolve(CONTROL_NAME, entry["$ref"])
        props = merged_properties(source_name, variant)
        if props.get("type", {}).get("const") == message_type:
            return source_name, variant
    raise ValueError("control schema variant not found: " + message_type)


CONTROL_TYPES = [
    "B0_FINALIZE_BEGIN", "B0_FINALIZE_BEGIN_ACK", "B0_FINALIZE_COMMIT",
    "B0_FINALIZE_RESULT", "B0_CANDIDATE_GET", "B0_CANDIDATE_GET_ACK",
    "B0_CANDIDATE_RECEIVED", "B0_CANDIDATE_RECEIVED_ACK",
    "B0_CANDIDATE_ACTIVATE", "B0_CANDIDATE_ACTIVATE_ACK",
]
ROOT_SCHEMA_FOR_TYPE = {
    "B0_FINALIZE_SAMPLE": "rdinp-v3b0-clock-qualification-v3-finalize-sample-message.schema.json",
    "B0_FINALIZE_SAMPLE_ACK": "rdinp-v3b0-clock-qualification-v3-finalize-sample-ack.schema.json",
    "B0_TRANSFER_CHUNK": "rdinp-v3b0-clock-qualification-v3-transfer-chunk.schema.json",
    "B0_TRANSFER_CHUNK_ACK": "rdinp-v3b0-clock-qualification-v3-transfer-chunk-ack.schema.json",
    "B0_CERT_START": "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json#/$defs/certStart",
    "B0_CERT_START_ACK": "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json#/$defs/certStartAck",
    "B0_PROBE_REQUEST": "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json#/$defs/probeRequest",
    "B0_PROBE_RESPONSE": "rdinp-v3b0-clock-qualification-v3-start-probe-messages.schema.json#/$defs/probeResponse",
    "B0_LIFECYCLE_OBSERVE": "rdinp-v3b0-clock-qualification-v3-lifecycle-messages.schema.json#/$defs/lifecycleObserve",
    "B0_LIFECYCLE_ACK": "rdinp-v3b0-clock-qualification-v3-lifecycle-messages.schema.json#/$defs/lifecycleAck",
    "B0_TRIAL_FINISH": "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json#/$defs/trialFinish",
    "B0_TRIAL_FINISH_ACK": "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json#/$defs/trialFinishAck",
    "B0_MATRIX_FINISH": "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json#/$defs/matrixFinish",
    "B0_MATRIX_FINISH_ACK": "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json#/$defs/matrixFinishAck",
}


def schema_for_type(message_type):
    if message_type in ROOT_SCHEMA_FOR_TYPE:
        return resolve(CONTROL_NAME, ROOT_SCHEMA_FOR_TYPE[message_type])
    return control_variant_for_type(message_type)


def candidate(message_type, accepted=None):
    source_name, schema = schema_for_type(message_type)
    properties = merged_properties(source_name, schema)
    value = dict((name, maximum_value(source_name, item))
                 for name, item in properties.items())
    if "accepted" in properties:
        rejection_enum = DOCS[CONTROL_NAME]["$defs"]["rejectionReason"]["enum"]
        longest_rejection = max(rejection_enum, key=lambda text: (len(text), text))
        value["accepted"] = bool(accepted)
        value["reason"] = "NONE" if accepted else longest_rejection
        if accepted and message_type == "B0_LIFECYCLE_ACK":
            code = maximum_value(source_name, properties["decisionCode"])
            value["decisionCode"] = code
            value["temporalValid"] = code in ("ADMISSIBLE", "INSUFFICIENT_REMAINING_VALIDITY")
            value["profileAdmissibleIfQualified"] = code == "ADMISSIBLE"
        if not accepted:
            if message_type == "B0_FINALIZE_RESULT":
                for key in ("candidateTransferId", "candidateByteLength",
                            "candidateChunkCount", "candidateSha256"):
                    value.pop(key, None)
            elif message_type == "B0_CERT_START_ACK":
                value.pop("challengeNonce", None)
            elif message_type == "B0_CANDIDATE_GET_ACK":
                value.pop("chunkCount", None)
            elif message_type == "B0_CANDIDATE_ACTIVATE_ACK":
                for key in ("clientIssuedWallNs", "clientIssuedMonotonicNs",
                            "serverIssuedWallNs", "serverIssuedMonotonicNs",
                            "candidateCertificateSha256"):
                    value.pop(key, None)
            elif message_type == "B0_LIFECYCLE_ACK":
                for key in ("serverNowWallNs", "serverNowMonotonicNs", "temporalValid",
                            "profileAdmissibleIfQualified", "decisionCode"):
                    value.pop(key, None)
    return value


def is_closed_message_schema(schema):
    if schema.get("additionalProperties") is False:
        return True
    if schema.get("unevaluatedProperties") is False:
        return True
    return False


def main():
    ledger = read_json(ROOT / LEDGER_NAME)
    recorded = dict((entry["type"], entry) for entry in ledger["messages"])
    if len(recorded) != 24:
        raise ValueError("expected exactly 24 unique ledger message types")

    errors = []
    computed = {}
    for message_type in CONTROL_TYPES + list(ROOT_SCHEMA_FOR_TYPE.keys()):
        source_name, schema = schema_for_type(message_type)
        if not is_closed_message_schema(schema):
            errors.append(message_type + ": concrete schema root is not closed")
        if "accepted" in merged_properties(source_name, schema):
            sizes = [canonical_size(candidate(message_type, True)),
                     canonical_size(candidate(message_type, False))]
        else:
            sizes = [canonical_size(candidate(message_type))]
        computed[message_type] = max(sizes)
        expected = recorded.get(message_type, {}).get("maxBytes")
        if expected != computed[message_type]:
            errors.append("%s: ledger=%r computed=%r" %
                          (message_type, expected, computed[message_type]))

    # Resolve every reference in each relevant message schema (including nested records).
    references = [0]

    def inspect(source_name, node):
        if isinstance(node, dict):
            if "$ref" in node:
                resolve(source_name, node["$ref"])
                references[0] += 1
            for child in node.values():
                inspect(source_name, child)
        elif isinstance(node, list):
            for child in node:
                inspect(source_name, child)

    for name, document in DOCS.items():
        inspect(name, document)

    maximum = max(computed.values())
    if maximum != ledger["maximumEstimatedPayloadBytes"]:
        errors.append("summary maximum does not match recomputed maximum")
    if maximum > ledger["udpApplicationPayloadCapBytes"]:
        errors.append("one or more listed estimates exceed the configured cap")

    print("message_types=%d refs_resolved=%d recomputation_mismatches=%d" %
          (len(computed), references[0], len(errors)))
    print("max_candidate_bytes=%d type=%s cap_bytes=%d" %
          (maximum, max(computed, key=computed.get), ledger["udpApplicationPayloadCapBytes"]))
    print("NOTE: draft-only Python CJSON construction; not JSON Schema, PowerShell, or runtime validation.")
    if errors:
        for error in errors:
            print("ERROR: " + error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
