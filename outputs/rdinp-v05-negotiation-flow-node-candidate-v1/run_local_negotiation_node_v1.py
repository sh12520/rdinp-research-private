"""Finite Node/Python composition comparison. Preserve exact process bytes; never overwrite a run."""
import argparse
import base64
import copy
import hashlib
import io
import json
import platform
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = ROOT/'outputs/rdinp-v05-negotiation-flow-candidate-v1'
sys.path.insert(0, str(PY))
import negotiation_flow_v1 as reference
import test_negotiation_flow_v1 as fixture

NODE = shutil.which('node')
if NODE is None: raise RuntimeError('Node is required; no skipped comparison')
SCRIPT = HERE/'negotiation_flow_node_v1.js'
PLAN = fixture.PLAN
JOURNAL = []
COMPARISONS = []


def sha(raw): return hashlib.sha256(raw).hexdigest()
def b64(raw): return base64.b64encode(raw).decode('ascii')
def encode(value): return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
def envelope(record_raw, plan_raw=PLAN, psha=None, rsha=None):
    return dict(planBase64=b64(plan_raw), recordBase64=b64(record_raw),
        expectedPlanSha256=sha(plan_raw) if psha is None else psha, expectedRecordSha256=sha(record_raw) if rsha is None else rsha)


def call(raw, label, inline=None):
    command = [NODE, str(SCRIPT)] if inline is None else [NODE, '-e', inline]
    completed = subprocess.run(command, input=raw, capture_output=True, cwd=HERE, timeout=30, check=False)
    row = dict(ordinal=len(JOURNAL)+1, label=label, command=command, cwd=str(HERE), exitCode=completed.returncode)
    for key, data in (('stdin', raw), ('stdout', completed.stdout), ('stderr', completed.stderr)):
        row[key+'Base64'] = b64(data); row[key+'Sha256'] = sha(data)
    JOURNAL.append(row)
    return completed


def compare(raw, label, expected, supplied=None):
    completed = call(encode(envelope(raw) if supplied is None else supplied), label)
    assert completed.returncode == 0 and completed.stderr == b'', (label, completed.returncode, completed.stderr)
    actual = json.loads(completed.stdout)
    assert all(actual[field] is False for field in reference.FALSE), label
    for field in ('negotiationFlowAuditValid', 'selectedArrivalPairsJoined', 'allSuppliedBusinessResponsesConsistent',
        'recordVersion', 'qualificationStatus'): assert actual[field] == expected[field], (label, field, actual, expected)
    exact = expected['negotiationFlowAuditValid']
    if exact: assert encode(actual) == encode(expected), (label, actual, expected)
    else: assert actual['errors'] and isinstance(actual['errors'], list), label
    COMPARISONS.append(dict(label=label, processOrdinal=len(JOURNAL), pythonResult=expected, nodeResult=actual,
        completeCanonicalSuccessfulOutputCompared=exact, diagnosticWordingCompared=False))


def compare_value(value, label, accepted=False, raw=None):
    raw = encode(value) if raw is None else raw
    expected = reference.audit_negotiation_flow_bytes(PLAN, raw, reference.PLAN_PIN, sha(raw))
    assert expected['negotiationFlowAuditValid'] is accepted, (label, expected['errors'])
    compare(raw, label, expected)


