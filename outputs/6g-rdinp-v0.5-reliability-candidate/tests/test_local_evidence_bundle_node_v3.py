"""Declared timing/finite loss differential tests, not host qualification."""

import base64
import copy
import hashlib
import json
import shutil
import subprocess
import unittest

import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from negotiation_phase_plan import validate_plan
from negotiation_terminal_trace import audit_bytes as audit_trace
from tests import test_local_evidence_bundle_node_v2 as fixtures
from tests.test_negotiation_message_pair import PLAN_RAW, encode
from tests.test_negotiation_terminal_trace import load_trace

NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node unavailable; no independent runtime result")
class NodeProtocolBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.NodeResourceBundleTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def node(self, raw, version=3):
        proc = subprocess.run([NODE, str(archive.ROOT / ("local_evidence_bundle_node_v%d.js" % version))],
            input=raw, capture_output=True, cwd=archive.ROOT, timeout=30)
        result = json.loads(proc.stdout)
        self.assertEqual(0 if result["valid"] else 1, proc.returncode, proc.stderr.decode())
        return result

    def export(self, data):
        return self.fixture.fixture.export(data)

    def assert_parity(self, raw, valid):
        node, py = self.node(raw), archive.replay_local_evidence_bundle_bytes(raw)
        self.assertEqual(valid, node["valid"], node["errors"])
        self.assertEqual(valid, py["valid"], py["errors"])
        return node, py

    def semantics(self, plan, trace=None, plan_sha=None):
        module = str(archive.ROOT / "negotiation_semantics_node_v1.js")
        code = "const m=require(%s),p=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(p.trace===null?m.auditPlan(p.plan):m.auditTrace(p.plan,p.trace,p.planSha)));" % json.dumps(module)
        proc = subprocess.run([NODE, "-e", code], input=encode({"plan": plan, "trace": trace,
            "planSha": plan_sha}), capture_output=True, timeout=30)
        self.assertEqual(0, proc.returncode, proc.stderr.decode())
        return json.loads(proc.stdout)

    def trace_mutation(self, change, reject=False):
        bundle = json.loads(self.export(self.fixture.build(reject)))
        old = bundle["traceWireSha256"]
        trace = json.loads(base64.b64decode(bundle["wires"][old]))
        change(trace)
        raw = encode(trace)
        new = hashlib.sha256(raw).hexdigest()
        del bundle["wires"][old]
        bundle["wires"][new] = base64.b64encode(raw).decode()
        bundle["traceWireSha256"] = new
        return self.fixture.rebind(bundle)

    def test_known_terminals_timing_loss_and_manifest_parity(self):
        for reject in (False, True):
            raw = self.export(self.fixture.build(reject))
            node, py = self.assert_parity(raw, True)
            self.assertEqual(py["jointAudit"]["manifestJcsSha256"], node["manifestJcsSha256"])
            for flag in ("protocolTimingReplayed", "planArithmeticReplayed", "finiteLossBoundsReplayed",
                         "knownTerminalTraceMessageBindingReplayed", "resourceCoreReplayed"):
                self.assertTrue(node[flag], flag)
            for flag in ("wireMessageSchemaValidated", "fullPythonAuditEquivalent", "deadlineIndependentlyVerified",
                         "captureProvenanceVerified", "lossObservationProvenanceVerified", "signatureVerified",
                         "futureLossBoundQualified", "hostEvidenceQualified", "fullProtocolQualified"):
                self.assertFalse(node[flag], flag)
            self.assertTrue(node["protocolSummary"]["requestLossBoundsHeldInGivenTrace"])
            self.assertTrue(node["protocolSummary"]["responseLossBoundsHeldInGivenTrace"])

    def test_prior_timing_scope_gap_is_closed_with_coordinated_rehash(self):
        raw = self.trace_mutation(lambda t: t["phases"][0].update(completedAtMs=480))
        self.assertTrue(self.node(raw, 2)["valid"])
        self.assert_parity(raw, False)

    def test_trace_field_identity_and_semantic_controls(self):
        changes = [lambda t: t.update(unsafeApproval=True),
                   lambda t: t.update(hostEvidenceQualified=True),
                   lambda t: t.update(sourcePlanSha256="0" * 64),
                   lambda t: t.update(planId="another"),
                   lambda t: t["phases"][0].update(startMs=1),
                   lambda t: t["phases"][0].update(startMs=True),
                   lambda t: t["phases"][1].update(startMs=480),
                   lambda t: t["phases"][1].update(startMs=468),
                   lambda t: t["phases"][0].update(responseToAttempt=2),
                   lambda t: t["phases"][0].update(responseDigest="0" * 64),
                   lambda t: t["phases"][2].update(boundDecisionDigest="0" * 64),
                   lambda t: t["resourceEffects"].update(commitCount=2),
                   lambda t: t["resourceEffects"].update(disposition="UNKNOWN"),
                   lambda t: t.update(terminalAtMs=1905),
                   lambda t: t.update(terminalAtMs=2000)]
        for index, change in enumerate(changes):
            # Separate ledgers are created by each fixture build; cleanup remains local.
            with self.subTest(index=index):
                self.assert_parity(self.trace_mutation(change), False)

    def test_reject_terminal_equal_deadline_is_not_success(self):
        raw = self.trace_mutation(lambda t: t.update(terminalAtMs=1000), reject=True)
        self.assertTrue(self.node(raw, 2)["valid"])
        self.assert_parity(raw, False)

    def test_valid_retries_and_dropped_requests_preserve_finite_scopes(self):
        data = self.fixture.build()
        self.fixture.fixture.fixture.extra_attempt(data, persist=True)
        request = json.loads(self.fixture.fixture.fixture.extra_request(data, phase_index=1))
        request["messageId"] = "00000000-0000-4000-8000-000000000098"
        request["signature"]["nonce"] = "synthetic-dropped-replay"
        request["signature"]["value"] = "eyJhbGciOiJFZERTQSJ9..c3ludGhldGlj98"
        request = encode(request)
        data[3][1].append(request)
        data[4][1].append(True)
        data[1]["phases"][1]["requestAttemptsSent"] = 2
        node, py = self.assert_parity(self.export(data), True)
        phases = node["protocolSummary"]["phaseResults"]
        self.assertEqual((2, 2), (phases[0]["requestActualSendCount"], phases[0]["responseActualSendCount"]))
        self.assertEqual((2, 1), (phases[1]["requestActualSendCount"], phases[1]["responseActualSendCount"]))
        self.assertEqual(py["jointAudit"]["responseLossBoundsHeldInGivenTrace"], node["protocolSummary"]["responseLossBoundsHeldInGivenTrace"])

    def test_response_loss_failure_is_evaluated_not_qualification(self):
        data = self.fixture.build()
        data[3][0] *= 4
        data[4][0] *= 4
        data[5][0] *= 4
        data[6][0] = [True, True, True, False]
        data[1]["phases"][0]["requestAttemptsSent"] = 4
        node, py = self.assert_parity(self.export(data), True)
        summary = node["protocolSummary"]
        self.assertFalse(summary["responseLossBoundsHeldInGivenTrace"])
        self.assertEqual(3, summary["phaseResults"][0]["responseMaxConsecutiveLoss"])
        self.assertEqual(3, summary["phaseResults"][0]["additionalSameAttemptSends"])
        self.assertFalse(py["jointAudit"]["responseLossBoundsHeldInGivenTrace"])
        self.assertFalse(node["futureLossBoundQualified"])

    def test_request_loss_failure_evaluates_actual_sends_not_unique_attempts(self):
        data = self.fixture.build()
        data[3][0] *= 4
        data[4][0] = [True, True, True, False]
        data[1]["phases"][0]["requestAttemptsSent"] = 4
        node, py = self.assert_parity(self.export(data), True)
        self.assertFalse(node["protocolSummary"]["requestLossBoundsHeldInGivenTrace"])
        self.assertFalse(py["jointAudit"]["requestLossBoundsHeldInGivenTrace"])
        self.assertEqual(1, node["protocolSummary"]["phaseResults"][0]["responseActualSendCount"])

    def test_phase_scoped_loss_not_concatenated_across_replay(self):
        data = self.fixture.build()
        for i in (0, 1):
            data[3][i] *= 3
            data[4][i] *= 3
            data[5][i] *= 3
            data[1]["phases"][i]["requestAttemptsSent"] = 3
        data[6][0], data[6][1] = [False, True, True], [True, True, False]
        node, py = self.assert_parity(self.export(data), True)
        self.assertTrue(node["protocolSummary"]["responseLossBoundsHeldInGivenTrace"])
        self.assertTrue(py["jointAudit"]["responseLossBoundsHeldInGivenTrace"])
        self.assertEqual([2, 2], [p["responseMaxConsecutiveLoss"] for p in node["protocolSummary"]["phaseResults"][:2]])

    def test_reordered_arrivals_keep_response_send_order(self):
        data = self.fixture.build()
        self.fixture.fixture.fixture.extra_attempt(data, persist=True)
        data[5][0].reverse()
        data[6][0].reverse()
        node, _ = self.assert_parity(self.export(data), True)
        self.assertEqual(2, node["protocolSummary"]["phaseResults"][0]["responseActualSendCount"])

    def test_regressing_attempt_egress_is_rejected(self):
        # Export of invalid histories must fail; mutate a formerly valid archive.
        valid = self.fixture.build()
        self.fixture.fixture.fixture.extra_attempt(valid, persist=True)
        bundle = json.loads(self.export(valid))
        bundle["phases"][0]["requestSends"].append(dict(bundle["phases"][0]["requestSends"][0], dropped=True))
        old = bundle["traceWireSha256"]
        trace = json.loads(base64.b64decode(bundle["wires"][old]))
        trace["phases"][0]["requestAttemptsSent"] = 3
        raw_trace = encode(trace)
        new = hashlib.sha256(raw_trace).hexdigest()
        del bundle["wires"][old]
        bundle["wires"][new] = base64.b64encode(raw_trace).decode()
        bundle["traceWireSha256"] = new
        raw = self.fixture.rebind(bundle)
        self.assertTrue(self.node(raw, 2)["valid"])
        self.assert_parity(raw, False)

    def dropped_retry_bundle(self):
        data = self.fixture.build()
        request_raw = self.fixture.fixture.fixture.extra_request(data)
        data[3][0].append(request_raw)
        data[4][0].append(True)
        data[1]["phases"][0]["requestAttemptsSent"] = 2
        return json.loads(self.export(data))

    def changed_dropped_wire(self, bundle, change):
        ref = bundle["phases"][0]["requestSends"][1]
        old = ref["wireSha256"]
        request = json.loads(base64.b64decode(bundle["wires"][old]))
        change(request)
        raw = encode(request)
        new = hashlib.sha256(raw).hexdigest()
        del bundle["wires"][old]
        bundle["wires"][new] = base64.b64encode(raw).decode()
        ref["wireSha256"] = new
        return self.fixture.rebind(bundle)

    def test_new_attempt_cannot_reuse_signature_object_bytes(self):
        bundle = self.dropped_retry_bundle()
        first = json.loads(base64.b64decode(bundle["wires"][bundle["phases"][0]["selectedRequestWireSha256"]]))
        raw = self.changed_dropped_wire(bundle, lambda r: r["signature"].update(value=first["signature"]["value"]))
        self.assertTrue(self.node(raw, 2)["valid"])
        self.assert_parity(raw, False)

    def test_remaining_wire_schema_scope_difference_is_explicit(self):
        raw = self.changed_dropped_wire(self.dropped_retry_bundle(), lambda r: r.update(unregisteredWireField="not-allowed"))
        node = self.node(raw)
        self.assertTrue(node["valid"], node["errors"])
        self.assertFalse(node["wireMessageSchemaValidated"])
        self.assertFalse(node["fullPythonAuditEquivalent"])
        self.assertFalse(archive.replay_local_evidence_bundle_bytes(raw)["valid"])

    def test_plan_formula_and_overflow_differential(self):
        original = json.loads(PLAN_RAW)
        changes = [lambda p: p.update(qualificationStatus="QUALIFIED"),
                   lambda p: p.update(resourceLeaseProofStatus="PROVEN"),
                   lambda p: p.update(maxWireDatagrams=71),
                   lambda p: p.update(resourceReleaseDeadlineMs=2151),
                   lambda p: p["phases"][0].update(maxAttempts=3),
                   lambda p: p["phases"][0].update(completionGuardMs=469),
                   lambda p: p["phases"][0].update(phaseDeadlineMs=470),
                   lambda p: p["phases"][0].update(retryIntervalMs=9007199254740991),
                   lambda p: p.update(resourceLeaseMs=9007199254740991),
                   lambda p: p["phases"][3].update(transitionBudgetMs=1),
                   lambda p: p.update(rejectTerminalDeadlineMs=970),
                   lambda p: p.update(terminalDeadlineMs=1950)]
        self.assertTrue(self.semantics(original)["valid"])
        for index, change in enumerate(changes):
            plan = copy.deepcopy(original)
            change(plan)
            with self.subTest(index=index):
                self.assertTrue(validate_plan(plan))
                self.assertFalse(self.semantics(plan)["valid"])

    def test_attempt_formula_both_directions_candidate_bound_grid(self):
        plans, identities = [], []
        for bq in range(17):
            for br in range(17):
                plan = json.loads(PLAN_RAW)
                attempts = (bq + 1) * (br + 1)
                guard = (attempts - 1) * 50 + 70
                deadline = guard + 10
                for p in plan["phases"]:
                    p.update(requestLossBurstBound=bq, responseLossBurstBound=br,
                             maxAttempts=attempts, completionGuardMs=guard, phaseDeadlineMs=deadline)
                plan.update(rejectTerminalDeadlineMs=2 * deadline + 11, terminalDeadlineMs=4 * deadline + 31,
                    rejectMaxWireDatagrams=4 * attempts, maxWireDatagrams=8 * attempts,
                    resourceLeaseMs=4 * deadline + 32, resourceReleaseDeadlineMs=4 * deadline + 82)
                with self.subTest(bq=bq, br=br):
                    self.assertEqual([], validate_plan(plan))
                plans.append(plan)
                identities.append((bq, br))
        # All 289 existing candidate-bound pairs in one independent Node process.
        # This is arithmetic conformance, not a formal host experiment matrix.
        module = str(archive.ROOT / "negotiation_semantics_node_v1.js")
        code = "const m=require(%s),ps=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(ps.map(p=>m.auditPlan(p))));" % json.dumps(module)
        proc = subprocess.run([NODE, "-e", code], input=encode(plans), capture_output=True, timeout=30)
        self.assertEqual(0, proc.returncode, proc.stderr.decode())
        results = json.loads(proc.stdout)
        self.assertEqual(289, len(results))
        for identity, result in zip(identities, results):
            self.assertTrue(result["valid"], (identity, result["errors"]))

    def test_timeout_recovery_and_exact_sum_negative_trace_controls(self):
        plan, plan_sha = json.loads(PLAN_RAW), hashlib.sha256(PLAN_RAW).hexdigest()
        timeout = load_trace("assumption-exceeded-synthetic-trace.json")
        before_timeout = copy.deepcopy(timeout)
        last = before_timeout["phases"][-1]
        before_timeout["terminalAtMs"] = last["startMs"] + plan["phases"][len(before_timeout["phases"]) - 1]["phaseDeadlineMs"] - 1
        known_recovery = load_trace("committed-synthetic-trace.json")
        known_recovery["terminal"] = "RECOVERY_REQUIRED"
        known_recovery["resourceEffects"].update(disposition="UNKNOWN", commitCount=0)
        overflow = load_trace("committed-synthetic-trace.json")
        overflow["phases"][1]["startMs"] = 9007199254740991
        for trace in (before_timeout, known_recovery, overflow):
            self.assertFalse(audit_trace(PLAN_RAW, encode(trace))["valid"])
            self.assertFalse(self.semantics(plan, trace, plan_sha)["valid"])

    def test_unknown_and_recovery_trace_semantics_are_not_known_terminals(self):
        plan, plan_sha = json.loads(PLAN_RAW), hashlib.sha256(PLAN_RAW).hexdigest()
        traces = [load_trace("assumption-exceeded-synthetic-trace.json")]
        conflict = load_trace("rejected-synthetic-trace.json")
        conflict.update(terminal="RECOVERY_REQUIRED")
        conflict["phases"][1]["responseDigest"] = "d" * 64
        conflict["resourceEffects"]["disposition"] = "UNKNOWN"
        traces.append(conflict)
        pending = load_trace("committed-synthetic-trace.json")
        pending.update(terminal="RECOVERY_REQUIRED", terminalAtMs=1440)
        pending["phases"] = pending["phases"][:3]
        pending["phases"][2].update(completedAtMs=None, responseToAttempt=None, responseDigest=None, resultKind=None)
        pending["resourceEffects"].update(disposition="UNKNOWN", commitCount=0)
        traces.append(pending)
        for trace in traces:
            self.assertTrue(audit_trace(PLAN_RAW, encode(trace))["valid"])
            self.assertTrue(self.semantics(plan, trace, plan_sha)["valid"])
            changed = copy.deepcopy(trace)
            changed["terminal"] = "RESOURCE_REJECTED"
            self.assertFalse(audit_trace(PLAN_RAW, encode(changed))["valid"])
            self.assertFalse(self.semantics(plan, changed, plan_sha)["valid"])


if __name__ == "__main__":
    unittest.main()
