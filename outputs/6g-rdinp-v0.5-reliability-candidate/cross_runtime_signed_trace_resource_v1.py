"""Fail-closed same-input Python/Node signed trace, finite loss and resource join.

Local conformance only. Known outcomes replay one immutable archive; recovery
has no resource archive. Node is independent and does not execute SQLite.
"""
import base64
import hashlib
import os
import shutil
import subprocess

import signed_trace_resource_archive_v1 as python_archive
import signed_trace_resource_evidence_v1 as python_raw
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict

ROOT = python_raw.ROOT
PINS = dict(python_archive.PINS, **{
    "negotiation-message.schema.json": "bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd",
    "negotiation-phase-plan.schema.json": "15b05275c93b1c7578aa0e1bfeee2cbac094914c2f2d8db78d7aa790b0effa67",
    "local_evidence_bundle_node_v1.js": "4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f",
    "negotiation_semantics_node_v1.js": "21cf36a8fe904fd03eb60d67e3bdb44bf65d43999dfa3d8b169f7119bbfcfec8",
    "negotiation_message_schema_node_v1.js": "d1079c4bcbb8d73f4fe911f42ef19a4d45f54505287da5148efcedf23547dba4",
    "security/verify_jws_es256_node_v1.js": "467b9c0ea942d9c0ec13d80d899acc20ee4f3c8405903e24d28a3718ca4bc0ae",
    "security/verify_cose_es256_node_v1.js": "ecbb01a45d0306234f6c595af20b0ec641ce648a1673347116c42b43e5ddc1d6",
    "signed_http_request_node_v1.js": "8a4476f35e05a3c6857923957ab2ff8bc9771109657121c4524f11bacade523d",
    "signed_http_pair_node_v1.js": "626beff383166367a914cc3b538a84552b6b319514e08b87a37236ee97efa0b1",
    "local-message-key-bindings-v1.schema.json": "f08d025a86f897e755c37169c1f9683116de2f090e1426bec94c231e2e56475a",
    "signed_client_prefix_node_v1.js": "4c09b673565c1a909780aae8ba4d7c7a94d9592a78af5aa941f82e8ad97d2aa2",
    "signed_client_history_node_v1.js": "2e638d7bdede96f9d39025aa4fbc453156f0390ca25fac44edcc0f97fb9892b9",
    "signed_client_exchanges_node_v1.js": "642401b17b1d7ae3a489575944c9fd9cc117266bf65135ff81c7b77b3eef7df8",
    "local_evidence_bundle_node_v4.js": "8a15e98369cfd473ad3ec5d3d14cfa994131fe5a0efa33c976dc752d5e753bce",
    "signed_trace_resource_archive_v1.py": "d9bcad9c67650174450b29fa30d269325993f29587a243954f39197d96a381ea",
    "signed_trace_resource_evidence_node_v1.js": "e906ab743c61230fc365879092b5732b10616fde5db24790460070522384d659",
    "signed_trace_resource_node_runner_v1.js": "e63e9d0de8aebb1b452a75807b4815ef6302205c1d94f022f9bc9c1b55d118d9"
})
MANDATORY_CHILD_FALSE_GATES = python_raw.FALSE_GATES
FALSE_GATES = (*MANDATORY_CHILD_FALSE_GATES, "archiveSourceAuthenticated")
SIGNATURE_SCOPE = "SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY"
MAX_NODE_OUTPUT_BYTES = 16 * 1024 * 1024  # Post-capture check, not memory isolation.
NODE_TIMEOUT_SECONDS = 30  # Local tool limit, not a protocol deadline.
AGREED_FIELDS = ("localSignedEvidenceChainConsistent", "allSuppliedMessageSignaturesVerified",
    "suppliedTraceLossBindingVerified", "suppliedTraceTimeArithmeticConsistent",
    "localResourceCoRecordConsistent", "requestLossBoundsHeldInGivenTrace", "responseLossBoundsHeldInGivenTrace",
    "localTraceTerminal", "localPrefixCandidateTerminal", "localCandidateTerminalDerived",
    "manifest", "manifestJcsSha256", "remoteResourceOutcome", "signatureScope")