class NegotiationNodeTests(unittest.TestCase):
    def test_saved_41_ordinary_complete_byte_records(self):
        raw = (PY/'local-run-v1-20261008.json').read_bytes()
        assert sha(raw) == '6f17c50df120a5ff120d3ddecc78c08a2c3f41ae39243c827998c7b1017f042b'
        saved = json.loads(raw)['suppliedNegotiationFlowRecords']
        ordinary = [row for row in saved if 'controlledReadPath' not in row['extra']]
        self.assertEqual((41, 8), (len(ordinary), sum(row['result']['negotiationFlowAuditValid'] for row in ordinary)))
        for row in ordinary:
            raw = base64.b64decode(row['recordBase64'], validate=True); assert sha(raw) == row['recordSha256']
            plan = base64.b64decode(row['planBase64'], validate=True) if 'planBase64' in row else PLAN
            psha = row.get('expectedPlanSha256', reference.PLAN_PIN); rsha = row.get('expectedRecordSha256', sha(raw))
            expected = reference.audit_negotiation_flow_bytes(plan, raw, psha, rsha)
            assert expected == row['result'], row['label']
            compare(raw, 'preserved-'+row['label'], expected, envelope(raw, plan, psha, rsha))

    def test_consistent_source_wire_layouts_compare_complete_outputs(self):
        for reject in (False, True):
            value = fixture.record(reject, duplicates=1)
            compare_value(value, 'parent-pretty-wire-'+str(reject), True, json.dumps(value, indent=2).encode())
            value = fixture.record(reject, duplicates=1)
            for ordinal, row in enumerate(value['phases']):
                flow_raw = json.dumps(fixture.get_flow(value, ordinal), indent=2).encode()
                row.update(flowBase64=b64(flow_raw), flowSha256=sha(flow_raw))
            compare_value(value, 'nested-flow-pretty-wire-'+str(reject), True)

    def test_every_candidate_schema_keyword_has_closed_negative_controls(self):
        cases = (
            ('missing-required', lambda v:v.pop('recordVersion')),
            ('wrong-const', lambda v:v.update(recordVersion='OTHER')),
            ('root-type', lambda v:None),
            ('phases-too-many', lambda v:v['phases'].append(copy.deepcopy(v['phases'][0]))),
            ('phase-item-type', lambda v:v['phases'].__setitem__(0, 'not-an-object')),
            ('phase-missing-required', lambda v:v['phases'][0].pop('flowSha256')),
            ('wrong-phase-enum', lambda v:v['phases'][0].update(phaseId='PROBE')),
            ('base64-min-length', lambda v:v['phases'][0].update(flowBase64='A')),
            ('hash-pattern-short', lambda v:v['phases'][0].update(flowSha256='0'*63)),
            ('hash-pattern-newline', lambda v:v['phases'][0].update(flowSha256='0'*64+'\n')),
            ('index-minimum', lambda v:v['phases'][0].update(selectedArrivalIndex=-1)),
            ('index-maximum', lambda v:v['phases'][0].update(selectedArrivalIndex=289)),
            ('index-type', lambda v:v['phases'][0].update(selectedArrivalIndex='0')))
        for label, change in cases:
            value = fixture.record(); change(value)
            if label == 'root-type': value = []
            compare_value(value, 'schema-negative-'+label)

    def test_selected_global_freshness_and_distinct_operations_are_not_skipped(self):
        for field in ('messageId', 'nonce'):
            value = fixture.record(); first_flow = fixture.get_flow(value, 0)
            first = json.loads(base64.b64decode(first_flow['initiatorEgress'][0]))
            def change(req):
                if field == 'messageId': req['messageId'] = first['messageId']
                else: req['signature']['nonce'] = first['signature']['nonce']
            fixture.replace_phase_messages(value, 1, change, None)
            compare_value(value, 'selected-cross-phase-reuse-'+field)
        for field in ('requestId', 'operationId'):
            value = fixture.record(); first = json.loads(base64.b64decode(fixture.get_flow(value, 0)['initiatorEgress'][0]))
            for ordinal in (2, 3):
                fixture.replace_phase_messages(value, ordinal, lambda req:req.update({field:first[field]}), lambda res:res.update({field:first[field]}))
            compare_value(value, 'commit-not-distinct-'+field)
        value = fixture.record()
        for ordinal in (2, 3): fixture.replace_phase_messages(value, ordinal, None, lambda res:res['body'].update(acceptedResourceEpoch=99))
        compare_value(value, 'consistent-but-wrong-accepted-resource-epoch')

    def test_closed_cli_parsing_and_direct_api_arguments(self):
        good = envelope(encode(fixture.record(duplicates=1)))
        for label, raw in (
            ('empty', b''), ('duplicate', b'{"recordBase64":"A","recordBase64":"B"}'),
            ('invalid-utf8', b'\xff'), ('nonfinite', b'{"x":NaN}'), ('root-array', b'[]'),
            ('extra', encode(dict(good, approved=True))), ('bad-base64', encode(dict(good, recordBase64='%%%'))),
            ('base64-type', encode(dict(good, planBase64=True)))):
            completed = call(raw, 'cli-negative-'+label)
            self.assertEqual(2, completed.returncode); self.assertEqual(b'', completed.stdout); self.assertTrue(completed.stderr)
        for label, expression in (('missing-four-arguments', ''), ('not-plan-buffer', "'not bytes',Buffer.from('{}'),'x','y'"),
            ('not-record-buffer', "Buffer.from('{}'),'not bytes','x','y'"), ('wrong-digest-types', "Buffer.from('{}'),Buffer.from('{}'),false,[]")):
            inline = 'const api=require('+json.dumps(str(SCRIPT))+');process.stdout.write(JSON.stringify(api.auditNegotiationFlowBytes('+expression+"))+'\\n');"
            completed = call(b'', 'direct-api-negative-'+label, inline)
            self.assertEqual(0, completed.returncode)
            actual = json.loads(completed.stdout); self.assertFalse(actual['negotiationFlowAuditValid'])
            self.assertTrue(actual['errors']); self.assertTrue(all(actual[field] is False for field in reference.FALSE))

    def test_all_twelve_dependency_read_drifts_reject_without_editing_files(self):
        for relative in (
            'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation-flow.schema.json',
            'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation_flow_v1.py',
            'outputs/rdinp-v05-phase-flow-link-candidate-v1/phase_flow_link_v1.py',
            *('outputs/6g-rdinp-v0.5-reliability-candidate/'+name for name in reference.phase_link.DEPENDENCIES),
            'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js',
            'outputs/6g-rdinp-v0.5-reliability-candidate/local_evidence_bundle_node_v1.js',
            'outputs/6g-rdinp-v0.5-reliability-candidate/negotiation_message_schema_node_v1.js',
            'outputs/6g-rdinp-v0.5-reliability-candidate/tests/phase_plan_node_audit.js'):
            target = str(ROOT/relative)
            inline = "const fs=require('node:fs'),path=require('node:path');const api=require("+json.dumps(str(SCRIPT))+");" + \
                "const original=fs.readFileSync;const target=path.resolve("+json.dumps(target)+");" + \
                "fs.readFileSync=function(file,...args){const raw=original.call(fs,file,...args);" + \
                "return typeof file==='string'&&path.resolve(file)===target?Buffer.concat([raw,Buffer.from(' ')]):raw;};" + \
                "process.stdout.write(JSON.stringify(api.cliBytes(original(0)))+'\\n');"
            completed = call(encode(envelope(encode(fixture.record(duplicates=1)))), 'controlled-read-drift-'+relative, inline)
            self.assertEqual(0, completed.returncode)
            actual = json.loads(completed.stdout); self.assertFalse(actual['negotiationFlowAuditValid'])
            self.assertEqual(['preserved dependency pin drift: '+relative], actual['errors'])
            self.assertTrue(all(actual[field] is False for field in reference.FALSE))


