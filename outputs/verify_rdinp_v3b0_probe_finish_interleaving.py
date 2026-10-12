#!/usr/bin/env python3
"""Check a non-binding composition of the V3-B0 PROBE and FINISH models.

This focuses on terminal-state ordering. It uses the existing PROBE reference
cache, but does not change the frozen draft schemas or test network endpoints.
"""
from __future__ import print_function

import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent
PROBE_MODEL = ROOT / "verify_rdinp_v3b0_probe_attempt_model.py"
FINISH_ACK_SCHEMA = ROOT / "rdinp-v3b0-clock-qualification-v3-trial-finish-collision-ack-candidate.schema.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-probe-finish-interleaving-check-v2-20260923.json"
IDENTITY = ("interleaving-run", 1, "interleaving-trial", "interleaving-probe",
            "a" * 64, "b" * 64, "c" * 64)


def load_probe_model():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("rdinp_v3b0_probe_model", str(PROBE_MODEL))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(path.read_bytes())


def load_finish_ack_validator():
    schema = json.loads(FINISH_ACK_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


class TrialEndpoint(object):
    """Candidate terminal latch; late contradictory packets fail host evidence."""

    def __init__(self, probe_model, identity, collision_ack_validator):
        self.probe_model = probe_model
        self.identity = tuple(identity)
        self.collision_ack_validator = collision_ack_validator
        self.probes = probe_model.ProbeServerCache()
        self.terminal = None
        self.post_terminal_events = []

    def receive_probe(self, sequence, request):
        if self.terminal is None:
            return self.probes.receive(self.identity, sequence, request)

        request_bytes = self.probe_model.canonical_bytes(request)
        request_digest = self.probe_model.sha256(request_bytes)
        attempt = request.get("messageAttempt")
        key = self.identity + (sequence, attempt)
        prior = self.probes.records.get(key)
        if prior is not None and prior["requestSha256"] == request_digest:
            self.post_terminal_events.append({"event": "LATE_IDENTICAL_REPLAY", "key": key})
            return copy.deepcopy(prior["response"]), "LATE_IDENTICAL_REPLAY"
        if prior is not None:
            event = "POST_TERMINAL_CONTENT_COLLISION"
        else:
            event = "POST_TERMINAL_UNSEEN_PROBE"
        self.post_terminal_events.append({
            "event": event,
            "key": key,
            "receivedRequestSha256": request_digest,
            "cachedRequestSha256": prior["requestSha256"] if prior is not None else None,
        })
        return None, event

    def finish(self, request_id, semantic_digest, message_attempt=1):
        if (not isinstance(message_attempt, int) or isinstance(message_attempt, bool) or
                not 1 <= message_attempt <= 9):
            raise ValueError("message_attempt must be an integer in 1..9")
        if self.terminal is not None:
            if (self.terminal["requestId"] == request_id and
                    self.terminal["semanticDigest"] == semantic_digest):
                replay_ack = copy.deepcopy(self.terminal["ack"])
                replay_ack["responseToAttempt"] = message_attempt
                return replay_ack, "CACHED_FINISH_ACK"
            if self.terminal["requestId"] == request_id:
                return {"accepted": False, "reason": "FINISH_REQUEST_CONTENT_COLLISION"}, "REQUEST_ID_COLLISION"
            return {"accepted": False, "reason": "SECOND_FINISH_ID_NOT_ALLOWED"}, "SECOND_FINISH_ID"

        decision = self.probes.trial_finish_decision(self.identity)
        ack = {
            "protocol": "6G-RDINP",
            "version": "v3b0q-qualification-v3",
            "type": "B0_TRIAL_FINISH_ACK",
            "trialFinishRequestId": request_id,
            "responseToAttempt": message_attempt,
            "accepted": decision["accepted"],
            "reason": decision["reason"],
            "observedProbeAttempts": len(self.probes.records),
            "observedLifecycleEvaluations": 0,
        }
        if decision["reason"] == "PROBE_ATTEMPT_CONTENT_COLLISION":
            errors = list(self.collision_ack_validator.iter_errors(ack))
            if errors:
                raise AssertionError("collision terminal ACK violates candidate schema: {}".format(
                    [error.message for error in errors]
                ))
        self.terminal = {
            "requestId": request_id,
            "semanticDigest": semantic_digest,
            "ack": copy.deepcopy(ack),
        }
        return ack, "FIRST_FINISH"

    @property
    def qualification_evidence_valid(self):
        return not any(event["event"] in (
            "POST_TERMINAL_CONTENT_COLLISION", "POST_TERMINAL_UNSEEN_PROBE"
        ) for event in self.post_terminal_events)


def run_cases(model, collision_ack_validator):
    cases = []

    def add(name, passed, observations):
        cases.append({"case": name, "passed": bool(passed), "observations": observations})

    req = model.make_request(IDENTITY, 4, 1, 1000, 100)
    altered = copy.deepcopy(req)
    altered["clientSendMonotonicNs"] = "101"

    before_collision = TrialEndpoint(model, IDENTITY, collision_ack_validator)
    before_collision.receive_probe(4, req)
    try:
        before_collision.receive_probe(4, altered)
    except model.ProbeError as error:
        collision = str(error)
    else:
        collision = "NOT_REJECTED"
    rejected_ack, _ = before_collision.finish("a" * 64, "finish-body-a")
    replay_ack, replay_status = before_collision.finish("a" * 64, "finish-body-a")
    add("collision-before-finish-produces-stable-rejected-terminal",
        collision == "PROBE_ATTEMPT_CONTENT_COLLISION" and
        rejected_ack["accepted"] is False and
        rejected_ack["reason"] == "PROBE_ATTEMPT_CONTENT_COLLISION" and
        replay_status == "CACHED_FINISH_ACK" and replay_ack == rejected_ack and
        not list(collision_ack_validator.iter_errors(rejected_ack)),
        {"collision": collision, "firstAck": rejected_ack, "replayStatus": replay_status,
         "candidateAckSchemaValid": not list(collision_ack_validator.iter_errors(rejected_ack))})
    replay_attempt_two_ack, replay_attempt_two_status = before_collision.finish(
        "a" * 64, "finish-body-a", message_attempt=2
    )
    first_semantics = {key: value for key, value in rejected_ack.items()
                       if key != "responseToAttempt"}
    replay_semantics = {key: value for key, value in replay_attempt_two_ack.items()
                        if key != "responseToAttempt"}
    add("finish-replay-rebinds-response-attempt-without-changing-semantic-terminal",
        replay_attempt_two_status == "CACHED_FINISH_ACK" and
        rejected_ack["responseToAttempt"] == 1 and
        replay_attempt_two_ack["responseToAttempt"] == 2 and
        first_semantics == replay_semantics and
        not list(collision_ack_validator.iter_errors(rejected_ack)) and
        not list(collision_ack_validator.iter_errors(replay_attempt_two_ack)),
        {"firstResponseToAttempt": rejected_ack["responseToAttempt"],
         "replayResponseToAttempt": replay_attempt_two_ack["responseToAttempt"],
         "semanticTerminalUnchanged": first_semantics == replay_semantics,
         "firstAckSchemaValid": not list(collision_ack_validator.iter_errors(rejected_ack)),
         "replayAckSchemaValid": not list(collision_ack_validator.iter_errors(replay_attempt_two_ack))})

    boundary_endpoint = TrialEndpoint(model, IDENTITY, collision_ack_validator)
    boundary_endpoint.receive_probe(4, req)
    try:
        boundary_endpoint.receive_probe(4, altered)
    except model.ProbeError:
        pass
    else:
        raise AssertionError("the boundary fixture did not latch a PROBE collision")
    invalid_attempts = [0, 10, -1, True, False, 1.0, "2", None]
    rejected_attempts = []
    for attempt in invalid_attempts:
        try:
            boundary_endpoint.finish("f" * 64, "finish-boundary", message_attempt=attempt)
        except ValueError:
            rejected_attempts.append(repr(attempt))
    upper_bound_ack, upper_bound_status = boundary_endpoint.finish(
        "f" * 64, "finish-boundary", message_attempt=9
    )
    upper_bound_replay, upper_bound_replay_status = boundary_endpoint.finish(
        "f" * 64, "finish-boundary", message_attempt=1
    )
    upper_semantics = {key: value for key, value in upper_bound_ack.items()
                       if key != "responseToAttempt"}
    replay_upper_semantics = {key: value for key, value in upper_bound_replay.items()
                              if key != "responseToAttempt"}
    add("finish-attempt-domain-rejects-invalid-types-without-consuming-terminal",
        len(rejected_attempts) == len(invalid_attempts) and
        upper_bound_status == "FIRST_FINISH" and
        upper_bound_ack["responseToAttempt"] == 9 and
        not list(collision_ack_validator.iter_errors(upper_bound_ack)) and
        upper_bound_replay_status == "CACHED_FINISH_ACK" and
        upper_bound_replay["responseToAttempt"] == 1 and
        upper_semantics == replay_upper_semantics,
        {"invalidAttemptValuesRejected": rejected_attempts,
         "invalidAttemptCount": len(invalid_attempts),
         "upperBoundStatus": upper_bound_status,
         "upperBoundResponseToAttempt": upper_bound_ack["responseToAttempt"],
         "upperBoundAckSchemaValid": not list(collision_ack_validator.iter_errors(upper_bound_ack)),
         "replayStatus": upper_bound_replay_status,
         "replayResponseToAttempt": upper_bound_replay["responseToAttempt"],
         "semanticTerminalUnchanged": upper_semantics == replay_upper_semantics})

    accepted_endpoint = TrialEndpoint(model, IDENTITY, collision_ack_validator)
    accepted_endpoint.receive_probe(4, req)
    accepted_ack, _ = accepted_endpoint.finish("b" * 64, "finish-body-b")
    exact_late_response, exact_late_status = accepted_endpoint.receive_probe(4, req)
    accepted_after_duplicate, _ = accepted_endpoint.finish("b" * 64, "finish-body-b")
    add("late-identical-replay-does-not-change-terminal",
        accepted_ack["accepted"] is True and exact_late_status == "LATE_IDENTICAL_REPLAY" and
        exact_late_response is not None and accepted_after_duplicate == accepted_ack and
        accepted_endpoint.qualification_evidence_valid,
        {"terminalAck": accepted_ack, "lateStatus": exact_late_status,
         "terminalAfterReplay": accepted_after_duplicate})

    late_collision_endpoint = TrialEndpoint(model, IDENTITY, collision_ack_validator)
    late_collision_endpoint.receive_probe(4, req)
    accepted_before_late_collision, _ = late_collision_endpoint.finish("c" * 64, "finish-body-c")
    late_collision, late_collision_status = None, None
    try:
        late_collision, late_collision_status = late_collision_endpoint.receive_probe(4, altered)
    except model.ProbeError as error:
        late_collision_status = str(error)
    terminal_after_late_collision, _ = late_collision_endpoint.finish("c" * 64, "finish-body-c")
    add("late-content-collision-cannot-rewrite-terminal-but-invalidates-package",
        accepted_before_late_collision["accepted"] is True and
        late_collision_status == "POST_TERMINAL_CONTENT_COLLISION" and
        late_collision is None and terminal_after_late_collision == accepted_before_late_collision and
        not late_collision_endpoint.qualification_evidence_valid,
        {"terminalBefore": accepted_before_late_collision,
         "latePacketStatus": late_collision_status,
         "terminalAfter": terminal_after_late_collision,
         "qualificationEvidenceValid": late_collision_endpoint.qualification_evidence_valid})

    same_id_changed_body, same_id_status = late_collision_endpoint.finish("c" * 64, "changed-body")
    same_terminal, _ = late_collision_endpoint.finish("c" * 64, "finish-body-c")
    add("finish-request-id-content-collision-does-not-rewrite-terminal",
        same_id_status == "REQUEST_ID_COLLISION" and
        same_id_changed_body["reason"] == "FINISH_REQUEST_CONTENT_COLLISION" and
        same_terminal == accepted_before_late_collision,
        {"collisionStatus": same_id_status, "terminalAfter": same_terminal})

    second_id_result, second_id_status = late_collision_endpoint.finish("d" * 64, "new-body")
    same_terminal, _ = late_collision_endpoint.finish("c" * 64, "finish-body-c")
    add("second-finish-id-cannot-create-new-terminal",
        second_id_status == "SECOND_FINISH_ID" and
        second_id_result["reason"] == "SECOND_FINISH_ID_NOT_ALLOWED" and
        same_terminal == accepted_before_late_collision,
        {"secondIdStatus": second_id_status, "terminalAfter": same_terminal})

    unseen_endpoint = TrialEndpoint(model, IDENTITY, collision_ack_validator)
    unseen_endpoint.receive_probe(4, req)
    first_ack, _ = unseen_endpoint.finish("e" * 64, "finish-body-e")
    unseen_req = model.make_request(IDENTITY, 5, 1, 2000, 200)
    _, unseen_status = unseen_endpoint.receive_probe(5, unseen_req)
    unchanged_ack, _ = unseen_endpoint.finish("e" * 64, "finish-body-e")
    add("unseen-post-terminal-probe-cannot-add-sample-or-change-ack",
        unseen_status == "POST_TERMINAL_UNSEEN_PROBE" and
        unchanged_ack == first_ack and not unseen_endpoint.qualification_evidence_valid,
        {"lateStatus": unseen_status, "terminalBefore": first_ack,
         "terminalAfter": unchanged_ack})

    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)

    model = load_probe_model()
    collision_ack_validator = load_finish_ack_validator()
    cases = run_cases(model, collision_ack_validator)
    result = {
        "study": "RDINP V3-B0.1 PROBE/FINISH terminal-interleaving reference model",
        "version": "probe-finish-interleaving-v4-schema-composed-attempt-bound",
        "status": "NON_BINDING_CANDIDATE_POLICY_NOT_ENDPOINT_EVIDENCE",
        "valid": all(case["passed"] for case in cases),
        "caseCount": len(cases),
        "passedCases": sum(1 for case in cases if case["passed"]),
        "productionSchemasModified": False,
        "endpointOrNetworkTested": False,
        "candidatePolicy": {
            "finishDecisionIsAbsorbing": True,
            "lateContradictoryProbeChangesPeerAck": False,
            "lateContradictoryProbeInvalidatesQualificationEvidence": True,
            "sameFinishIdSameMeaningReplaysCachedAck": True,
            "sameFinishIdDifferentMeaningChangesTerminal": False,
            "secondFinishIdChangesTerminal": False,
        },
        "input": {
            "checkerSha256": sha256_file(Path(__file__).resolve()),
            "probeModel": PROBE_MODEL.name,
            "probeModelSha256": sha256_file(PROBE_MODEL),
            "collisionFinishAckCandidateSchema": FINISH_ACK_SCHEMA.name,
            "collisionFinishAckCandidateSchemaSha256": sha256_file(FINISH_ACK_SCHEMA),
        },
        "cases": cases,
    }
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": result["valid"],
        "passedCases": result["passedCases"],
        "caseCount": result["caseCount"],
        "endpointOrNetworkTested": False,
        "result": str(output),
    }, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
