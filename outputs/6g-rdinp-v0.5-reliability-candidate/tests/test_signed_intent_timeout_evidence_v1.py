"""Local synthetic timeout subset; no remote resource or timeout-cause proof."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

import signed_intent_timeout_evidence_v1 as gate
from jcs_integer_profile import canonicalize
from tests import test_signed_trace_resource_evidence_v1 as fixtures


@unittest.skipUnless(fixtures.exchange_tests.NODE, "memory-only signer unavailable")
class SignedIntentTimeoutEvidenceV1Tests(unittest.TestCase):
    def setUp(self):
        self.source = fixtures.SignedTraceResourceEvidenceV1Tests(methodName="runTest")
        self.source.setUp(); self.addCleanup(self.source.doCleanups)

    def vector(self, count=1, generated=False, q=fixtures.JWS, s=fixtures.COSE, reject=False):
        data = self.source.build(q, s, reject)
        for index in (2, 3, 4, 5, 6):
            data[index] = data[index][:count]
        data[2][-1][1] = None
        if generated:
            data[6][-1] = [True]
        else:
            data[4][-1] = [True]; data[5][-1] = []; data[6][-1] = []
        trace = json.loads(data[1]); trace["phases"] = trace["phases"][:count]
        trace["terminal"] = "ASSUMPTION_BOUND_EXCEEDED"
        phase = trace["phases"][-1]
        for field in ("completedAtMs", "responseToAttempt", "responseDigest", "resultKind"):
            phase[field] = None
        trace["terminalAtMs"] = phase["startMs"] + json.loads(data[0])["phases"][count-1]["phaseDeadlineMs"]
        trace["resourceEffects"] = {"reserveCount": 0, "rejectCount": 0,
            "commitCount": 0, "releaseCount": 0, "disposition": "UNKNOWN"}
        data[1] = canonicalize(trace)
        return data[:11]

    def check(self, data, want=True):
        result = gate.audit_signed_intent_timeout_evidence_bytes(*data)
        self.assertEqual(want, result["valid"], result["errors"])
        for name in gate.FALSE_GATES:
            self.assertIs(result[name], False, name)
        for name in ("localCandidateTerminalDerived", "atomicSnapshotBindingVerified",
                     "localResourceCoRecordConsistent", "actualTimeoutCauseEstablished",
                     "nodeIndependentTimeoutJoinVerified"):
            self.assertFalse(result[name], name)
        self.assertEqual("UNKNOWN", result["remoteResourceOutcome"])
        self.assertIsNone(result["localPrefixCandidateTerminal"])
        if want:
            self.assertEqual(hashlib.sha256(canonicalize(result["manifest"])).hexdigest(),
                             result["manifestJcsSha256"])
        else:
            self.assertNotIn("manifest", result)
        return result

    def test_initial_replay_dropped_request_and_generated_lost_reply_all_formats(self):
        for q in (fixtures.JWS, fixtures.COSE):
            for s in (fixtures.JWS, fixtures.COSE):
                for count in (1, 2):
                    for generated in (False, True):
                        self.check(self.vector(count, generated, q, s))
        # A signed prior rejection does not turn unconfirmed replay into known rejection.
        self.check(self.vector(2, True, reject=True))

    def test_nonselected_and_dropped_bad_signatures_rejected(self):
        for format in (fixtures.JWS, fixtures.COSE):
            data = self.vector(2, True, format, format)
            qraw = self.source.source.extra(self.source.exchange_args(data), 1)
            reply = self.source.source.reply(self.source.exchange_args(data), 1, qraw)
            data[3][-1].append(qraw); data[4][-1].append(False)
            data[5][-1].append([qraw, [reply]]); data[6][-1].append(True)
            data[2][-1][0] = qraw
            trace = json.loads(data[1]); trace["phases"][-1]["requestAttemptsSent"] = 2
            data[1] = canonicalize(trace); self.check(data)
            bad = copy.deepcopy(data); body = json.loads(reply); body["createdAt"] = "2026-09-24T00:00:01Z"
            bad[5][-1][-1][1][0] = canonicalize(body); self.check(bad, False)
            bad = self.vector(1, False, format, format)
            body = json.loads(bad[3][0][0]); body["createdAt"] = "2026-09-24T00:00:01Z"
            bad[3][0][0] = canonicalize(body); bad[2][0][0] = bad[3][0][0]
            self.check(bad, False)

    def test_trace_and_loss_identity_counts_and_selected_delivery(self):
        original = self.vector(2, True)
        mutations = []
        bad = copy.deepcopy(original); bad[4][-1] = [True]; mutations.append(bad)
        bad = copy.deepcopy(original); bad[6][0] = [True]; mutations.append(bad)
        bad = copy.deepcopy(original); bad[6][-1] = [False]; mutations.append(bad)
        bad = copy.deepcopy(original); bad[4][-1] = [1]; mutations.append(bad)
        for field, value in (("responseDigest", "f"*64), ("responseToAttempt", 2),
                             ("resultKind", "REJECT"), ("requestAttemptsSent", 2)):
            bad = copy.deepcopy(original); trace = json.loads(bad[1]); trace["phases"][0][field] = value
            bad[1] = canonicalize(trace); mutations.append(bad)
        for bad in mutations: self.check(bad, False)

    def test_deadline_boundary_wrong_terminal_resource_promotion_and_phase_count(self):
        original = self.vector()
        for delta, want in ((-1, False), (0, True), (1, True), (521, False)):
            data = copy.deepcopy(original); trace = json.loads(data[1]); trace["terminalAtMs"] += delta
            data[1] = canonicalize(trace); self.check(data, want)
        for terminal in ("RESOURCE_REJECTED", "RECOVERY_REQUIRED", "RESOURCE_COMMITTED"):
            data = copy.deepcopy(original); trace = json.loads(data[1]); trace["terminal"] = terminal
            data[1] = canonicalize(trace); self.check(data, False)
        for disposition in ("REJECTED", "CONFIRMED", "AVAILABLE"):
            data = copy.deepcopy(original); trace = json.loads(data[1]); trace["resourceEffects"]["disposition"] = disposition
            data[1] = canonicalize(trace); self.check(data, False)
        self.check(self.source.build()[:11], False)

    def test_finite_bound_false_and_true_do_not_establish_timeout_cause(self):
        data = self.vector(1, False)
        data[3][0] *= 3; data[4][0] *= 3
        trace = json.loads(data[1]); trace["phases"][0]["requestAttemptsSent"] = 3; data[1] = canonicalize(trace)
        self.assertFalse(self.check(data)["requestLossBoundsHeldInGivenTrace"])
        data = self.vector(1, True)
        data[3][0] *= 3; data[4][0] *= 3; data[5][0] *= 3; data[6][0] *= 3
        trace = json.loads(data[1]); trace["phases"][0]["requestAttemptsSent"] = 3; data[1] = canonicalize(trace)
        self.assertFalse(self.check(data)["responseLossBoundsHeldInGivenTrace"])
        result = self.check(self.vector(1, False))
        self.assertTrue(result["requestLossBoundsHeldInGivenTrace"])
        self.assertTrue(result["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(result["actualTimeoutCauseEstablished"])

    def test_native_shapes_caps_and_dependency_drift_fail_closed(self):
        data = self.vector()
        for index, value in ((0, b" "*(2*1024*1024+1)), (1, bytearray(data[1])),
                             (2, "not-native"), (7, b" "*(128*1024+1))):
            bad = copy.deepcopy(data); bad[index] = value; self.check(bad, False)
        for name in gate.PINS:
            with patch.dict(gate.PINS, {name: "0"*64}): self.check(data, False)

    def test_mutable_caller_is_not_recaptured_after_signed_child(self):
        data = self.vector(1, True)
        actual = gate.reference.signed_gate.audit_signed_client_exchanges_bytes
        def mutate(*args):
            checked = actual(*args); data[6][0][0] = False; return checked
        with patch.object(gate.reference.signed_gate, "audit_signed_client_exchanges_bytes", mutate):
            self.check(data)
        self.check(data, False)