def preservation():
    manifest = ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
    raw = manifest.read_bytes(); assert sha(raw) == '6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1'
    pins = dict(json.loads(raw)['sourcePins']); pins[manifest.relative_to(ROOT).as_posix()] = sha(raw)
    for directory, validation_pin in (
        ('rdinp-v05-phase-flow-node-candidate-v1', 'eb6291f2330c563563b5cd17c895d015f4885d287402d91e6399dea11c09f64e'),
        ('rdinp-v05-negotiation-flow-candidate-v1', 'c9660ca8f76541df5aa35d47e541523e79ecd6147c56e680b3a49816ae32df6f')):
        file = ROOT/'outputs'/directory/'validation-v1-20261008.json'; raw = file.read_bytes(); assert sha(raw) == validation_pin
        pins.update(json.loads(raw)['artifactsAndIndexSha256']); pins[file.relative_to(ROOT).as_posix()] = sha(raw)
    for file in HERE.iterdir():
        if file.suffix in ('.js', '.py'): pins[file.relative_to(ROOT).as_posix()] = sha(file.read_bytes())
    assert all(sha((ROOT/name).read_bytes()) == digest for name, digest in pins.items())
    return pins


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--evidence-output', type=Path, required=True)
    args = parser.parse_args()
    if args.evidence_output.exists(): raise FileExistsError('choose a new version; do not overwrite evidence')
    before = preservation(); start = time.monotonic(); stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiationNodeTests))
    after = {name:sha((ROOT/name).read_bytes()) for name in before}; assert before == after
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags = {field:owner[field] for field in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(value is False for value in flags.values())
    record = dict(recordVersion='RDINP-V05-NEGOTIATION-FLOW-NODE-LOCAL-RUN-V1-CANDIDATE', qualificationStatus=reference.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(), pythonVersion=platform.python_version(),
        nodeVersion=subprocess.run([NODE,'--version'], capture_output=True, check=True).stdout.decode().strip(),
        testsRun=result.testsRun, failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1, durationSeconds=round(time.monotonic()-start,6), terminalText=stream.getvalue(),
        sourceSha256Before=before, sourceSha256After=after, sourceHashesUnchanged=before==after, ownerFlags=flags,
        actualNodeProcessCalls=JOURNAL, runtimeComparisons=COMPARISONS,
        completeSuccessfulOutputComparisonCount=sum(r['completeCanonicalSuccessfulOutputCompared'] for r in COMPARISONS),
        rejectedDecisionComparisonCount=sum(not r['nodeResult']['negotiationFlowAuditValid'] for r in COMPARISONS),
        independentCompositionSemanticsAndJoins=True, pinnedNodePhaseUtilitiesReused=True, nodeSourcesExecutedPython=False,
        sharedPythonOutputFieldsAreContractReferences=True, fullJsonLanguageEquivalenceClaimed=False,
        realCaptureOrEndpointObserved=False, productionSchemaOrEnumModified=False, fullProtocolQualified=False)
    data = encode(record)+b'\n'
    with args.evidence_output.open('xb') as file:file.write(data)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()), sha256=sha(data), testsRun=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped), exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'], sourcePins=len(before), actualNodeProcessCalls=len(JOURNAL),
        completeSuccessfulOutputs=record['completeSuccessfulOutputComparisonCount'], rejectedComparisons=record['rejectedDecisionComparisonCount'],
        terminalText=stream.getvalue()), sort_keys=True))
    return record['exitCode']


if __name__ == '__main__': raise SystemExit(main())