EXCHANGE_FIELDS = ("exchangeChecks", "suppliedArrivalResponseMappingVerified", "suppliedArrivalPairSignaturesVerified",
    "suppliedResponseDecisionsConsistentWithinPhase", "suppliedSelectedPairsLocated", "localPrefixCandidateTerminal",
    "localCandidateTerminalDerived", "suppliedRequestOccurrences", "suppliedArrivalOccurrences",
    "suppliedResponseOccurrences", "suppliedMessageOccurrences", "distinctSignedResponseWiresChecked",
    "remoteResourceOutcome", "signatureScope")


def _same_native_image(value):
    return tuple(_same_native_image(v) for v in value) if type(value) in (list, tuple) else value


def _run_node(inputs, resource_bundle_raw):
    executable = shutil.which("node")
    if executable is None:
        raise ValueError("independent Node runtime unavailable; no Python-only fallback")
    plan, trace, pairs, requests, qdrops, arrivals, sdrops, roster, neg, initiator, responder = inputs
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")
    envelope = {"contract": "RDINP-SIGNED-TRACE-RESOURCE-RUNNER-V1-CANDIDATE",
        "planB64": b64(plan), "traceB64": b64(trace),
        "pairs": [[b64(q), None if s is None else b64(s)] for q,s in pairs],
        "requestHistories": [[b64(q) for q in h] for h in requests], "requestDrops": [list(h) for h in qdrops],
        "arrivalHistories": [[[b64(q), [b64(s) for s in replies]] for q,replies in h] for h in arrivals],
        "responseDrops": [list(h) for h in sdrops], "bindingsB64": b64(roster), "expectedNegotiationId": neg,
        "expectedInitiatorId": initiator, "expectedResponderId": responder,
        "resourceBundleB64": None if resource_bundle_raw is None else b64(resource_bundle_raw)}
    environment = os.environ.copy()
    environment.pop("NODE_OPTIONS", None)
    completed = subprocess.run([executable, str(ROOT / "signed_trace_resource_node_runner_v1.js")],
        input=canonicalize(envelope), capture_output=True, cwd=ROOT, env=environment, shell=False,
        timeout=NODE_TIMEOUT_SECONDS,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if completed.returncode not in (0,1):
        raise ValueError("Node evidence process failed: exit " + str(completed.returncode))
    if len(completed.stdout) > MAX_NODE_OUTPUT_BYTES:
        raise ValueError("Node evidence output exceeds local byte cap")
    result = parse_strict(completed.stdout)
    canonicalize(result)
    if type(result) is not dict or type(result.get("valid")) is not bool:
        raise ValueError("invalid Node evidence result contract")
    if completed.returncode != (0 if result["valid"] else 1):
        raise ValueError("Node exit and result validity disagree")
    return result


def _assert_qualifiers(result, label):
    if type(result) is not dict:
        raise ValueError(label + " requires a result object")
    canonicalize(result)  # Reject cycles/non-JSON diagnostics instead of hiding them.
    for name in MANDATORY_CHILD_FALSE_GATES:
        if result.get(name) is not False:
            raise ValueError(label + " missing/raised qualification gate: " + name)
    if result.get("status") != "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED":
        raise ValueError(label + " qualification status differs")
    pending = [result]
    while pending:
        item = pending.pop()
        if type(item) is dict:
            for name, value in item.items():
                if name in FALSE_GATES and value is not False:
                    raise ValueError(label + " nested qualification gate raised: " + name)
                if type(value) in (dict, list, tuple):
                    pending.append(value)
        elif type(item) in (list, tuple):
            pending.extend(v for v in item if type(v) in (dict, list, tuple))


def audit_cross_runtime_signed_trace_resource_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder, resource_bundle_raw):
    """Twelve mandatory caller inputs; None resource for recovery, exact bytes for known.

    No live source ledger is accepted. The two candidates audit a single private
    input graph, compare explicit proof objects and require all qualification
    flags to remain false. Disagreement never falls back to either runtime.
    """
    result = {"valid": False, "errors": [], "pythonAudit": None, "nodeAudit": None,
        "crossRuntimeAgreementVerified": False, "sameInputEvidenceJoinVerified": False,
        "pythonSameArchiveReplayVerified": False, "nodeResourceProjectionBindingVerified": False,
        "allSuppliedMessageSignaturesVerified": False,
        "requestLossBoundsHeldInGivenTrace": False, "responseLossBoundsHeldInGivenTrace": False,
        "localTraceTerminal": None, "localPrefixCandidateTerminal": None,
        "localCandidateTerminalDerived": False, "remoteResourceOutcome": "UNKNOWN",
        "signatureScope": SIGNATURE_SCOPE, "fullInputFormalEquivalenceProof": False,
        "nodeAtomicSnapshotBindingVerified": False, "nodeResourceSnapshotReplayEquivalent": False,
        "acceptanceScope": "PYTHON_NODE_SIGNED_TRACE_RESOURCE_INTERSECTION_V1_CANDIDATE",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in FALSE_GATES})
    try:
        for raw, cap in ((plan_raw,2*1024*1024), (trace_raw,2*1024*1024), (bindings_raw,128*1024)):
            if type(raw) is not bytes or len(raw)>cap:
                raise ValueError("bounded immutable raw plan/trace/roster bytes required")
        if resource_bundle_raw is not None and (type(resource_bundle_raw) is not bytes or
                len(resource_bundle_raw)>python_archive.archive.MAX_BUNDLE_BYTES):
            raise ValueError("resource archive requires bounded immutable bytes or None")
        for name,digest in PINS.items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
                raise ValueError("unreviewed joint trace/resource dependency bytes: "+name)
        pairs, request_histories, request_drop_histories, arrival_histories, response_drop_histories = \
            python_raw._freeze_inputs(pairs, request_histories, request_drop_histories, arrival_histories, response_drop_histories)
        inputs = (plan_raw,trace_raw,pairs,request_histories,request_drop_histories,
            arrival_histories,response_drop_histories,bindings_raw,expected_negotiation_id,expected_initiator,expected_responder)
        known = resource_bundle_raw is not None
        if known:
            outer = python_archive.audit_signed_trace_resource_archive_bytes(
                resource_bundle_raw,bindings_raw,expected_negotiation_id,expected_initiator,expected_responder)
            result["pythonArchiveAudit"] = outer
            if outer.get("valid") is not True:
                raise ValueError("Python same-archive replay rejected: "+"; ".join(outer.get("errors",[])))
            _assert_qualifiers(outer,"Python archive")
            if outer.get("archiveSourceAuthenticated") is not False:
                raise ValueError("Python archive missing/raised source-authentication gate")
            if outer.get("sameArchiveSignedTraceResourceReplayVerified") is not True:
                raise ValueError("Python archive replay gate incomplete")
            embedded = python_archive.archive._inputs(python_archive.archive._decode(resource_bundle_raw))
            if _same_native_image(embedded) != inputs[:7]:
                raise ValueError("Python archive raw inputs differ from supplied private graph")
            py = outer["signedTraceResourceAudit"]
        else:
            py = python_raw.audit_signed_trace_resource_evidence_bytes(*inputs,None)
        result["pythonAudit"] = py
        if py.get("valid") is not True:
            raise ValueError("Python signed trace/resource rejected: "+"; ".join(py.get("errors",[])))
        node = _run_node(inputs,resource_bundle_raw)
        result["nodeAudit"] = node
        if node.get("valid") is not True:
            raise ValueError("Node signed trace/resource rejected: "+"; ".join(node.get("errors",[])))
        for label,audit in (("Python",py),("Node",node)):
            _assert_qualifiers(audit,label)
            for name in ("localSignedEvidenceChainConsistent","allSuppliedMessageSignaturesVerified",
                    "suppliedTraceLossBindingVerified","suppliedTraceTimeArithmeticConsistent"):
                if audit.get(name) is not True:
                    raise ValueError(label+" incomplete evidence gate: "+name)
            if audit.get("remoteResourceOutcome")!="UNKNOWN" or audit.get("signatureScope")!=SIGNATURE_SCOPE:
                raise ValueError(label+" remote outcome/signature scope differs")
            if audit.get("nodeResourceSnapshotReplayEquivalent") is not False:
                raise ValueError(label+" unsupported Node SQLite replay claim")
        if py.get("acceptanceScope")!="SIGNED_TRACE_RESOURCE_PYTHON_V1_REFERENCE_ONLY" or \
                node.get("acceptanceScope")!="SIGNED_TRACE_RESOURCE_NODE_V1_LOCAL_PROJECTION_ONLY":
            raise ValueError("child acceptance scope differs")
        if node.get("atomicSnapshotBindingVerified") is not False or node.get("nodeResourceProjectionBindingVerified") is not known:
            raise ValueError("Node projection/SQLite scope misrepresented")
        terminal = py["localTraceTerminal"]
        if known:
            if terminal not in python_raw.KNOWN or py.get("atomicSnapshotBindingVerified") is not True or \
                    py.get("localResourceCoRecordConsistent") is not True:
                raise ValueError("known outcome lacks same-view Python resource evidence")
            for label,audit in (("Python",py),("Node",node)):
                if audit.get("localCandidateTerminalDerived") is not True or audit.get("localPrefixCandidateTerminal")!=terminal or \
                        audit.get("resourceEvidenceAudit",{}).get("valid") is not True:
                    raise ValueError(label+" known candidate/resource layer incomplete")
        elif terminal!="RECOVERY_REQUIRED" or py.get("atomicSnapshotBindingVerified") is not False or \
                py.get("localResourceCoRecordConsistent") is not False or py.get("localCandidateTerminalDerived") is not False:
            raise ValueError("raw no-resource branch must remain unconfirmed recovery")
        for name in AGREED_FIELDS:
            if name not in py or name not in node or canonicalize(py[name])!=canonicalize(node[name]):
                raise ValueError("cross-runtime joined evidence differs: "+name)
        if type(py["requestLossBoundsHeldInGivenTrace"]) is not bool or type(py["responseLossBoundsHeldInGivenTrace"]) is not bool:
            raise ValueError("strict finite-loss result booleans required")
        manifest=py["manifest"]
        if hashlib.sha256(canonicalize(manifest)).hexdigest()!=py["manifestJcsSha256"]:
            raise ValueError("agreed manifest digest not recomputed")
        # Agreement alone is insufficient: bind the proof object back to this
        # private caller graph, not merely to two equal child result objects.
        expected_manifest = {"contract":"RDINP-SIGNED-TRACE-RESOURCE-JOIN-V1-CANDIDATE",
            "planWireSha256":hashlib.sha256(plan_raw).hexdigest(),
            "traceWireSha256":hashlib.sha256(trace_raw).hexdigest(),
            "callerBindingsWireSha256":hashlib.sha256(bindings_raw).hexdigest(),
            "expectedNegotiationId":expected_negotiation_id,"expectedInitiatorId":expected_initiator,
            "expectedResponderId":expected_responder,"suppliedTraceTerminal":parse_strict(trace_raw)["terminal"],
            "resourceSnapshotManifestJcsSha256":None if not known else
                python_archive.archive._decode(resource_bundle_raw)["expectedManifestJcsSha256"],
            "phases":[]}
        sha = lambda raw: hashlib.sha256(raw).hexdigest()
        for (q,s),requests,qdrops,arrivals,sdrops in zip(pairs,request_histories,request_drop_histories,arrival_histories,response_drop_histories):
            expected_manifest["phases"].append({"phaseId":parse_strict(q)["phaseId"],
                "selectedRequestWireSha256":sha(q),"selectedResponseWireSha256":None if s is None else sha(s),
                "requestSends":[{"wireSha256":sha(raw),"dropped":bit} for raw,bit in zip(requests,qdrops)],
                "arrivals":[{"requestWireSha256":sha(raw),"responseWireSha256":sha(replies[0]),"responseDropped":bit}
                    for (raw,replies),bit in zip(arrivals,sdrops)]})
        if canonicalize(manifest)!=canonicalize(expected_manifest):
            raise ValueError("agreed manifest differs from actual private caller inputs")
        for label,audit in (("Python",py),("Node",node)):
            if audit.get("traceLossAudit",{}).get("valid") is not True:
                raise ValueError(label+" finite trace/loss layer incomplete")
            exchange=audit.get("signedExchangeAudit",{})
            if exchange.get("valid") is not True or exchange.get("historyAudit",{}).get("valid") is not True or \
                    exchange.get("historyAudit",{}).get("prefixAudit",{}).get("valid") is not True:
                raise ValueError(label+" signed exchange/history/prefix layer incomplete")
        if known:
            local=node["resourceEvidenceAudit"]
            if local.get("archiveSourceAuthenticated") is not False:
                raise ValueError("Node resource archive missing/raised source-authentication gate")
            for name in ("wireMessageSchemaValidated","manifestRecomputed","resourceCoreReplayed",
                    "ledgerGlobalInvariantsReplayed","resourceEventOrderReplayed","planArithmeticReplayed",
                    "knownTerminalTraceMessageBindingReplayed","protocolTimingReplayed","finiteLossBoundsReplayed"):
                if local.get(name) is not True:
                    raise ValueError("Node resource projection layer incomplete: "+name)
            # Legacy Node v4 omits offlineReplayVerified; its existing mandatory
            # fullPythonAuditEquivalent flag is false. Reject a newly asserted
            # replay flag but do not invent a missing legacy output requirement.
            if local.get("offlineReplayVerified",False) is not False or local.get("fullPythonAuditEquivalent") is not False:
                raise ValueError("Node resource projection misrepresented as Python replay")
            if local.get("manifestJcsSha256")!=manifest["resourceSnapshotManifestJcsSha256"]:
                raise ValueError("Node resource projection manifest differs")
            for name in ("requestLossBoundsHeldInGivenTrace","responseLossBoundsHeldInGivenTrace"):
                if local.get("protocolSummary",{}).get(name) is not py[name]:
                    raise ValueError("Node resource projection finite-loss summary differs: "+name)
        for name in EXCHANGE_FIELDS:
            p=py["signedExchangeAudit"];n=node["signedExchangeAudit"]
            if name not in p or name not in n or canonicalize(p[name])!=canonicalize(n[name]):
                raise ValueError("cross-runtime signed exchange evidence differs: "+name)
        result.update(valid=True,crossRuntimeAgreementVerified=True,sameInputEvidenceJoinVerified=True,
            pythonSameArchiveReplayVerified=known,nodeResourceProjectionBindingVerified=known,
            allSuppliedMessageSignaturesVerified=True,
            requestLossBoundsHeldInGivenTrace=py["requestLossBoundsHeldInGivenTrace"],
            responseLossBoundsHeldInGivenTrace=py["responseLossBoundsHeldInGivenTrace"],
            localTraceTerminal=terminal,localPrefixCandidateTerminal=py["localPrefixCandidateTerminal"],
            localCandidateTerminalDerived=py["localCandidateTerminalDerived"],
            manifest=manifest,manifestJcsSha256=py["manifestJcsSha256"],
            agreedSignedExchangeEvidence={name:py["signedExchangeAudit"][name] for name in EXCHANGE_FIELDS})
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,UnicodeError,RecursionError,subprocess.TimeoutExpired) as exc:
        result["errors"].append(str(exc))
    return result
