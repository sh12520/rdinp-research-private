"""Versioned automatic local evidence intersection: known, recovery, timeout.

No new online terminal semantics. Timeout is the no-delivered-final-reply subset.
Known/recovery delegate the pinned v1 without changing its resource contracts.
"""
import base64
import hashlib
import os
import shutil
import subprocess

import cross_runtime_signed_trace_resource_v1 as previous
import signed_intent_timeout_evidence_v1 as timeout_python
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict

ROOT = previous.ROOT
PINS = dict(previous.PINS, **timeout_python.PINS, **{
    "cross_runtime_signed_trace_resource_v1.py": "98f1c8bf027560619c0f06b2806e53d0337ca7bb1551b762856ae3c96c46f5b2",
    "signed_intent_timeout_evidence_v1.py": "bd17d3acad1c6b5f3eeb0f779a71cd944823c9ba9368c1371d0773aa44af15bf",
    "signed_intent_timeout_evidence_node_v1.js": "f85432020ca04d2faa6868ba35f6ff505953f46142fea88fba78526012cbfff6",
    "signed_intent_timeout_node_runner_v1.js": "5f869902110c90f132eaa7bbbffe54d9cc96f4c4da1342c088b950daa2662f51"})
FALSE_GATES = previous.FALSE_GATES
SIGNATURE_SCOPE = previous.SIGNATURE_SCOPE
AGREED_TIMEOUT_FIELDS = ("localSignedTimeoutEvidenceConsistent", "allSuppliedMessageSignaturesVerified",
    "suppliedTraceLossBindingVerified", "suppliedTraceTimeArithmeticConsistent",
    "requestLossBoundsHeldInGivenTrace", "responseLossBoundsHeldInGivenTrace", "localTraceTerminal",
    "localPrefixCandidateTerminal", "localCandidateTerminalDerived", "remoteResourceOutcome",
    "actualTimeoutCauseEstablished", "signatureScope", "manifest", "manifestJcsSha256")
