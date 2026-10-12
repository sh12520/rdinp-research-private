#!/usr/bin/env python3
"""Synthetic fail-closed and replay checks for V3-B0 trial/matrix FINISH."""

from __future__ import print_function

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CONTROL_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-control-messages.schema.json"
COMPLETION_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-completion-messages.schema.json"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def read_json(path):
    with open(str(path), "r") as handle:
        return json.load(handle, object_pairs_hook=unique_object)


def sha256_path(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def attempt_valid(value):
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 9


def trial_gate(request, context):
    errors = []
    if request.get("protocol") != "6G-RDINP" or request.get("version") != "v3b0q-qualification-v3":
        errors.append("IDENTITY_MISMATCH")
    if request.get("type") != "B0_TRIAL_FINISH":
        errors.append("MESSAGE_TYPE_MISMATCH")
    for field, expected in context["identity"].items():
        if request.get(field) != expected:
            errors.append("IDENTITY_MISMATCH:" + field)
    if request.get("candidateCertificateSha256") != context["candidateCertificateSha256"]:
        errors.append("CANDIDATE_DIGEST_MISMATCH")
    if request.get("observationIds") != context["observationIds"]:
        errors.append("OBSERVATION_CHECKPOINT_ORDER_MISMATCH")
    if not attempt_valid(request.get("messageAttempt")):
        errors.append("MESSAGE_ATTEMPT_INVALID")
    if context.get("activationIssueAccepted") is not True:
        errors.append("ACTIVATION_ISSUE_RECORD_MISSING")
    expected_lifecycle = ["MID", "PRE_EXPIRY", "POST_EXPIRY"]
    observed_lifecycle = context.get("lifecycleObservationIds", [])
    if observed_lifecycle != expected_lifecycle:
        errors.append("LIFECYCLE_EVALUATION_SET_MISMATCH")
    if context.get("serverOracleMatchesPlan") is not True:
        errors.append("SERVER_ORACLE_PLAN_MISMATCH")
    expected_sequences = list(range(1, 26))
    completed_sequences = context.get("completedProbeSequences", [])
    if completed_sequences != expected_sequences:
        errors.append("PROBE_SEQUENCE_SET_MISMATCH")
    event_count = context.get("probeAttemptEventCount")
    ledger_count = context.get("probeAttemptLedgerCount")
    if not isinstance(event_count, int) or not isinstance(ledger_count, int):
        errors.append("PROBE_ATTEMPT_COUNT_INVALID")
    elif event_count != ledger_count or not 0 <= event_count <= 225:
        errors.append("PROBE_ATTEMPT_COUNT_MISMATCH")
    return sorted(set(errors))


def matrix_gate(request, context):
    errors = []
    if request.get("protocol") != "6G-RDINP" or request.get("version") != "v3b0q-qualification-v3":
        errors.append("IDENTITY_MISMATCH")
    if request.get("type") != "B0_MATRIX_FINISH":
        errors.append("MESSAGE_TYPE_MISMATCH")
    for field, expected in context["identity"].items():
        if request.get(field) != expected:
            errors.append("IDENTITY_MISMATCH:" + field)
    if request.get("planSha256") != context["planSha256"] or request.get("targetV3BPlanSha256") != context["targetV3BPlanSha256"]:
        errors.append("PLAN_IDENTITY_MISMATCH")
    if request.get("completedTrialIds") != context["expectedTrialIds"]:
        errors.append("COMPLETED_TRIAL_SET_OR_ORDER_MISMATCH")
    if not attempt_valid(request.get("messageAttempt")):
        errors.append("MESSAGE_ATTEMPT_INVALID")
    if context.get("completedTrialIds") != context["expectedTrialIds"]:
        errors.append("COMPLETED_TRIAL_LEDGER_MISMATCH")
    if context.get("serverAcceptedTrialIds") != context["expectedTrialIds"]:
        errors.append("SERVER_ACCEPTED_TRIAL_LEDGER_MISMATCH")
    return sorted(set(errors))


class FinishLatch(object):
    """Process-lifetime model: first semantic result is immutable; attempts may advance."""

    def __init__(self, request_id_field, accepted_reason, rejection_reason):
        self.request_id_field = request_id_field
        self.accepted_reason = accepted_reason
        self.rejection_reason = rejection_reason
        self.request_id = None
        self.immutable_request = None
        self.cached_ack = None

    def receive(self, request, errors, counts):
        request_id = request.get(self.request_id_field)
        attempt = request.get("messageAttempt")
        if not attempt_valid(attempt):
            return {"accepted": False, "errorClass": "MESSAGE_ATTEMPT_INVALID"}
        semantic = dict(request)
        semantic.pop("messageAttempt", None)
        encoded = canonical(semantic)

        if self.request_id is None:
            self.request_id = request_id
            self.immutable_request = encoded
            self.cached_ack = {
                "accepted": not bool(errors),
                "reason": self.accepted_reason if not errors else self.rejection_reason,
                "counts": copy.deepcopy(counts),
            }
            response = copy.deepcopy(self.cached_ack)
            response["responseToAttempt"] = attempt
            response["delivery"] = "FIRST_RESULT"
            return response

        if request_id != self.request_id:
            return {"accepted": False, "errorClass": "SECOND_FINISH_ID_AFTER_TERMINAL"}
        if encoded != self.immutable_request:
            return {"accepted": False, "errorClass": "FINISH_REQUEST_CONTENT_COLLISION"}

        response = copy.deepcopy(self.cached_ack)
        response["responseToAttempt"] = attempt
        response["delivery"] = "CACHED_REPLAY"
        return response


def make_trial_fixture():
    identity = {
        "studyRunId": "v3b0q-finish-run1",
        "attemptOrdinal": 1,
        "trialId": "V3B0Q-NO_LOSS-C1",
        "probeId": "probe-c1",
        "challengeNonce": "a" * 64,
        "clientBootId": "b" * 64,
        "serverBootId": "c" * 64,
    }
    context = {
        "identity": identity,
        "candidateCertificateSha256": "d" * 64,
        "observationIds": ["ISSUE", "MID", "PRE_EXPIRY", "POST_EXPIRY"],
        "activationIssueAccepted": True,
        "lifecycleObservationIds": ["MID", "PRE_EXPIRY", "POST_EXPIRY"],
        "serverOracleMatchesPlan": True,
        "completedProbeSequences": list(range(1, 26)),
        "probeAttemptEventCount": 79,
        "probeAttemptLedgerCount": 79,
    }
    request = {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_TRIAL_FINISH",
        "trialFinishRequestId": "e" * 64,
        "candidateCertificateSha256": context["candidateCertificateSha256"],
        "observationIds": list(context["observationIds"]),
        "messageAttempt": 1,
    }
    request.update(identity)
    counts = {"observedProbeAttempts": context["probeAttemptEventCount"], "observedLifecycleEvaluations": 3}
    return context, request, counts


def make_matrix_fixture():
    identity = {"studyRunId": "v3b0q-finish-run1", "attemptOrdinal": 1}
    trial_ids = ["V3B0Q-NO_LOSS-C1", "V3B0Q-RESPONSE_DROP_2-C2", "V3B0Q-B2_COMPOSED_WORST-C3"]
    context = {
        "identity": identity,
        "planSha256": "1" * 64,
        "targetV3BPlanSha256": "2" * 64,
        "expectedTrialIds": trial_ids,
        "completedTrialIds": list(trial_ids),
        "serverAcceptedTrialIds": list(trial_ids),
    }
    request = {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_MATRIX_FINISH",
        "matrixFinishRequestId": "3" * 64,
        "planSha256": context["planSha256"],
        "targetV3BPlanSha256": context["targetV3BPlanSha256"],
        "completedTrialIds": list(trial_ids),
        "messageAttempt": 1,
    }
    request.update(identity)
    counts = {"completedTrialCount": 3, "serverAcceptedTrialCount": 3}
    return context, request, counts


def add_case(cases, name, passed, expected, actual):
    cases.append({"case": name, "pass": bool(passed), "expected": expected, "actual": actual})


def run_trial_cases():
    cases = []
    context, request, counts = make_trial_fixture()
    latch = FinishLatch("trialFinishRequestId", "NONE", "SAMPLE_SET_MISMATCH")
    accepted = latch.receive(request, trial_gate(request, context), counts)
    add_case(cases, "trial-finish-accept-four-checkpoints-three-lifecycle-evaluations",
             accepted["accepted"] is True and accepted["counts"] == counts,
             "accepted with four checkpoint outcomes and exactly three lifecycle evaluations", accepted)

    retry = copy.deepcopy(request)
    retry["messageAttempt"] = 2
    replay = latch.receive(retry, trial_gate(retry, context), counts)
    add_case(cases, "trial-finish-same-meaning-replay-changes-response-attempt-only",
             replay["accepted"] is True and replay["responseToAttempt"] == 2 and replay["counts"] == accepted["counts"],
             "cached accepted result, responseToAttempt=2, unchanged counts", replay)

    mutated = copy.deepcopy(retry)
    mutated["observationIds"] = ["ISSUE", "PRE_EXPIRY", "MID", "POST_EXPIRY"]
    mutation = latch.receive(mutated, trial_gate(mutated, context), counts)
    add_case(cases, "trial-finish-same-id-reordered-content-fails-without-rewrite",
             mutation.get("errorClass") == "FINISH_REQUEST_CONTENT_COLLISION" and latch.cached_ack["accepted"] is True,
             "mutation rejected; cached accepted terminal result unchanged", mutation)

    second_id = copy.deepcopy(retry)
    second_id["trialFinishRequestId"] = "f" * 64
    second = latch.receive(second_id, trial_gate(second_id, context), counts)
    add_case(cases, "trial-finish-second-id-after-terminal-rejected",
             second.get("errorClass") == "SECOND_FINISH_ID_AFTER_TERMINAL" and latch.cached_ack["accepted"] is True,
             "second finish ID rejected; cached terminal result unchanged", second)

    invalid_cases = []
    changed = copy.deepcopy(request)
    changed["observationIds"] = ["ISSUE", "PRE_EXPIRY", "MID", "POST_EXPIRY"]
    invalid_cases.append(("trial-finish-reordered-checkpoints", changed, context, "OBSERVATION_CHECKPOINT_ORDER_MISMATCH"))

    changed = copy.deepcopy(request)
    changed["observationIds"] = ["ISSUE", "MID", "MID", "POST_EXPIRY"]
    invalid_cases.append(("trial-finish-duplicate-checkpoint", changed, context, "OBSERVATION_CHECKPOINT_ORDER_MISMATCH"))

    changed_context = copy.deepcopy(context)
    changed_context["activationIssueAccepted"] = False
    invalid_cases.append(("trial-finish-missing-activation-issue-record", request, changed_context, "ACTIVATION_ISSUE_RECORD_MISSING"))

    changed_context = copy.deepcopy(context)
    changed_context["lifecycleObservationIds"] = ["MID", "POST_EXPIRY"]
    invalid_cases.append(("trial-finish-incomplete-lifecycle-ledger", request, changed_context, "LIFECYCLE_EVALUATION_SET_MISMATCH"))

    changed_context = copy.deepcopy(context)
    changed_context["serverOracleMatchesPlan"] = False
    invalid_cases.append(("trial-finish-server-oracle-disagrees-with-plan", request, changed_context, "SERVER_ORACLE_PLAN_MISMATCH"))

    changed_context = copy.deepcopy(context)
    changed_context["completedProbeSequences"] = list(range(1, 25))
    invalid_cases.append(("trial-finish-incomplete-probe-sequence-set", request, changed_context, "PROBE_SEQUENCE_SET_MISMATCH"))

    changed_context = copy.deepcopy(context)
    changed_context["probeAttemptLedgerCount"] = 78
    invalid_cases.append(("trial-finish-probe-attempt-count-ledger-mismatch", request, changed_context, "PROBE_ATTEMPT_COUNT_MISMATCH"))

    changed = copy.deepcopy(request)
    changed["candidateCertificateSha256"] = "0" * 64
    invalid_cases.append(("trial-finish-candidate-digest-mismatch", changed, context, "CANDIDATE_DIGEST_MISMATCH"))

    for name, candidate, candidate_context, expected_error in invalid_cases:
        errors = trial_gate(candidate, candidate_context)
        invalid_latch = FinishLatch("trialFinishRequestId", "NONE", "SAMPLE_SET_MISMATCH")
        result = invalid_latch.receive(candidate, errors, counts)
        add_case(cases, name,
                 (not result["accepted"] and expected_error in errors and
                  invalid_latch.cached_ack["accepted"] is False),
                 "fail closed with " + expected_error + " and freeze rejected result", result)
    return cases


def run_matrix_cases():
    cases = []
    context, request, counts = make_matrix_fixture()
    latch = FinishLatch("matrixFinishRequestId", "NONE", "INVALID_IDENTITY")
    accepted = latch.receive(request, matrix_gate(request, context), counts)
    add_case(cases, "matrix-finish-exact-three-accepted-trials",
             accepted["accepted"] is True and accepted["counts"] == counts,
             "accepted with exact ordered trial IDs and counts=3/3", accepted)

    retry = copy.deepcopy(request)
    retry["messageAttempt"] = 2
    replay = latch.receive(retry, matrix_gate(retry, context), counts)
    add_case(cases, "matrix-finish-same-meaning-replay-is-idempotent",
             replay["accepted"] is True and replay["responseToAttempt"] == 2 and replay["counts"] == accepted["counts"],
             "cached accepted result, responseToAttempt=2, unchanged counts", replay)

    mutated = copy.deepcopy(retry)
    mutated["completedTrialIds"] = list(reversed(mutated["completedTrialIds"]))
    mutation = latch.receive(mutated, matrix_gate(mutated, context), counts)
    add_case(cases, "matrix-finish-same-id-reordered-trials-fails-without-rewrite",
             mutation.get("errorClass") == "FINISH_REQUEST_CONTENT_COLLISION" and latch.cached_ack["accepted"] is True,
             "mutation rejected; cached accepted terminal result unchanged", mutation)

    second_id = copy.deepcopy(retry)
    second_id["matrixFinishRequestId"] = "4" * 64
    second = latch.receive(second_id, matrix_gate(second_id, context), counts)
    add_case(cases, "matrix-finish-second-id-after-terminal-rejected",
             second.get("errorClass") == "SECOND_FINISH_ID_AFTER_TERMINAL" and latch.cached_ack["accepted"] is True,
             "second finish ID rejected; cached terminal result unchanged", second)

    invalid_cases = []
    changed = copy.deepcopy(request)
    changed["completedTrialIds"] = list(reversed(changed["completedTrialIds"]))
    invalid_cases.append(("matrix-finish-reordered-trial-ids", changed, context, "COMPLETED_TRIAL_SET_OR_ORDER_MISMATCH"))

    changed = copy.deepcopy(request)
    changed["completedTrialIds"] = [context["expectedTrialIds"][0], context["expectedTrialIds"][0], context["expectedTrialIds"][2]]
    invalid_cases.append(("matrix-finish-duplicate-trial-id", changed, context, "COMPLETED_TRIAL_SET_OR_ORDER_MISMATCH"))

    changed = copy.deepcopy(request)
    changed["completedTrialIds"] = context["expectedTrialIds"][:2]
    invalid_cases.append(("matrix-finish-incomplete-trial-set", changed, context, "COMPLETED_TRIAL_SET_OR_ORDER_MISMATCH"))

    changed_context = copy.deepcopy(context)
    changed_context["serverAcceptedTrialIds"] = context["expectedTrialIds"][:2]
    invalid_cases.append(("matrix-finish-one-trial-not-server-accepted", request, changed_context, "SERVER_ACCEPTED_TRIAL_LEDGER_MISMATCH"))

    changed = copy.deepcopy(request)
    changed["targetV3BPlanSha256"] = "5" * 64
    invalid_cases.append(("matrix-finish-target-plan-hash-mismatch", changed, context, "PLAN_IDENTITY_MISMATCH"))

    for name, candidate, candidate_context, expected_error in invalid_cases:
        errors = matrix_gate(candidate, candidate_context)
        invalid_latch = FinishLatch("matrixFinishRequestId", "NONE", "INVALID_IDENTITY")
        result = invalid_latch.receive(candidate, errors, counts)
        add_case(cases, name,
                 (not result["accepted"] and expected_error in errors and
                  invalid_latch.cached_ack["accepted"] is False),
                 "fail closed with " + expected_error + " and freeze rejected result", result)
    return cases


def load_schema_validators(control_schema, completion_schema):
    # Keep this local checker reproducible without changing the host Python.
    dependency_dir = ROOT.parent / "work" / "schema_validation"
    sys.path.insert(0, str(dependency_dir))
    from jsonschema import Draft202012Validator, ValidationError
    from referencing import Registry, Resource

    schema_base = "https://rdinp.local/schemas/"
    documents = {
        CONTROL_SCHEMA.name: copy.deepcopy(control_schema),
        COMPLETION_SCHEMA.name: copy.deepcopy(completion_schema),
    }
    resources = []
    for name, document in documents.items():
        Draft202012Validator.check_schema(document)
        document["$id"] = schema_base + name
        resources.append((schema_base + name, Resource.from_contents(document)))
    registry = Registry().with_resources(resources)
    validators = {}
    for name in ("trialFinish", "trialFinishAck", "matrixFinish", "matrixFinishAck"):
        root_schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$ref": schema_base + COMPLETION_SCHEMA.name + "#/$defs/" + name,
        }
        validators[name] = Draft202012Validator(root_schema, registry=registry)
    return validators, ValidationError


