"""Finite local Node/Python comparison; save exact child-process bytes without overwriting evidence."""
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
PY = ROOT/'outputs/rdinp-v05-phase-flow-link-candidate-v1'
sys.path.insert(0, str(PY))
import phase_flow_link_v1 as reference
import test_phase_flow_link_v1 as fixture

NODE = shutil.which('node')
if NODE is None:
    raise RuntimeError('Node is required; no skipped cross-runtime comparison')
SCRIPT = HERE/'phase_flow_node_v1.js'
PLAN = fixture.fixture.PLAN_RAW
JOURNAL = []
COMPARISONS = []


def sha(raw): return hashlib.sha256(raw).hexdigest()
def b64(raw): return base64.b64encode(raw).decode('ascii')
def encode(value): return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
def envelope(raw, plan=PLAN):
    return dict(planBase64=b64(plan), flowBase64=b64(raw), expectedPlanSha256=sha(plan), expectedFlowSha256=sha(raw))


def call(raw, label, inline=None):
    command = [NODE, str(SCRIPT)] if inline is None else [NODE, '-e', inline]
    completed = subprocess.run(command, input=raw, capture_output=True, cwd=HERE, timeout=20, check=False)
    row = dict(ordinal=len(JOURNAL)+1, label=label, command=command, cwd=str(HERE), exitCode=completed.returncode)
    for key, data in (('stdin', raw), ('stdout', completed.stdout), ('stderr', completed.stderr)):
        row[key+'Base64'] = b64(data); row[key+'Sha256'] = sha(data)
    JOURNAL.append(row)
    return completed


def compare(raw, label, expected, envelope_override=None):
    supplied = envelope(raw) if envelope_override is None else envelope_override
    completed = call(encode(supplied), label)
    if completed.returncode != 0:
        raise AssertionError((label, completed.returncode, completed.stderr.decode()))
    actual = json.loads(completed.stdout)
    assert all(actual[field] is False for field in reference.FALSE), label
    assert actual['flowAuditValid'] is expected['flowAuditValid'], (label, actual, expected)
    assert actual['callerSuppliedThreeStreamBindingValid'] is expected['callerSuppliedThreeStreamBindingValid'], label
    assert actual['recordVersion'] == expected['recordVersion'] and actual['qualificationStatus'] == reference.Q
    exact = False
    if expected['flowAuditValid']:
        assert encode(actual) == encode(expected), (label, actual, expected)
        exact = True
    else:
        assert actual['errors'] and isinstance(actual['errors'], list), label
    COMPARISONS.append(dict(label=label, processOrdinal=len(JOURNAL), pythonResult=expected, nodeResult=actual,
        completeCanonicalSuccessfulOutputCompared=exact, diagnosticWordingCompared=False))


def compare_value(value, label, accepted=False):
    raw = encode(value)
    expected = reference.audit_phase_flow_bytes(PLAN, raw, reference.PLAN_PIN, sha(raw))
    assert expected['flowAuditValid'] is accepted, (label, expected)
    compare(raw, label, expected)


