"""Read-only saved byte/result verification; no Node process, network or unit-suite run."""
import argparse
import ast
import base64
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = ROOT/'outputs/rdinp-v05-phase-flow-link-candidate-v1'
sys.path.insert(0, str(PY))
import phase_flow_link_v1 as reference


def sha(raw): return hashlib.sha256(raw).hexdigest()
def encode(value): return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
def decode64(value):
    raw = base64.b64decode(value, validate=True)
    assert base64.b64encode(raw).decode('ascii') == value
    return raw


def check_pins(pins, base=ROOT):
    for name, digest in pins.items():
        target = ROOT/name if name.startswith('outputs/') else base/name
        assert sha(target.read_bytes()) == digest, name
    return len(pins)


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--validation-output', type=Path, required=True)
    args = parser.parse_args()
    if args.validation_output.exists(): raise FileExistsError('preserve evidence; use a new version')
    report = json.loads((HERE/'test-report-v1-20261008.json').read_bytes())
    check_pins(report['sha256'])
    raw = (ROOT/report['actualLocalRun']['path']).read_bytes()
    assert sha(raw) == report['actualLocalRun']['sha256']
    run = json.loads(raw)
    assert (run['testsRun'], run['failures'], run['errors'], run['skipped'], run['exitCode']) == (6, 0, 0, 0, 0)
    assert run['durationSeconds'] == report['actualLocalRun']['durationSeconds']
    assert run['sourceHashesUnchanged'] is True and run['sourceSha256Before'] == run['sourceSha256After']
    source_count = check_pins(run['sourceSha256Before']); assert source_count == 203
    assert all(value is False for value in report['qualification'].values())
    tree = ast.parse((HERE/'run_local_node_flow_v1.py').read_text(encoding='utf-8'))
    methods = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
    assert len(methods) == 6
    source = (HERE/'phase_flow_node_v1.js').read_text(encoding='utf-8')
    assert 'child_process' not in source and 'spawn(' not in source and 'exec(' not in source
    assert 'checkPins(); // Before loading' in source and 'checkPins();\n    for' in source
    dependency_pins = dict(re.findall(r"^\s*'([^']+)': '([0-9a-f]{64})',", source, re.MULTILINE))
    assert len(dependency_pins) == 8
    check_pins(dependency_pins, reference.V05)
    plan = (reference.V05/'examples/b2-four-phase-shared-clock-candidate.json').read_bytes()
    assert sha(plan) == reference.PLAN_PIN
    calls = run['actualNodeProcessCalls']; assert len(calls) == 69
    successful_processes = {}; cli_rejections = []; drift = []
    drift_names = set(reference.DEPENDENCIES) | {'local_evidence_bundle_node_v1.js',
        'negotiation_message_schema_node_v1.js', 'tests/phase_plan_node_audit.js'}
    for ordinal, row in enumerate(calls, 1):
        assert row['ordinal'] == ordinal and Path(row['cwd']).resolve() == HERE
        command = row['command']; assert Path(command[0]).stem.lower() == 'node'
        streams = {key: decode64(row[key+'Base64']) for key in ('stdin', 'stdout', 'stderr')}
        assert all(sha(data) == row[key+'Sha256'] for key, data in streams.items())
        if row['exitCode'] == 2:
            assert row['label'].startswith('cli-negative-') and streams['stdout'] == b'' and streams['stderr']
            assert len(command) == 2 and Path(command[1]).resolve() == HERE/'phase_flow_node_v1.js'
            cli_rejections.append(row['label']); continue
        assert row['exitCode'] == 0 and streams['stderr'] == b''
        actual = json.loads(streams['stdout'])
        assert all(actual[field] is False for field in reference.FALSE)
        assert actual['qualificationStatus'] == reference.Q
        assert actual['recordVersion'] == 'RDINP-V05-PHASE-FLOW-AUDIT-V1-CANDIDATE'
        assert actual['flowAuditValid'] is actual['callerSuppliedThreeStreamBindingValid']
        if row['label'].startswith('controlled-read-drift-'):
            name = row['label'].removeprefix('controlled-read-drift-')
            assert name in drift_names and name not in drift
            assert len(command) == 3 and command[1] == '-e'
            assert json.dumps(str(reference.V05/name)) in command[2]
            assert "fs.readFileSync=function" in command[2] and "Buffer.from(' ')" in command[2]
            assert not actual['flowAuditValid'] and actual['errors'] == ['preserved dependency pin drift: '+name]
            supplied = json.loads(streams['stdin'])
            original = reference.audit_phase_flow_bytes(decode64(supplied['planBase64']), decode64(supplied['flowBase64']),
                supplied['expectedPlanSha256'], supplied['expectedFlowSha256'])
            assert original['flowAuditValid'] is True
            drift.append(name)
        else:
            assert len(command) == 2 and Path(command[1]).resolve() == HERE/'phase_flow_node_v1.js'
            successful_processes[ordinal] = (row, actual, streams)
    assert len(cli_rejections) == 8 and set(drift) == drift_names and len(drift) == 8
    assert len(successful_processes) == 53
    comparisons = run['runtimeComparisons']; assert len(comparisons) == 53
    seen = set(); accepted = 0; rejected = 0
    ordinary = {(r['label'], r['flowSha256']): r for r in json.loads((PY/'local-run-v2-20261008.json').read_bytes())['suppliedFlowRecords']
        if not r['label'].startswith('synthetic-dependency-byte-drift-')}
    preserved = []
    for row in comparisons:
        ordinal = row['processOrdinal']; assert ordinal not in seen; seen.add(ordinal)
        process, actual, streams = successful_processes[ordinal]
        assert row['label'] == process['label'] and row['nodeResult'] == actual
        supplied = json.loads(streams['stdin']); plan_raw = decode64(supplied['planBase64']); flow_raw = decode64(supplied['flowBase64'])
        expected = reference.audit_phase_flow_bytes(plan_raw, flow_raw, supplied['expectedPlanSha256'], supplied['expectedFlowSha256'])
        assert row['pythonResult'] == expected
        assert actual['flowAuditValid'] is expected['flowAuditValid']
        assert row['diagnosticWordingCompared'] is False
        if actual['flowAuditValid']:
            assert row['completeCanonicalSuccessfulOutputCompared'] is True and encode(actual) == encode(expected)
            accepted += 1
        else:
            assert row['completeCanonicalSuccessfulOutputCompared'] is False and actual['errors']
            rejected += 1
        if process['label'].startswith('preserved-'):
            label = process['label'].removeprefix('preserved-'); identity = (label, sha(flow_raw)); old = ordinary[identity]
            assert flow_raw == decode64(old['flowBase64']) and sha(flow_raw) == old['flowSha256']
            assert old['result'] == expected
            preserved.append(identity)
    assert seen == set(successful_processes)
    assert (accepted, rejected, len(preserved)) == (11, 42, 27)
    assert len(set(preserved)) == 27 and set(preserved) == set(ordinary)
    assert (run['completeSuccessfulOutputComparisonCount'], run['rejectedDecisionComparisonCount']) == (11, 42)
    previous_counts = {}
    for relative in ('rdinp-v05-phase-flow-link-candidate-v1', 'rdinp-v05-commit-lease-tail-audit-candidate-v1',
        'rdinp-v3b0-v05-domain-compatibility-candidate-v1'):
        previous = json.loads((ROOT/'outputs'/relative/'validation-v1-20261008.json').read_bytes())
        previous_counts[relative] = check_pins(previous['artifactsAndIndexSha256'])
    assert list(previous_counts.values()) == [11, 10, 14]
    manifest = json.loads((ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json').read_bytes())
    history = []
    for row in manifest['historyReports']:
        file = ROOT/row['path']; assert sha(file.read_bytes()) == row['sha256']
        previous = json.loads(file.read_bytes()); pins = previous.get('sha256', previous.get('artifactsSha256'))
        count = check_pins(pins, file.parent); assert count == row['sourcePinCount']
        history.append(dict(path=row['path'], pins=count, unchanged=True))
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags = {field: owner[field] for field in ('approved', 'protocolDecisionFrozen', 'formalHostRunAllowed')}
    assert all(value is False for value in flags.values()) and flags == run['ownerFlags']
    repair = json.loads((HERE/'validator-repair-v1-20261008.json').read_bytes())
    assert sha(decode64(repair['sourceSnapshot']['sourceBase64'])) == repair['sourceSnapshot']['sourceSha256']
    assert repair['sourceSnapshot']['sourceSha256'] == '8f92cba040d0635f44d1ce8e1efde62c2c4a2a67fe9a8bbea0dacd4954200a1f'
    assert repair['actualToolChunkId'] == 'cbe677' and repair['actualExitCode'] == 1
    files = [file for file in HERE.iterdir() if file.is_file()]
    files.append(ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v25-20261008.md')
    pins = {file.relative_to(ROOT).as_posix(): sha(file.read_bytes()) for file in files}
    output = dict(recordVersion='RDINP-V05-PHASE-FLOW-NODE-SAVED-VALIDATION-V1-CANDIDATE',
        qualificationStatus=reference.Q, recordedAtUtc=datetime.now(timezone.utc).isoformat(), valid=True,
        checkedSourcePins=source_count, verifiedActualProcessByteJournals=69, completeSuccessfulOutputsCompared=accepted,
        rejectionDecisionsCompared=rejected, controlledReadDriftCount=len(drift), cliExitTwoCount=len(cli_rejections),
        preservedOrdinaryByteVectors=len(preserved), historicalReportsUnchanged=history, priorArtifactsUnchanged=previous_counts,
        artifactsAndIndexSha256=pins, preservedContractAndNodeUtilitySha256=dependency_pins,
        ownerFlags=flags, qualification=dict(report['qualification']),
        NodeProcessesStartedByThisValidator=0, originalUnitSuitesRunByThisValidator=0,
        realCaptureOrEndpointObserved=False, completeGoalAchieved=False)
    data = encode(output)+b'\n'
    with args.validation_output.open('xb') as file: file.write(data)
    print(json.dumps(dict(path=str(args.validation_output.resolve()), sha256=sha(data), valid=True,
        byteJournals=69, accepted=accepted, rejected=rejected, historicalReports=len(history), artifacts=len(pins)), sort_keys=True))


if __name__ == '__main__': main()
