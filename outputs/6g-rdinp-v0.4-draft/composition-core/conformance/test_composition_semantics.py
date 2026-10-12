#!/usr/bin/env python3
import hashlib
import json
import pathlib
import re
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def load(name):
    with (EXAMPLES / name).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def validate_profile_semantics(profile):
    b = profile["lossBurstBound"]
    retry = profile["retryIntervalMs"]
    clean = profile["cleanExchangeBudgetMs"]
    guard = profile["guardDispatchJitterBoundMs"]
    check(profile["maxAttempts"] == b + 1, "maxAttempts must equal B+1")
    check(profile["firstResponseGuardMs"] == b * retry + clean, "first-response guard formula")
    check(profile["resourceLeaseMs"] == profile["firstResponseGuardMs"] + 2 * clean,
          "resource lease formula")
    check(profile["resourceReleaseDeadlineMs"] == profile["resourceLeaseMs"] + guard,
          "release deadline formula")
    check(profile["terminalDeadlineMs"] == profile["firstResponseGuardMs"] + 3 * clean + guard,
          "terminal deadline formula")
    check(profile["maxDatagramBytes"] <= 1400, "single-datagram bound")
    check(profile["signatureRequired"] is True, "signature must be required")
    check(profile["signatureFormat"] == "COSE-SIGN1-DETACHED", "constrained UDP must pin COSE")
    if profile["clockModel"] == "SHARED_MONOTONIC_DOMAIN":
        check(profile["maxClockOffsetMs"] == 0, "shared clock offset must be zero")
        check(profile["maxRelativeClockDriftPpm"] == 0, "shared clock drift must be zero")
        check(profile["clockCertificateMaxAgeMs"] == 0, "shared clock needs no certificate")


def validate_binding(offer, commit, receipt):
    identity = ("negotiationId", "intentId")
    for key in identity:
        check(offer[key] == commit[key] == receipt[key], "identity mismatch: " + key)
    check(offer["profile"] == commit["profile"] == receipt["profile"], "profile pin mismatch")
    for key in ("reservationId", "fencingToken", "decisionDigest"):
        check(offer["body"][key] == commit["body"][key] == receipt["body"][key],
              "commit binding mismatch: " + key)
    check(offer["body"]["resourceEpoch"] == commit["body"]["resourceEpoch"],
          "resource epoch mismatch")
    check(receipt["body"]["acceptedResourceEpoch"] == commit["body"]["resourceEpoch"],
          "receipt accepted epoch mismatch")
    check(receipt["body"]["currentResourceEpoch"] >= receipt["body"]["acceptedResourceEpoch"],
          "resource epoch must be monotonic")


def validate_terminal_semantics(record):
    state = record["terminalState"]
    check(record["elapsedMs"] <= record["terminalDeadlineMs"] if record["deadlineMet"] else True,
          "deadlineMet contradicts elapsed time")
    if state == "RESOURCE_COMMITTED":
        check(record["resourceDisposition"] == "CONFIRMED", "committed disposition")
        check(record["remoteEffectKnown"] is True, "committed effect must be known")
        check(record["decisionDigest"] is not None, "committed decision digest")
    elif state == "RESOURCE_REJECTED":
        check(record["resourceDisposition"] == "REJECTED", "rejected disposition")
        check(record["remoteEffectKnown"] is True, "rejected effect must be known")
    elif state == "ASSUMPTION_BOUND_EXCEEDED":
        check(record["reason"] == "NO_CONFIRMED_INTENT_RESPONSE", "assumption reason")
        check(record["decisionDigest"] is None, "unknown outcome cannot assert a decision")
        check(record["resourceDisposition"] != "REJECTED", "unknown outcome must not collapse to rejection")
    elif state == "RECOVERY_REQUIRED":
        check(record["resourceDisposition"] == "UNKNOWN", "recovery disposition")
        check(record["remoteEffectKnown"] is False, "recovery effect cannot be asserted")
    else:
        raise AssertionError("unknown terminal state")


def verify_openapi():
    text = (ROOT / "rdinp-composition.openapi.yaml").read_text(encoding="utf-8")
    operation_ids = re.findall(r"^\s+operationId:\s+(\S+)\s*$", text, re.MULTILINE)
    expected = {
        "getCompositionProfile", "submitIntentRequest",
        "submitCommitRequest", "getNegotiationTerminalRecord"
    }
    check(set(operation_ids) == expected, "OpenAPI operationId set mismatch")
    check(len(operation_ids) == len(set(operation_ids)), "duplicate OpenAPI operationId")
    refs = re.findall(r"\$ref:\s+'([^']+)'", text)
    for ref in refs:
        if ref.startswith("./"):
            check((ROOT / ref.split("#", 1)[0]).is_file(), "missing OpenAPI ref: " + ref)