def wire_trial_ack(request, terminal):
    counts = terminal["counts"]
    return {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_TRIAL_FINISH_ACK",
        "trialFinishRequestId": request["trialFinishRequestId"],
        "responseToAttempt": terminal["responseToAttempt"],
        "accepted": terminal["accepted"],
        "reason": terminal["reason"],
        "observedProbeAttempts": counts["observedProbeAttempts"],
        "observedLifecycleEvaluations": counts["observedLifecycleEvaluations"],
    }


def wire_matrix_ack(request, terminal, plan_sha256):
    counts = terminal["counts"]
    return {
        "protocol": "6G-RDINP",
        "version": "v3b0q-qualification-v3",
        "type": "B0_MATRIX_FINISH_ACK",
        "matrixFinishRequestId": request["matrixFinishRequestId"],
        "responseToAttempt": terminal["responseToAttempt"],
        "planSha256": plan_sha256,
        "accepted": terminal["accepted"],
        "reason": terminal["reason"],
        "completedTrialCount": counts["completedTrialCount"],
        "serverAcceptedTrialCount": counts["serverAcceptedTrialCount"],
    }


def run_schema_cases(validators, validation_error):
    cases = []

    trial_context, trial_request, trial_counts = make_trial_fixture()
    trial_latch = FinishLatch("trialFinishRequestId", "NONE", "SAMPLE_SET_MISMATCH")
    trial_accept = trial_latch.receive(trial_request, trial_gate(trial_request, trial_context), trial_counts)
    trial_accept_ack = wire_trial_ack(trial_request, trial_accept)

    rejected_trial_context = copy.deepcopy(trial_context)
    rejected_trial_context["activationIssueAccepted"] = False
    rejected_trial_latch = FinishLatch("trialFinishRequestId", "NONE", "SAMPLE_SET_MISMATCH")
    rejected_trial_terminal = rejected_trial_latch.receive(
        trial_request, trial_gate(trial_request, rejected_trial_context), trial_counts)
    trial_reject_ack = wire_trial_ack(trial_request, rejected_trial_terminal)

    matrix_context, matrix_request, matrix_counts = make_matrix_fixture()
    matrix_latch = FinishLatch("matrixFinishRequestId", "NONE", "INVALID_IDENTITY")
    matrix_accept = matrix_latch.receive(matrix_request, matrix_gate(matrix_request, matrix_context), matrix_counts)
    matrix_accept_ack = wire_matrix_ack(matrix_request, matrix_accept, matrix_context["planSha256"])

    rejected_matrix_context = copy.deepcopy(matrix_context)
    rejected_matrix_context["serverAcceptedTrialIds"] = matrix_context["expectedTrialIds"][:2]
    rejected_matrix_latch = FinishLatch("matrixFinishRequestId", "NONE", "INVALID_IDENTITY")
    rejected_matrix_terminal = rejected_matrix_latch.receive(
        matrix_request, matrix_gate(matrix_request, rejected_matrix_context), matrix_counts)
    matrix_reject_ack = wire_matrix_ack(matrix_request, rejected_matrix_terminal, matrix_context["planSha256"])

    def check(name, schema_name, instance, should_validate):
        try:
            validators[schema_name].validate(instance)
            validated = True
            error = None
        except validation_error as exc:
            validated = False
            error = str(exc.validator) if exc.validator else exc.__class__.__name__
        expected_match = validated == should_validate
        cases.append({
            "case": name,
            "pass": expected_match,
            "expectedSchemaValid": should_validate,
            "schemaValid": validated,
            "errorKeyword": error,
            "instanceSha256": hashlib.sha256(canonical(instance)).hexdigest(),
        })

    check("trial-finish-request-valid", "trialFinish", trial_request, True)
    check("trial-finish-accepted-ack-valid", "trialFinishAck", trial_accept_ack, True)
    check("trial-finish-rejected-ack-valid", "trialFinishAck", trial_reject_ack, True)
    check("matrix-finish-request-valid", "matrixFinish", matrix_request, True)
    check("matrix-finish-accepted-ack-valid", "matrixFinishAck", matrix_accept_ack, True)
    check("matrix-finish-rejected-ack-valid", "matrixFinishAck", matrix_reject_ack, True)

    malformed = copy.deepcopy(trial_request)
    malformed["observationIds"] = ["ISSUE", "PRE_EXPIRY", "MID", "POST_EXPIRY"]
    check("trial-finish-wrong-checkpoint-order-rejected", "trialFinish", malformed, False)
    malformed = copy.deepcopy(trial_request)
    malformed["observationIds"] = ["ISSUE", "MID", "MID", "POST_EXPIRY"]
    check("trial-finish-duplicate-checkpoint-rejected", "trialFinish", malformed, False)
    malformed = copy.deepcopy(trial_accept_ack)
    malformed["observedLifecycleEvaluations"] = 2
    check("trial-finish-accepted-ack-incomplete-lifecycle-count-rejected", "trialFinishAck", malformed, False)
    malformed = copy.deepcopy(trial_accept_ack)
    malformed["reason"] = "INVALID_IDENTITY"
    check("trial-finish-accepted-ack-non-none-reason-rejected", "trialFinishAck", malformed, False)
    malformed = copy.deepcopy(matrix_request)
    malformed["completedTrialIds"] = [malformed["completedTrialIds"][0]] * 2 + [malformed["completedTrialIds"][2]]
    check("matrix-finish-duplicate-trial-id-rejected", "matrixFinish", malformed, False)
    malformed = copy.deepcopy(matrix_accept_ack)
    malformed["serverAcceptedTrialCount"] = 2
    check("matrix-finish-accepted-ack-incomplete-count-rejected", "matrixFinishAck", malformed, False)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="create a new JSON result file; refuses overwrite")
    args = parser.parse_args()

    control_schema = read_json(CONTROL_SCHEMA)
    completion_schema = read_json(COMPLETION_SCHEMA)
    rejection_reasons = set(control_schema["$defs"]["rejectionReason"]["enum"])
    if not {"NONE", "SAMPLE_SET_MISMATCH", "INVALID_IDENTITY"}.issubset(set(control_schema["$defs"]["reasonCode"]["enum"])):
        raise ValueError("finish model uses an unavailable protocol reason code")
    if not {"SAMPLE_SET_MISMATCH", "INVALID_IDENTITY"}.issubset(rejection_reasons):
        raise ValueError("finish model uses an unavailable rejection reason")
    schema_validators, schema_validation_error = load_schema_validators(control_schema, completion_schema)
    trial_cases = run_trial_cases()
    matrix_cases = run_matrix_cases()
    schema_cases = run_schema_cases(schema_validators, schema_validation_error)
    failures = [case for case in trial_cases + matrix_cases + schema_cases if not case["pass"]]
    result = {
        "status": "PASS" if not failures else "FAIL",
        "scope": "synthetic V3-B0 trial/matrix FINISH semantic and Draft 2020-12 instance checks; process-lifetime replay only, no endpoint or durable-restart qualification",
        "trialCaseCount": len(trial_cases),
        "trialPassed": sum(1 for case in trial_cases if case["pass"]),
        "trialCases": trial_cases,
        "matrixCaseCount": len(matrix_cases),
        "matrixPassed": sum(1 for case in matrix_cases if case["pass"]),
        "matrixCases": matrix_cases,
        "schemaCaseCount": len(schema_cases),
        "schemaPassed": sum(1 for case in schema_cases if case["pass"]),
        "schemaCases": schema_cases,
        "failures": failures,
        "inputSha256": {
            "controlSchema": sha256_path(CONTROL_SCHEMA),
            "completionSchema": sha256_path(COMPLETION_SCHEMA),
        },
        "validatorSha256": sha256_path(Path(__file__).resolve()),
        "limitations": [
            "Synthetic state and identity fixtures only; the production server cache/ledger is not exercised.",
            "The latch models process-lifetime immutability only; durable persistence and crash/restart replay are not qualified.",
            "Local error classes are checked for fail-closed behavior; exact endpoint reason-code mapping remains an implementation gate.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