PHASE_FIELDS = ("requestBoundHeldInGivenTrace", "responseBoundHeldInGivenTrace", "deliveredRequestCount",
    "generatedResponseCount", "observedLogicalDatagrams", "withinRegistered2ABudget",
    "requestArrivalResponseBindingVerified", "responseWireSha256")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _run_node_timeout(inputs):
    executable = shutil.which("node")
    if executable is None:
        raise ValueError("independent Node timeout runtime unavailable; no Python-only fallback")
    plan, trace, pairs, requests, qdrops, arrivals, sdrops, roster, neg, initiator, responder = inputs
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")
    envelope = {"contract": "RDINP-SIGNED-INTENT-TIMEOUT-RUNNER-V1-CANDIDATE",
        "planB64": b64(plan), "traceB64": b64(trace),
        "pairs": [[b64(q), None if s is None else b64(s)] for q, s in pairs],
        "requestHistories": [[b64(q) for q in h] for h in requests], "requestDrops": [list(h) for h in qdrops],
        "arrivalHistories": [[[b64(q), [b64(s) for s in replies]] for q, replies in h] for h in arrivals],
        "responseDrops": [list(h) for h in sdrops], "bindingsB64": b64(roster), "expectedNegotiationId": neg,
        "expectedInitiatorId": initiator, "expectedResponderId": responder}
    environment = os.environ.copy(); environment.pop("NODE_OPTIONS", None)
    process = subprocess.run([executable, str(ROOT / "signed_intent_timeout_node_runner_v1.js")],
        input=canonicalize(envelope), capture_output=True, cwd=ROOT, env=environment, shell=False,
        timeout=previous.NODE_TIMEOUT_SECONDS,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if process.returncode not in (0, 1):
        raise ValueError("Node timeout evidence process failed: exit " + str(process.returncode))
    if len(process.stdout) > previous.MAX_NODE_OUTPUT_BYTES:
        raise ValueError("Node timeout result exceeds local output cap")
    result = parse_strict(process.stdout); canonicalize(result)
    if type(result) is not dict or type(result.get("valid")) is not bool:
        raise ValueError("invalid Node timeout result contract")
    if process.returncode != (0 if result["valid"] else 1):
        raise ValueError("Node timeout exit/result disagree")
    return result


def _qualifiers(result, label):
    previous._assert_qualifiers(result, label)
    for name in FALSE_GATES:
        if result.get(name) is not False:
            raise ValueError(label + " missing/raised qualification gate: " + name)


def _match(py, node, fields, label):
    for name in fields:
        if name not in py or name not in node or canonicalize(py[name]) != canonicalize(node[name]):
            raise ValueError(label + " differs: " + name)


def _timeout_manifest(inputs):
    plan, trace, pairs, histories, qdrops, arrivals, sdrops, bindings, neg, initiator, responder = inputs
    return {"contract": "RDINP-SIGNED-INTENT-TIMEOUT-V1-CANDIDATE", "planWireSha256": _sha(plan),
        "traceWireSha256": _sha(trace), "callerBindingsWireSha256": _sha(bindings),
        "expectedNegotiationId": neg, "expectedInitiatorId": initiator, "expectedResponderId": responder,
        "phases": [{"selectedRequestWireSha256": _sha(q), "selectedResponseWireSha256": None if s is None else _sha(s),
            "requestSends": [{"wireSha256": _sha(raw), "dropped": bit} for raw, bit in zip(h, qbits)],
            "arrivals": [{"requestWireSha256": _sha(raw), "responseWireSha256": _sha(replies[0]),
                          "responseDropped": bit} for (raw, replies), bit in zip(a, sbits)]}
            for (q, s), h, qbits, a, sbits in zip(pairs, histories, qdrops, arrivals, sdrops)]}


def _bound(bits, bound):
    run = maximum = 0
    for bit in bits:
        if type(bit) is not bool:
            raise ValueError("strict finite loss boolean required")
        run = run + 1 if bit else 0; maximum = max(maximum, run)
    return maximum <= bound


def audit_cross_runtime_signed_trace_resource_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder, resource_bundle_raw):
    """Twelve mandatory inputs; archive bytes only for known, None for timeout/recovery."""
    result = {"valid": False, "errors": [], "pythonAudit": None, "nodeAudit": None,
        "crossRuntimeAgreementVerified": False, "sameInputEvidenceJoinVerified": False,
        "timeoutCrossRuntimeAgreementVerified": False, "selectedEvidenceBranch": None,
        "pythonSameArchiveReplayVerified": False, "nodeResourceProjectionBindingVerified": False,
        "allSuppliedMessageSignaturesVerified": False,
        "requestLossBoundsHeldInGivenTrace": False, "responseLossBoundsHeldInGivenTrace": False,
        "localTraceTerminal": None, "localPrefixCandidateTerminal": None, "localCandidateTerminalDerived": False,
        "remoteResourceOutcome": "UNKNOWN", "actualTimeoutCauseEstablished": False,
        "signatureScope": SIGNATURE_SCOPE, "fullInputFormalEquivalenceProof": False,
        "nodeAtomicSnapshotBindingVerified": False, "nodeResourceSnapshotReplayEquivalent": False,
        "acceptanceScope": "PYTHON_NODE_SIGNED_TRACE_RESOURCE_INTERSECTION_V2_CANDIDATE",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in FALSE_GATES})
    try:
        for raw, cap in ((plan_raw, 2*1024*1024), (trace_raw, 2*1024*1024), (bindings_raw, 128*1024)):
            if type(raw) is not bytes or len(raw) > cap:
                raise ValueError("bounded immutable raw plan/trace/roster bytes required")
        if resource_bundle_raw is not None and (type(resource_bundle_raw) is not bytes or
                len(resource_bundle_raw) > previous.python_archive.archive.MAX_BUNDLE_BYTES):
            raise ValueError("bounded immutable resource bytes or explicit None required")
        for name, digest in PINS.items():
            if _sha((ROOT/name).read_bytes()) != digest:
                raise ValueError("unreviewed v2 joined evidence dependency bytes: " + name)
        private = previous.python_raw._freeze_inputs(pairs, request_histories, request_drop_histories,
            arrival_histories, response_drop_histories)
        inputs = (plan_raw, trace_raw, private[0], private[1], private[2], private[3], private[4], bindings_raw,
            expected_negotiation_id, expected_initiator, expected_responder)
        trace = parse_strict(trace_raw); canonicalize(trace)
        terminal = trace.get("terminal")
        if terminal != "ASSUMPTION_BOUND_EXCEEDED":
            if terminal not in (*previous.python_raw.KNOWN, "RECOVERY_REQUIRED"):
                raise ValueError("unsupported trace branch; no fallback")
            delegated = previous.audit_cross_runtime_signed_trace_resource_bytes(*inputs, resource_bundle_raw)
            result["delegateAudit"] = delegated
            if delegated.get("valid") is not True:
                raise ValueError("pinned v1 evidence rejected: " + "; ".join(delegated.get("errors", [])))
            _qualifiers(delegated, "delegated v1")
            if delegated.get("acceptanceScope") != "PYTHON_NODE_SIGNED_TRACE_RESOURCE_INTERSECTION_V1_CANDIDATE":
                raise ValueError("delegated evidence acceptance scope differs")
            for name in ("crossRuntimeAgreementVerified", "sameInputEvidenceJoinVerified", "allSuppliedMessageSignaturesVerified"):
                if delegated.get(name) is not True:
                    raise ValueError("delegated evidence incomplete: " + name)
            if delegated.get("localTraceTerminal") != terminal or delegated.get("remoteResourceOutcome") != "UNKNOWN":
                raise ValueError("delegated branch/remote outcome differs")
            if (delegated.get("fullInputFormalEquivalenceProof") is not False or
                    delegated.get("nodeAtomicSnapshotBindingVerified") is not False or
                    delegated.get("nodeResourceSnapshotReplayEquivalent") is not False):
                raise ValueError("delegated evidence raised equivalence/SQLite scope")
            known = terminal in previous.python_raw.KNOWN
            for name in ("pythonSameArchiveReplayVerified", "nodeResourceProjectionBindingVerified", "localCandidateTerminalDerived"):
                if delegated.get(name) is not known:
                    raise ValueError("delegated known/recovery gate differs: " + name)
            if delegated.get("signatureScope") != SIGNATURE_SCOPE or (known and delegated.get("localPrefixCandidateTerminal") != terminal):
                raise ValueError("delegated prefix/signature scope differs")
            if any(type(delegated.get(name)) is not bool for name in
                   ("requestLossBoundsHeldInGivenTrace", "responseLossBoundsHeldInGivenTrace")):
                raise ValueError("delegated finite-loss summaries must be strict booleans")
            expected = _timeout_manifest(inputs)
            expected.update(contract="RDINP-SIGNED-TRACE-RESOURCE-JOIN-V1-CANDIDATE", suppliedTraceTerminal=terminal,
                resourceSnapshotManifestJcsSha256=None if not known else
                    previous.python_archive.archive._decode(resource_bundle_raw)["expectedManifestJcsSha256"])
            for phase, (q, _) in zip(expected["phases"], private[0]):
                phase["phaseId"] = parse_strict(q)["phaseId"]
            if canonicalize(delegated.get("manifest")) != canonicalize(expected) or \
                    delegated.get("manifestJcsSha256") != _sha(canonicalize(expected)):
                raise ValueError("delegated manifest differs from actual v2 private caller inputs")
            projection = {name: delegated[name] for name in (
                    "pythonAudit", "nodeAudit", "pythonSameArchiveReplayVerified", "nodeResourceProjectionBindingVerified",
                    "allSuppliedMessageSignaturesVerified", "requestLossBoundsHeldInGivenTrace", "responseLossBoundsHeldInGivenTrace",
                    "localTraceTerminal", "localPrefixCandidateTerminal", "localCandidateTerminalDerived", "manifest",
                    "manifestJcsSha256", "agreedSignedExchangeEvidence")}
            result.update(projection, valid=True, crossRuntimeAgreementVerified=True, sameInputEvidenceJoinVerified=True,
                selectedEvidenceBranch="KNOWN_RESOURCE" if terminal in previous.python_raw.KNOWN else "RECOVERY_REQUIRED")
            return result
        if resource_bundle_raw is not None:
            raise ValueError("INTENT timeout requires resource=None; no archive outcome promotion")
        py = timeout_python.audit_signed_intent_timeout_evidence_bytes(*inputs); result["pythonAudit"] = py
        if py.get("valid") is not True:
            raise ValueError("Python timeout evidence rejected: " + "; ".join(py.get("errors", [])))
        node = _run_node_timeout(inputs); result["nodeAudit"] = node
        if node.get("valid") is not True:
            raise ValueError("Node timeout evidence rejected: " + "; ".join(node.get("errors", [])))
        for label, child in (("Python", py), ("Node", node)):
            _qualifiers(child, label)
            for name in ("localSignedTimeoutEvidenceConsistent", "allSuppliedMessageSignaturesVerified",
                         "suppliedTraceLossBindingVerified", "suppliedTraceTimeArithmeticConsistent"):
                if child.get(name) is not True:
                    raise ValueError(label + " timeout gate incomplete: " + name)
            for name in ("localCandidateTerminalDerived", "atomicSnapshotBindingVerified", "localResourceCoRecordConsistent",
                         "actualTimeoutCauseEstablished", "nodeIndependentTimeoutJoinVerified"):
                if child.get(name) is not False:
                    raise ValueError(label + " timeout outcome/equivalence scope raised: " + name)
            if child.get("localPrefixCandidateTerminal") is not None or child.get("localTraceTerminal") != terminal or \
                    child.get("remoteResourceOutcome") != "UNKNOWN" or child.get("signatureScope") != SIGNATURE_SCOPE:
                raise ValueError(label + " timeout branch/signature scope differs")
            exchange = child.get("signedExchangeAudit", {})
            if child.get("traceAudit", {}).get("valid") is not True or exchange.get("valid") is not True or \
                    exchange.get("historyAudit", {}).get("valid") is not True or \
                    exchange.get("historyAudit", {}).get("prefixAudit", {}).get("valid") is not True:
                raise ValueError(label + " timeout signed/history/prefix/trace layer incomplete")
        if py.get("acceptanceScope") != "SIGNED_INTENT_TIMEOUT_PYTHON_V1_NO_DELIVERED_FINAL_RESPONSE_SUBSET" or \
                node.get("acceptanceScope") != "SIGNED_INTENT_TIMEOUT_NODE_V1_NO_DELIVERED_FINAL_RESPONSE_SUBSET":
            raise ValueError("timeout child acceptance scope differs")
        _match(py, node, AGREED_TIMEOUT_FIELDS, "cross-runtime timeout evidence")
        manifest = _timeout_manifest(inputs)
        if canonicalize(py["manifest"]) != canonicalize(manifest) or _sha(canonicalize(manifest)) != py["manifestJcsSha256"]:
            raise ValueError("agreed timeout manifest differs from actual private caller inputs/digest")
        plan = parse_strict(plan_raw); phases = []
        if any(len(items) != len(private[0]) for items in private[1:]):
            raise ValueError("timeout phase/occurrence cardinality differs")
        for i, (history, qdrops, arrivals, sdrops) in enumerate(zip(*private[1:])):
            if len(qdrops) != len(history) or len(sdrops) != len(arrivals):
                raise ValueError("timeout loss/occurrence cardinality differs")
            policy = plan["phases"][i]
            projection = {"requestBoundHeldInGivenTrace": _bound(qdrops, policy["requestLossBurstBound"]),
                "responseBoundHeldInGivenTrace": _bound(sdrops, policy["responseLossBurstBound"]),
                "deliveredRequestCount": len(arrivals), "generatedResponseCount": len(arrivals),
                "observedLogicalDatagrams": len(history)+len(arrivals),
                "withinRegistered2ABudget": len(history)+len(arrivals) <= 2*policy["maxAttempts"],
                "requestArrivalResponseBindingVerified": True,
                "responseWireSha256": [_sha(replies[0]) for _, replies in arrivals]}
            for label, child in (("Python", py), ("Node", node)):
                if len(child.get("phaseLossAudits", [])) != len(private[0]):
                    raise ValueError(label + " timeout phase loss layer cardinality differs")
                _match(projection, child["phaseLossAudits"][i], PHASE_FIELDS, label + " actual finite timeout projection")
            phases.append(projection)
        for name, phase_field in (("requestLossBoundsHeldInGivenTrace", "requestBoundHeldInGivenTrace"),
                                  ("responseLossBoundsHeldInGivenTrace", "responseBoundHeldInGivenTrace")):
            if type(py[name]) is not bool or py[name] is not all(p[phase_field] for p in phases):
                raise ValueError("timeout finite-loss summary not bound to actual occurrence lists")
        _match(py["signedExchangeAudit"], node["signedExchangeAudit"], previous.EXCHANGE_FIELDS,
               "cross-runtime timeout signed exchange")
        result.update(valid=True, crossRuntimeAgreementVerified=True, sameInputEvidenceJoinVerified=True,
            timeoutCrossRuntimeAgreementVerified=True, selectedEvidenceBranch="INTENT_TIMEOUT",
            allSuppliedMessageSignaturesVerified=True, localTraceTerminal=terminal,
            requestLossBoundsHeldInGivenTrace=py["requestLossBoundsHeldInGivenTrace"],
            responseLossBoundsHeldInGivenTrace=py["responseLossBoundsHeldInGivenTrace"],
            manifest=manifest, manifestJcsSha256=py["manifestJcsSha256"], agreedTimeoutPhaseLossEvidence=phases,
            agreedSignedExchangeEvidence={name: py["signedExchangeAudit"][name] for name in previous.EXCHANGE_FIELDS})
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError, UnicodeError,
            RecursionError, subprocess.TimeoutExpired) as exc:
        result["errors"].append(str(exc))
    return result