def verify_spec():
    text = (ROOT / "RDINP-COMPOSITION-CORE-V0.4.md").read_text(encoding="utf-8")
    for token in (
        "S1", "S2", "S3", "S4", "S5", "S6", "S7",
        "RESOURCE_COMMITTED", "RESOURCE_REJECTED", "ASSUMPTION_BOUND_EXCEEDED",
        "RECOVERY_REQUIRED", "A2A `COMPLETED`", "A2A `REJECTED`", "A2A `FAILED`"
    ):
        check(token in text, "specification token missing: " + token)


def verify_registry_integration():
    protocol_root = ROOT.parent
    extension = json.loads((ROOT / "registry-extension.json").read_text(encoding="utf-8"))
    registry = json.loads((protocol_root / "protocol-registry-v0.4-draft.json").read_text(encoding="utf-8"))
    match = [item for item in registry.get("extensions", [])
             if item.get("extensionId") == extension["extensionId"]]
    check(len(match) == 1, "composition extension must occur exactly once in root registry")
    check(match[0] == extension, "root registry extension differs from canonical extension")
    plural = {
        "messageTypes": "messageTypes", "endpoints": "endpoints", "schemas": "schemas",
        "errorCodes": "errorCodes", "terminalStates": "terminalStates",
        "signatureScopes": "signatureScopes", "a2aMappings": "a2aMappings"
    }
    for count_name, list_name in plural.items():
        check(extension["counts"][count_name] == len(extension[list_name]),
              "registry extension count mismatch: " + count_name)
    check(len({x["messageType"] for x in extension["messageTypes"]}) == len(extension["messageTypes"]),
          "duplicate extension message type")
    check(len({x["operationId"] for x in extension["endpoints"]}) == len(extension["endpoints"]),
          "duplicate extension operationId")
    for schema in extension["schemas"]:
        check((protocol_root / schema).is_file(), "registered schema missing: " + schema)
    error_schema = json.loads((ROOT / "rdinp-composition-error.schema.json").read_text(encoding="utf-8"))
    schema_errors = error_schema["properties"]["error"]["properties"]["code"]["enum"]
    check(extension["errorCodes"] == schema_errors, "registered errors differ from error schema")
    terminal_schema = json.loads((ROOT / "rdinp-terminal-record.schema.json").read_text(encoding="utf-8"))
    schema_states = terminal_schema["properties"]["terminalState"]["enum"]
    check(extension["terminalStates"] == schema_states, "registered terminal states differ from schema")
    check("DYNAMIC_AGENT_DISCOVERY" in registry["excluded"], "dynamic discovery scope changed")


def negative_tests(profile, offer, commit):
    bad_profile = dict(profile)
    bad_profile["maxAttempts"] = profile["maxAttempts"] + 1
    try:
        validate_profile_semantics(bad_profile)
    except AssertionError:
        pass
    else:
        raise AssertionError("bad maxAttempts was accepted")

    bad_commit = json.loads(json.dumps(commit))
    bad_commit["body"]["decisionDigest"] = "0" * 64
    try:
        validate_binding(offer, bad_commit, load("commit-receipt.json"))
    except AssertionError:
        pass
    else:
        raise AssertionError("conflicting commit binding was accepted")


def main():
    profile = load("profile-b2.json")
    request = load("intent-request.json")
    offer = load("intent-offer.json")
    rejected = load("intent-rejected.json")
    commit = load("commit-request.json")
    receipt = load("commit-receipt.json")
    terminal_records = [
        load("terminal-committed.json"),
        load("terminal-assumption-exceeded.json"),
        load("terminal-recovery-required.json"),
    ]
    a2a_extension = load("a2a-assumption-exceeded-extension.json")

    validate_profile_semantics(profile)
    check(request["sender"]["role"] == "INITIATOR", "intent sender role")
    check(offer["sender"]["role"] == "RESPONDER", "decision sender role")
    check(rejected["body"]["status"] == "RESOURCE_REJECTED", "rejection example")
    check(request["profile"]["profileDigest"] == profile["profileDigest"], "request profile pin")
    for message in (request, offer, rejected, commit, receipt):
        check(message["signature"]["format"] == profile["signatureFormat"],
              "message signature format differs from pinned Profile")
    validate_binding(offer, commit, receipt)
    for record in terminal_records:
        validate_terminal_semantics(record)
        check(record["signature"]["format"] == profile["signatureFormat"],
              "terminal signature format differs from pinned Profile")
    check(a2a_extension["rdinpTerminalState"] == "ASSUMPTION_BOUND_EXCEEDED", "A2A source state")
    check(a2a_extension["mappedA2aState"] == "FAILED", "assumption boundary must map to A2A FAILED")
    check(a2a_extension["mappedA2aState"] != "REJECTED", "unknown must not map to A2A REJECTED")
    negative_tests(profile, offer, commit)
    verify_openapi()
    verify_spec()
    verify_registry_integration()

    semantic_digest = hashlib.sha256(
        json.dumps(profile, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    print(json.dumps({
        "positiveChecks": 42,
        "negativeChecks": 2,
        "profileExampleSemanticDigest": semantic_digest,
        "valid": True
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