class NodeFlowTests(unittest.TestCase):
    def test_preserved_27_ordinary_byte_vectors(self):
        saved = (PY/'local-run-v2-20261008.json').read_bytes()
        assert sha(saved) == '6a486c9c996ed5bd0a5a657e3df8ab8254041a11ac5781900835e93085fa45c5'
        records = json.loads(saved)['suppliedFlowRecords']
        ordinary = [r for r in records if not r['label'].startswith('synthetic-dependency-byte-drift-')]
        self.assertEqual(27, len(ordinary))
        self.assertEqual(7, sum(r['result']['flowAuditValid'] for r in ordinary))
        for row in ordinary:
            raw = base64.b64decode(row['flowBase64'], validate=True)
            self.assertEqual(row['flowSha256'], sha(raw))
            current = reference.audit_phase_flow_bytes(PLAN, raw, reference.PLAN_PIN, sha(raw))
            self.assertEqual(row['result'], current)
            compare(raw, 'preserved-'+row['label'], current)

    def test_pair_identity_and_digest_negative_controls(self):
        for key, changed in (('responseToAttempt', 2), ('requestPayloadSha256', '0'*64),
            ('negotiationId', 'neg-other'), ('intentId', 'intent-other'), ('requestId', 'request-other'),
            ('operationId', 'op-other'), ('phaseId', 'INTENT_REPLAY'),
            ('messageId', '00000000-0000-4000-8000-000000000001'), ('nonce', 'synthetic-nonce')):
            value = fixture.flow(duplicates=1)
            response = json.loads(base64.b64decode(value['responderEgress'][0]['responseBase64']))
            request = json.loads(base64.b64decode(value['initiatorEgress'][0]))
            if key == 'nonce': response['signature']['nonce'] = request['signature']['nonce']
            elif key == 'messageId': response[key] = request[key]
            else: response[key] = changed
            response['body']['decisionDigest'] = reference.message.compute_response_digest(response)
            res = b64(encode(response))
            value['arrivalResponseMappings'][0]['responseBase64'] = res
            value['responderEgress'][0]['responseBase64'] = res
            compare_value(value, 'pair-negative-'+key)
        for kind, phase, digest in (('INTENT_REQUEST', 'INTENT_INITIAL', 'decisionDigest'),
            ('COMMIT_REQUEST', 'COMMIT_INITIAL', 'receiptDigest')):
            value = fixture.flow(kind, phase, duplicates=1)
            response = json.loads(base64.b64decode(value['responderEgress'][0]['responseBase64']))
            response['body'][digest] = '0'*64
            res = b64(encode(response)); value['arrivalResponseMappings'][0]['responseBase64'] = res
            value['responderEgress'][0]['responseBase64'] = res
            compare_value(value, 'stable-digest-negative-'+digest)

    def test_independent_history_rejects_gaps_regression_reuse_and_changed_wire(self):
        first = base64.b64decode(fixture.flow(duplicates=1)['initiatorEgress'][0])
        second = fixture.fixture.next_attempt(first, 2)
        for label, requests in (('gap', [first, fixture.fixture.next_attempt(first, 3)]),
            ('regress', [first, second, first]), ('starts-two', [second]),
            ('changed-attempt-wire', [first, json.dumps(json.loads(first), indent=2).encode()])):
            value = fixture.flow(duplicates=1); value['initiatorEgress'] = [b64(raw) for raw in requests]
            compare_value(value, 'history-negative-'+label)
        for key in ('messageId', 'nonce', 'value', 'operationId'):
            req = json.loads(second); old = json.loads(first)
            if key in ('nonce', 'value'): req['signature'][key] = old['signature'][key]
            elif key == 'operationId': req[key] += '-other'
            else: req[key] = old[key]
            value = fixture.flow(duplicates=1); value['initiatorEgress'].append(b64(encode(req)))
            compare_value(value, 'history-negative-'+key)

    def test_wire_layout_and_event_reordering_positive_controls(self):
        value = fixture.flow(); value['responderEgress'].reverse()
        compare_value(value, 'positive-reordered-response-egress', True)
        value = fixture.flow(duplicates=1); value['initiatorEgress'] *= 2
        value['arrivalResponseMappings'][0]['sourceEgressIndex'] = 1
        compare_value(value, 'positive-same-attempt-two-actual-egress', True)
        value = fixture.flow(duplicates=1)
        for request_side in (True, False):
            new = copy.deepcopy(value)
            if request_side:
                pretty = b64(json.dumps(json.loads(base64.b64decode(new['initiatorEgress'][0])), indent=2).encode())
                new['initiatorEgress'][0] = pretty; new['arrivalResponseMappings'][0]['requestBase64'] = pretty
            else:
                pretty = b64(json.dumps(json.loads(base64.b64decode(new['responderEgress'][0]['responseBase64'])), indent=2).encode())
                new['arrivalResponseMappings'][0]['responseBase64'] = pretty; new['responderEgress'][0]['responseBase64'] = pretty
            compare_value(new, 'positive-consistent-pretty-'+str(request_side), True)

    def test_closed_cli_and_source_digest_rejections(self):
        raw = encode(fixture.flow(duplicates=1)); good = envelope(raw)
        for label, envelope_raw in (('empty', b''), ('duplicate', b'{"planBase64":"x","planBase64":"y"}'),
            ('bad-utf8', b'\xff'), ('nonfinite', b'{"x":NaN}'), ('wrong-root', b'[]'),
            ('unknown-field', encode(dict(good, extra=True))), ('bad-base64', encode(dict(good, flowBase64='%%%'))),
            ('wrong-base64-type', encode(dict(good, flowBase64=True)))):
            completed = call(envelope_raw, 'cli-negative-'+label)
            self.assertEqual(2, completed.returncode); self.assertEqual(b'', completed.stdout); self.assertTrue(completed.stderr)
        for field in ('expectedPlanSha256', 'expectedFlowSha256'):
            supplied = dict(good); supplied[field] = '0'*64
            expected = reference.audit_phase_flow_bytes(PLAN, raw, supplied['expectedPlanSha256'], supplied['expectedFlowSha256'])
            compare(raw, 'source-digest-negative-'+field, expected, supplied)
        plan = json.dumps(json.loads(PLAN), indent=1).encode()
        expected = reference.audit_phase_flow_bytes(plan, raw, sha(plan), sha(raw))
        compare(raw, 'self-rehashed-unreviewed-plan', expected, envelope(raw, plan))

    def test_controlled_read_drift_rejects_all_eight_dependencies(self):
        # Patch only the private child process's read function AFTER loading the module.
        # No original file is modified; Python's five prior controls are not Node inputs.
        names = list(reference.DEPENDENCIES) + ['local_evidence_bundle_node_v1.js',
            'negotiation_message_schema_node_v1.js', 'tests/phase_plan_node_audit.js']
        for name in names:
            target = str(reference.V05/name)
            inline = "const fs=require('node:fs'),path=require('node:path');const api=require("+json.dumps(str(SCRIPT))+ ");" + \
                "const original=fs.readFileSync;const target=path.resolve("+json.dumps(target)+");" + \
                "fs.readFileSync=function(file,...args){const raw=original.call(fs,file,...args);" + \
                "return typeof file==='string'&&path.resolve(file)===target?Buffer.concat([raw,Buffer.from(' ')]):raw;};" + \
                "process.stdout.write(JSON.stringify(api.cliBytes(original(0)))+'\\n');"
            completed = call(encode(envelope(encode(fixture.flow(duplicates=1)))), 'controlled-read-drift-'+name, inline)
            self.assertEqual(0, completed.returncode)
            actual = json.loads(completed.stdout)
            self.assertFalse(actual['flowAuditValid']); self.assertIn('dependency pin drift', actual['errors'][0])
            self.assertTrue(all(actual[field] is False for field in reference.FALSE))


