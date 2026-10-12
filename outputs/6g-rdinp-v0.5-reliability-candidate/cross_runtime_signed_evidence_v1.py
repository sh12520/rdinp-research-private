"""Read-only composition of signed Python replay and independent Node audit.

Acceptance is the intersection of these pinned known-terminal local profiles,
not full-input equivalence or permission to run a protocol/resource transaction.
"""
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict
import signed_local_evidence_bundle_v2 as python_join

ROOT = Path(__file__).resolve().parent
MAX_BUNDLE_BYTES = 16 * 1024 * 1024
MAX_BINDINGS_BYTES = 128 * 1024
MAX_NODE_OUTPUT_BYTES = 16 * 1024 * 1024  # Post-capture check, not process memory isolation.
NODE_TIMEOUT_SECONDS = 30  # Local tool timeout, never a protocol time bound.
PINS = {
    "signed_local_evidence_bundle_v2.py": "48dd440aef62c81878709cbab385863506ea49ad6326563c6c48a779bd90b07a",
    "signed_local_evidence_bundle_node_v1.js": "26cc6589eead8b5dc9b9bbadd33f6903ab92635a4b2999f6ba5acb1feba251b4",
    "signed_evidence_node_runner_v1.js": "5486031384cd2734ee05df430dd9475c5814aff291554f3f609b4d199f168646",
    "jcs_integer_profile.py": "c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f",
    "security/verify_jws_es256.py": "2668a632d9c049771516974d57b8545c3b24366ade478a4b7d14367d62d26546",
}
FALSE_GATES = (
    "trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
    "noncePersistenceVerified", "planTraceLedgerCryptographicallyAuthenticated",
    "archiveSourceAuthenticated", "captureProvenanceVerified", "lossObservationProvenanceVerified",
    "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified",
    "futureLossBoundQualified", "safeToApplyResourceEffect", "hostEvidenceQualified", "fullProtocolQualified",
)


