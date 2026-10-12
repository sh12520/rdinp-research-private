"""Read-only recomputation of supplied byte records and saved actual helper results."""
import argparse
import ast
import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import negotiation_flow_v1 as api

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def b64bytes(value):
    raw = base64.b64decode(value, validate=True)
    assert base64.b64encode(raw).decode('ascii') == value
    return raw


def check_pins(pins, base=ROOT):
    for name, digest in pins.items():
        file = ROOT/name if name.startswith('outputs/') else base/name
        assert api.sha(file.read_bytes()) == digest, name
    return len(pins)


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--validation-output', type=Path, required=True)
    args = parser.parse_args()
    if args.validation_output.exists(): raise FileExistsError('preserve evidence; use a new version')
    report = json.loads((HERE/'test-report-v1-20261008.json').read_bytes()); check_pins(report['sha256'])
    run = json.loads((ROOT/report['actualRun']['path']).read_bytes())
    assert (run['testsRun'], run['failures'], run['errors'], run['skipped'], run['exitCode']) == (7, 0, 0, 0, 0)
    assert run['durationSeconds'] == report['actualRun']['durationSeconds']
    assert run['sourceSha256Before'] == run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    source_count = check_pins(run['sourceSha256Before']); assert source_count == 202
    assert all(value is False for value in report['qualification'].values())
    assert run['originalFunctionsActuallyDelegated'] is True and run['independentNodeComparison'] is False
    api.check_dependencies()
    plan = (api.phase_link.V05/'examples/b2-four-phase-shared-clock-candidate.json').read_bytes()
    assert api.sha(plan) == api.PLAN_PIN
    records = run['suppliedNegotiationFlowRecords']; assert len(records) == 48
    allowed_control_paths = {p.relative_to(ROOT).as_posix() for p in [api.SCHEMA_SOURCE, api.PHASE_SOURCE] +
        [api.phase_link.V05/name for name in api.phase_link.DEPENDENCIES]}
    original = Path.read_bytes; controls = set(); accepted = 0; identities = set()
    flows = {}; wires = {}; conflicts = []
    def remember(table, raw):
        digest = api.sha(raw)
        if digest in table: assert table[digest] == raw
        table[digest] = raw
    for row in records:
        raw = b64bytes(row['recordBase64']); assert api.sha(raw) == row['recordSha256']
        identity = (row['label'], row['recordSha256']); assert identity not in identities; identities.add(identity)
        plan_raw = b64bytes(row['planBase64']) if 'planBase64' in row else plan
        psha = row.get('expectedPlanSha256', api.PLAN_PIN); rsha = row.get('expectedRecordSha256', api.sha(raw))
        controlled_path = row['extra'].get('controlledReadPath')
        if controlled_path is not None:
            assert controlled_path in allowed_control_paths and controlled_path not in controls
            target = (ROOT/controlled_path).resolve()
            def controlled(path):
                value = original(path); return value+b' ' if path.resolve() == target else value
            with patch.object(Path, 'read_bytes', controlled):
                result = api.audit_negotiation_flow_bytes(plan_raw, raw, psha, rsha)
            controls.add(controlled_path)
        else: result = api.audit_negotiation_flow_bytes(plan_raw, raw, psha, rsha)
        assert result == row['result'], row['label']
        assert all(result[field] is False for field in api.FALSE)
        if result['negotiationFlowAuditValid']:
            accepted += 1
            assert result['selectedArrivalPairsJoined'] is True and result['allSuppliedBusinessResponsesConsistent'] is True
            assert result['suppliedEndpointDatagrams'] == result['suppliedRequestEgressCount']+result['suppliedResponseEgressCount']
            assert all(child['flowAuditValid'] is True and child['fullProtocolQualified'] is False for child in result['phaseAudits'])
        try: record = api.decode(raw)
        except (ValueError, UnicodeError): continue
        if type(record) is not dict or type(record.get('phases')) is not list: continue
        selected_pairs = []
        for phase in record['phases']:
            try:
                flow_raw = api.flow_bytes(phase['flowBase64']); flow = api.decode(flow_raw)
            except (ValueError, TypeError, KeyError): continue
            remember(flows, flow_raw)
            for value in flow.get('initiatorEgress', []):
                try: remember(wires, api.phase_link.exact_b64(value))
                except (ValueError, TypeError): pass
            for arrival in flow.get('arrivalResponseMappings', []):
                for field in ('requestBase64', 'responseBase64'):
                    try: remember(wires, api.phase_link.exact_b64(arrival[field]))
                    except (ValueError, TypeError, KeyError): pass
            for egress in flow.get('responderEgress', []):
                try: remember(wires, api.phase_link.exact_b64(egress['responseBase64']))
                except (ValueError, TypeError, KeyError): pass
            if row['label'].startswith('unselected-conflicting-business-response-'):
                chosen = flow['arrivalResponseMappings'][phase['selectedArrivalIndex']]
                selected_pairs.append((api.phase_link.exact_b64(chosen['requestBase64']), api.phase_link.exact_b64(chosen['responseBase64'])))
        if row['label'].startswith('unselected-conflicting-business-response-'):
            selected_audit = api.phase_link.message.audit_complete_transcript_bytes(plan, selected_pairs)
            assert selected_audit['valid'] is True and selected_audit['terminal'] == 'RESOURCE_COMMITTED'
            assert row['extra']['originalSinglePhaseAudit']['flowAuditValid'] is True and not result['negotiationFlowAuditValid']
            conflicts.append(dict(label=row['label'], selectedOnlyCompleteTranscriptAudit=selected_audit,
                originalSinglePhaseAudit=row['extra']['originalSinglePhaseAudit'], composedFlowAudit=result))
    assert (accepted, len(records)-accepted, len(controls), len(conflicts)) == (8, 40, 7, 2)
    assert controls == allowed_control_paths
    counts = {name:0 for name in ('audit_phase_flow_bytes', 'audit_complete_transcript_bytes')}
    journal = run['actualHelperCalls']; assert len(journal) == 73
    for ordinal, row in enumerate(journal, 1):
        assert row['ordinal'] == ordinal and row['supplied']['planSha256'] == api.PLAN_PIN
        name = row['function']; counts[name] += 1
        if name == 'audit_phase_flow_bytes':
            raw = flows[row['supplied']['flowSha256']]
            result = api.phase_link.audit_phase_flow_bytes(plan, raw, api.PLAN_PIN, api.sha(raw))
        else:
            pairs = [(wires[pair['requestWireSha256']], wires[pair['responseWireSha256']]) for pair in row['supplied']['pairs']]
            result = api.phase_link.message.audit_complete_transcript_bytes(plan, pairs)
        assert result == row['result'], (ordinal, name)
    assert counts == run['helperCallCounts'] == {'audit_phase_flow_bytes':59, 'audit_complete_transcript_bytes':14}
    tree = ast.parse((HERE/'test_negotiation_flow_v1.py').read_text(encoding='utf-8'))
    assert len([n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]) == 7
    previous_counts = {}
    for directory in ('rdinp-v05-phase-flow-node-candidate-v1', 'rdinp-v05-phase-flow-link-candidate-v1',
        'rdinp-v05-commit-lease-tail-audit-candidate-v1', 'rdinp-v3b0-v05-domain-compatibility-candidate-v1'):
        previous = json.loads((ROOT/'outputs'/directory/'validation-v1-20261008.json').read_bytes())
        previous_counts[directory] = check_pins(previous['artifactsAndIndexSha256'])
    assert list(previous_counts.values()) == [8, 11, 10, 14]
    manifest = json.loads((ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json').read_bytes())
    history = []
    for row in manifest['historyReports']:
        file = ROOT/row['path']; assert api.sha(file.read_bytes()) == row['sha256']
        old = json.loads(file.read_bytes()); count = check_pins(old.get('sha256', old.get('artifactsSha256')), file.parent)
        assert count == row['sourcePinCount']; history.append(dict(path=row['path'], pins=count, unchanged=True))
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags = {key:owner[key] for key in ('approved', 'protocolDecisionFrozen', 'formalHostRunAllowed')}
    assert all(value is False for value in flags.values()) and flags == run['ownerFlags']
    files = [file for file in HERE.iterdir() if file.is_file()]
    files.append(ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v26-20261008.md')
    pins = {file.relative_to(ROOT).as_posix():api.sha(file.read_bytes()) for file in files}
    output = dict(recordVersion='RDINP-V05-NEGOTIATION-FLOW-SAVED-VALIDATION-V1-CANDIDATE',
        qualificationStatus=api.Q, recordedAtUtc=datetime.now(timezone.utc).isoformat(), valid=True,
        verifiedCompleteByteRecords=48, acceptedRecords=8, rejectedRecords=40, privateReadDriftRecords=7,
        actualHelperResultsRecomputed=counts, conflictCounterexamples=conflicts, checkedSourcePins=source_count,
        artifactsAndIndexSha256=pins, priorArtifactPinsUnchanged=previous_counts, historicalReportsUnchanged=history,
        ownerFlags=flags, qualification=dict(report['qualification']), independentNodeComparison=False,
        oldUnitSuitesRunByThisValidator=0, remoteOrEndpointObserved=False, completeGoalAchieved=False)
    data = json.dumps(output, sort_keys=True, separators=(',', ':')).encode()+b'\n'
    with args.validation_output.open('xb') as file: file.write(data)
    print(json.dumps(dict(path=str(args.validation_output.resolve()), sha256=api.sha(data), valid=True,
        records=48, accepted=8, rejected=40, helperResults=counts, counterexamples=2, artifacts=len(pins)), sort_keys=True))


if __name__ == '__main__': main()