def preservation():
    manifest = ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json'
    raw = manifest.read_bytes()
    assert sha(raw) == '6ca46ee795fbc4f1aeef20c72e5d8f8fe3a04240e180b5921b7e0f4e3aa6a7d1'
    pins = dict(json.loads(raw)['sourcePins']); pins[manifest.relative_to(ROOT).as_posix()] = sha(raw)
    previous = json.loads((PY/'validation-v1-20261008.json').read_bytes())
    for key in ('artifactsAndIndexSha256',): pins.update(previous[key])
    pins[(PY/'validation-v1-20261008.json').relative_to(ROOT).as_posix()] = sha((PY/'validation-v1-20261008.json').read_bytes())
    for file in HERE.glob('*'):
        if file.suffix in ('.js', '.py'): pins[file.relative_to(ROOT).as_posix()] = sha(file.read_bytes())
    assert all(sha((ROOT/name).read_bytes()) == digest for name, digest in pins.items())
    return pins


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--evidence-output', type=Path, required=True)
    args = parser.parse_args()
    if args.evidence_output.exists(): raise FileExistsError('choose a new version; do not overwrite evidence')
    before = preservation(); start = time.monotonic(); stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NodeFlowTests))
    after = {name: sha((ROOT/name).read_bytes()) for name in before}; assert before == after
    owner = json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    owner_flags = {field: owner[field] for field in ('approved', 'protocolDecisionFrozen', 'formalHostRunAllowed')}
    assert all(value is False for value in owner_flags.values())
    record = dict(recordVersion='RDINP-V05-PHASE-FLOW-NODE-LOCAL-RUN-V1', qualificationStatus=reference.Q,
        recordedAtUtc=datetime.now(timezone.utc).isoformat(), pythonVersion=platform.python_version(),
        nodeVersion=subprocess.run([NODE, '--version'], capture_output=True, check=True).stdout.decode().strip(),
        testsRun=result.testsRun, failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        exitCode=0 if result.wasSuccessful() else 1, durationSeconds=round(time.monotonic()-start, 6), terminalText=stream.getvalue(),
        sourceSha256Before=before, sourceSha256After=after, sourceHashesUnchanged=before==after,
        actualNodeProcessCalls=JOURNAL, runtimeComparisons=COMPARISONS, ownerFlags=owner_flags,
        completeSuccessfulOutputComparisonCount=sum(x['completeCanonicalSuccessfulOutputCompared'] for x in COMPARISONS),
        rejectedDecisionComparisonCount=sum(not x['nodeResult']['flowAuditValid'] for x in COMPARISONS),
        nodeSourcesExecutedPython=False, independentPairHistoryJoinImplementation=True,
        parserSchemaPlanUtilitiesReused=True, allJsonLanguageEquivalenceClaimed=False,
        sharedPythonHashesAreContractReferencesNotNodeExecutionProof=True,
        signaturesVerified=False, productionSchemaOrEnumChanged=False, remoteOrEndpointRun=False, fullProtocolQualified=False)
    data = encode(record)+b'\n'
    with args.evidence_output.open('xb') as output: output.write(data)
    print(json.dumps(dict(path=str(args.evidence_output.resolve()), sha256=sha(data), testsRun=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped), exitCode=record['exitCode'],
        durationSeconds=record['durationSeconds'], sourcePins=len(before), actualNodeProcessCalls=len(JOURNAL),
        completeSuccessfulOutputs=record['completeSuccessfulOutputComparisonCount'], rejectedComparisons=record['rejectedDecisionComparisonCount'],
        terminalText=stream.getvalue()), sort_keys=True))
    return record['exitCode']


if __name__ == '__main__': raise SystemExit(main())