def _run_node(bundle_raw, bindings_raw, expected_bundle, expected_bindings):
    executable = shutil.which("node")
    if executable is None:
        raise ValueError("independent Node runtime unavailable; no Python-only fallback")
    wrapped = canonicalize({"bundleB64": base64.b64encode(bundle_raw).decode("ascii"),
        "bindingsB64": base64.b64encode(bindings_raw).decode("ascii"),
        "expectedBundleJcsSha256": expected_bundle, "expectedBindingsWireSha256": expected_bindings})
    environment = os.environ.copy()
    environment.pop("NODE_OPTIONS", None)  # Do not load caller-specified preload scripts.
    completed = subprocess.run([executable, str(ROOT / "signed_evidence_node_runner_v1.js")],
        input=wrapped, capture_output=True, cwd=ROOT, timeout=NODE_TIMEOUT_SECONDS,
        env=environment, shell=False,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if completed.returncode not in (0, 1):
        raise ValueError("Node audit process failed: exit " + str(completed.returncode))
    if len(completed.stdout) > MAX_NODE_OUTPUT_BYTES:
        raise ValueError("Node audit output exceeds local byte cap")
    result = parse_strict(completed.stdout)
    canonicalize(result)
    if type(result) is not dict or type(result.get("valid")) is not bool:
        raise ValueError("invalid Node audit result contract")
    if completed.returncode != (0 if result["valid"] else 1):
        raise ValueError("Node process exit and result validity disagree")
    return result


def _assert_gates(result, label):
    for field in FALSE_GATES:
        if result.get(field) is not False:
            raise ValueError(label + " missing/raised qualification gate: " + field)
    if result.get("status") != "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED":
        raise ValueError(label + " unexpected qualification status")
    pending = [result]
    while pending:
        item = pending.pop()
        if type(item) is dict:
            for key, value in item.items():
                if key in FALSE_GATES and value is not False:
                    raise ValueError(label + " nested qualification gate raised: " + key)
                if type(value) in (dict, list):
                    pending.append(value)
        elif type(item) is list:
            pending.extend(value for value in item if type(value) in (dict, list))


def audit_cross_runtime_signed_evidence_bytes(bundle_raw, bindings_raw,
        expected_bundle_sha256=None, expected_bindings_wire_sha256=None):
    """Require both local candidates on exact same bytes and compare explicit evidence.

    Node's structural/resource/timing audit is not Python's fresh-SQLite replay.
    This function invokes no endpoint, source ledger, resource controller or experiment.
    """
    result = {"valid": False, "errors": [],
        "acceptanceScope": "PYTHON_NODE_SIGNED_KNOWN_TERMINAL_INTERSECTION_V1_CANDIDATE",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
        "crossRuntimeAgreementVerified": False, "pythonOfflineReplayVerified": False,
        "nodeLocalAuditVerified": False, "messageSignaturesVerified": False,
        "signatureVerified": False, "callerKeyBindingsMatched": False,
        "signatureScope": "ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY",
        "fullInputFormalEquivalenceProof": False,
        **{field: False for field in FALSE_GATES}}
    try:
        for raw, cap in ((bundle_raw, MAX_BUNDLE_BYTES), (bindings_raw, MAX_BINDINGS_BYTES)):
            if type(raw) is not bytes or len(raw) > cap:
                raise ValueError("expected bounded local archive and caller-binding bytes")
        for name, digest in PINS.items():
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
                raise ValueError("unreviewed cross-runtime dependency bytes: " + name)
        py = python_join.audit_signed_local_evidence_bundle_bytes(bundle_raw, bindings_raw,
            expected_bundle_sha256, expected_bindings_wire_sha256)
        result["pythonAudit"] = py
        if py.get("valid") is not True:
            raise ValueError("Python signed replay rejected: " + "; ".join(py.get("errors", [])))
        node = _run_node(bundle_raw, bindings_raw, expected_bundle_sha256, expected_bindings_wire_sha256)
        result["nodeAudit"] = node
        if node.get("valid") is not True:
            raise ValueError("Node signed audit rejected: " + "; ".join(node.get("errors", [])))
        for label, audit in (("Python", py), ("Node", node)):
            _assert_gates(audit, label)
            for field in ("messageSignaturesVerified", "signatureVerified", "callerKeyBindingsMatched"):
                if audit.get(field) is not True:
                    raise ValueError(label + " missing verification: " + field)
            if audit.get("signatureScope") != result["signatureScope"]:
                raise ValueError(label + " different signature acceptance scope")
        if py.get("offlineReplayVerified") is not True or node.get("nodeLocalAuditVerified") is not True:
            raise ValueError("local replay/audit gate incomplete")
        if node.get("offlineReplayVerified") is not False or node.get("fullPythonAuditEquivalent") is not False:
            raise ValueError("Node audit misrepresented as Python replay/equivalence")
        agreed = ("bundleJcsSha256", "bindingsWireSha256", "uniqueMessageWiresVerified", "messageSignatureChecks")
        for field in agreed:
            if field not in py or field not in node or canonicalize(py[field]) != canonicalize(node[field]):
                raise ValueError("cross-runtime evidence differs: " + field)
        checks = py["messageSignatureChecks"]
        if type(checks) is not list or not checks or type(py["uniqueMessageWiresVerified"]) is not int or len(checks) != py["uniqueMessageWiresVerified"]:
            raise ValueError("invalid all-message signature count")
        formats = {"JWS-COMPACT-DETACHED": 0, "COSE-SIGN1-DETACHED": 0}
        for check in checks:
            formats[check["binding"]["format"]] += 1
        if canonicalize(node.get("signatureFormatCounts")) != canonicalize(formats):
            raise ValueError("Node signature format counts differ from agreed message checks")
        py_replay, node_local = py["localReplay"], node["localAudit"]
        py_joint = py_replay["jointAudit"]
        for field in ("wireMessageSchemaValidated", "manifestRecomputed", "resourceCoreReplayed",
                      "ledgerGlobalInvariantsReplayed", "resourceEventOrderReplayed", "planArithmeticReplayed",
                      "knownTerminalTraceMessageBindingReplayed", "protocolTimingReplayed", "finiteLossBoundsReplayed"):
            if node_local.get(field) is not True:
                raise ValueError("Node local layer incomplete: " + field)
        if node_local["manifestJcsSha256"] != py_joint["manifestJcsSha256"]:
            raise ValueError("cross-runtime manifest differs")
        for field in ("requestLossBoundsHeldInGivenTrace", "responseLossBoundsHeldInGivenTrace"):
            if type(py_joint.get(field)) is not bool or node_local["protocolSummary"].get(field) is not py_joint[field]:
                raise ValueError("cross-runtime finite loss conclusion differs: " + field)
        result.update({"valid": True, "crossRuntimeAgreementVerified": True,
            "pythonOfflineReplayVerified": True, "nodeLocalAuditVerified": True,
            "messageSignaturesVerified": True, "signatureVerified": True, "callerKeyBindingsMatched": True,
            "agreedEvidence": {field: py[field] for field in agreed},
            "manifestJcsSha256": py_joint["manifestJcsSha256"], "signatureFormatCounts": formats})
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError,
            UnicodeError, RecursionError, subprocess.TimeoutExpired) as exc:
        result["errors"].append(str(exc))
    return result
