"""Read-only process-byte and complete-output verification; no Node, endpoint or old unit-suite run."""
import argparse
import ast
import base64
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = ROOT/'outputs/rdinp-v05-negotiation-flow-candidate-v1'
sys.path.insert(0, str(PY))
import negotiation_flow_v1 as reference


def sha(raw): return hashlib.sha256(raw).hexdigest()
def encode(value): return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
def b64bytes(value):
    raw = base64.b64decode(value, validate=True)
    assert base64.b64encode(raw).decode('ascii') == value
    return raw
def check_pins(pins, base=ROOT):
    for name, digest in pins.items():
        file = ROOT/name if name.startswith('outputs/') else base/name
        assert sha(file.read_bytes()) == digest, name
    return len(pins)


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--validation-output', type=Path, required=True)
    args = parser.parse_args()
    if args.validation_output.exists(): raise FileExistsError('preserve evidence; use a new version')
    report = json.loads((HERE/'test-report-v1-20261008.json').read_bytes()); check_pins(report['sha256'])
    raw = (ROOT/report['actualRun']['path']).read_bytes(); assert sha(raw) == report['actualRun']['sha256']
    run = json.loads(raw)
    assert (run['testsRun'], run['failures'], run['errors'], run['skipped'], run['exitCode']) == (6, 0, 0, 0, 0)
    assert run['durationSeconds'] == report['actualRun']['durationSeconds']
    assert run['sourceSha256Before'] == run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    source_count = check_pins(run['sourceSha256Before']); assert source_count == 210
    assert all(value is False for value in report['qualification'].values())
    assert run['nodeSourcesExecutedPython'] is False and run['sharedPythonOutputFieldsAreContractReferences'] is True
    source = (HERE/'negotiation_flow_node_v1.js').read_text(encoding='utf-8')
    assert 'child_process' not in source and 'spawn(' not in source and 'exec(' not in source
    assert 'checkPins(); // Before loading' in source and 'const schemaRaw = checkPins();' in source
    tree = ast.parse((HERE/'run_local_negotiation_node_v1.py').read_text(encoding='utf-8'))
    assert len([node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]) == 6
    allowed_drifts = {
        'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation-flow.schema.json',
        'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation_flow_v1.py',
        'outputs/rdinp-v05-phase-flow-link-candidate-v1/phase_flow_link_v1.py',
        *('outputs/6g-rdinp-v0.5-reliability-candidate/'+name for name in reference.phase_link.DEPENDENCIES),
        'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js',
        'outputs/6g-rdinp-v0.5-reliability-candidate/local_evidence_bundle_node_v1.js',
        'outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_message_schema_node_v1.js',
        'outputs/6g-rdinp-v0.5-reliability-candidate/tests/phase_plan_node_audit.js'}
    assert len(allowed_drifts) == 12
    calls = run['actualNodeProcessCalls']; assert len(calls) == 87
    comparisons_by_ordinal = {}; drifts = set(); cli_rejected = []; direct_rejected = []
    for ordinal, row in enumerate(calls, 1):
        assert ordinal == row['ordinal'] and Path(row['cwd']).resolve() == HERE
        command = row['command']; assert Path(command[0]).stem.lower() == 'node'
        streams = {key:b64bytes(row[key+'Base64']) for key in ('stdin','stdout','stderr')}
        assert all(sha(data) == row[key+'Sha256'] for key, data in streams.items())
        if row['exitCode'] == 2:
            assert row['label'].startswith('cli-negative-') and streams['stdout'] == b'' and streams['stderr']
            assert len(command) == 2 and Path(command[1]).resolve() == HERE/'negotiation_flow_node_v1.js'
            cli_rejected.append(row['label']); continue
        assert row['exitCode'] == 0 and streams['stderr'] == b''
        actual = json.loads(streams['stdout'])
        assert actual['qualificationStatus'] == reference.Q and actual['recordVersion'] == 'RDINP-V05-NEGOTIATION-FLOW-AUDIT-V1-CANDIDATE'
        assert all(actual[field] is False for field in reference.FALSE)
        if row['label'].startswith('controlled-read-drift-'):
            name = row['label'].removeprefix('controlled-read-drift-'); assert name in allowed_drifts and name not in drifts
            assert len(command) == 3 and command[1] == '-e' and json.dumps(str(ROOT/name)) in command[2]
            assert 'fs.readFileSync=function' in command[2] and "Buffer.from(' ')" in command[2]
            assert actual['negotiationFlowAuditValid'] is False and actual['errors'] == ['preserved dependency pin drift: '+name]
            supplied = json.loads(streams['stdin'])
            expected = reference.audit_negotiation_flow_bytes(b64bytes(supplied['planBase64']), b64bytes(supplied['recordBase64']),
                supplied['expectedPlanSha256'], supplied['expectedRecordSha256'])
            assert expected['negotiationFlowAuditValid'] is True
            drifts.add(name)
        elif row['label'].startswith('direct-api-negative-'):
            assert len(command) == 3 and command[1] == '-e' and 'api.auditNegotiationFlowBytes(' in command[2]
            assert streams['stdin'] == b'' and actual['negotiationFlowAuditValid'] is False and actual['errors']
            direct_rejected.append(row['label'])
        else:
            assert len(command) == 2 and Path(command[1]).resolve() == HERE/'negotiation_flow_node_v1.js'
            comparisons_by_ordinal[ordinal] = (row, actual, streams)
    assert (len(comparisons_by_ordinal), len(cli_rejected), len(direct_rejected)) == (63,8,4)
    assert drifts == allowed_drifts and len(drifts) == 12
    previous_raw = (PY/'local-run-v1-20261008.json').read_bytes()
    assert sha(previous_raw) == '6f17c50df120a5ff120d3ddecc78c08a2c3f41ae39243c827998c7b1017f042b'
    ordinary = {(row['label'], row['recordSha256']):row for row in json.loads(previous_raw)['suppliedNegotiationFlowRecords']
        if 'controlledReadPath' not in row['extra']}
    assert len(ordinary) == 41
    seen = set(); preserved = set(); accepted = rejected = 0
    for row in run['runtimeComparisons']:
        ordinal = row['processOrdinal']; assert ordinal not in seen; seen.add(ordinal)
        process, actual, streams = comparisons_by_ordinal[ordinal]
        assert row['label'] == process['label'] and row['nodeResult'] == actual
        supplied = json.loads(streams['stdin']); plan_raw = b64bytes(supplied['planBase64']); record_raw = b64bytes(supplied['recordBase64'])
        expected = reference.audit_negotiation_flow_bytes(plan_raw, record_raw, supplied['expectedPlanSha256'], supplied['expectedRecordSha256'])
        assert row['pythonResult'] == expected
        for field in ('negotiationFlowAuditValid','selectedArrivalPairsJoined','allSuppliedBusinessResponsesConsistent','recordVersion','qualificationStatus'):
            assert actual[field] == expected[field]
        assert row['diagnosticWordingCompared'] is False
        if expected['negotiationFlowAuditValid']:
            assert row['completeCanonicalSuccessfulOutputCompared'] is True and encode(expected) == encode(actual)
            accepted += 1
            assert all(child['fullProtocolQualified'] is False and child['signatureVerified'] is False for child in actual['phaseAudits'])
            assert actual['originalCompleteTranscriptAudit']['fullProtocolQualified'] is False
        else:
            assert row['completeCanonicalSuccessfulOutputCompared'] is False and actual['errors']; rejected += 1
        if row['label'].startswith('preserved-'):
            identity = (row['label'].removeprefix('preserved-'), sha(record_raw)); old = ordinary[identity]
            assert identity not in preserved and record_raw == b64bytes(old['recordBase64']) and expected == old['result']
            preserved.add(identity)
    assert seen == set(comparisons_by_ordinal) and preserved == set(ordinary)
    assert (accepted,rejected) == (12,51)
    assert (run['completeSuccessfulOutputComparisonCount'],run['rejectedDecisionComparisonCount']) == (12,51)
    previous_counts = {}
    for directory in ('rdinp-v05-negotiation-flow-candidate-v1','rdinp-v05-phase-flow-node-candidate-v1',
        'rdinp-v05-phase-flow-link-candidate-v1','rdinp-v05-commit-lease-tail-audit-candidate-v1','rdinp-v3b0-v05-domain-compatibility-candidate-v1'):
        previous = json.loads((ROOT/'outputs'/directory/'validation-v1-20261008.json').read_bytes())
        previous_counts[directory] = check_pins(previous['artifactsAndIndexSha256'])
    assert list(previous_counts.values()) == [9,8,11,10,14]
    manifest = json.loads((ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json').read_bytes())
    history = []
    for row in manifest['historyReports']:
        file = ROOT/row['path']; assert sha(file.read_bytes()) == row['sha256']
        old = json.loads(file.read_bytes()); count = check_pins(old.get('sha256',old.get('artifactsSha256')), file.parent)
        assert count == row['sourcePinCount']; history.append(dict(path=row['path'],pins=count,unchanged=True))
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags = {key:owner[key] for key in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(value is False for value in flags.values()) and flags == run['ownerFlags']
    files = [file for file in HERE.iterdir() if file.is_file()]
    files.append(ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v27-20261008.md')
    pins = {file.relative_to(ROOT).as_posix():sha(file.read_bytes()) for file in files}
    output = dict(recordVersion='RDINP-V05-NEGOTIATION-FLOW-NODE-SAVED-VALIDATION-V1-CANDIDATE', qualificationStatus=reference.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(), valid=True, verifiedActualProcessByteJournals=87,
        completeSuccessfulOutputsCompared=accepted, rejectionDecisionsCompared=rejected, privateReadDriftCount=12,
        cliExitTwoCount=8, directApiRejectionCount=4, preservedOrdinaryByteRecords=41, checkedSourcePins=source_count,
        artifactsAndIndexSha256=pins, priorArtifactsUnchanged=previous_counts, historicalReportsUnchanged=history,
        ownerFlags=flags, qualification=dict(report['qualification']), NodeProcessesStartedByThisValidator=0,
        originalUnitSuitesRunByThisValidator=0, remoteOrEndpointObserved=False, completeGoalAchieved=False)
    data = encode(output)+b'\n'
    with args.validation_output.open('xb') as file:file.write(data)
    print(json.dumps(dict(path=str(args.validation_output.resolve()),sha256=sha(data),valid=True,byteJournals=87,
        accepted=accepted,rejected=rejected,historicalReports=len(history),artifacts=len(pins)),sort_keys=True))


if __name__ == '__main__':main()
