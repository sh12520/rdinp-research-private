"""Finite supplied-stream composition, not endpoint or runtime terminal conformance."""
import base64
import copy
import importlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import negotiation_flow_v1 as api

fixture = importlib.import_module('tests.test_negotiation_message_transcript')
fixture_path = api.phase_link.V05/'tests/test_negotiation_message_transcript.py'
if Path(fixture.__file__).resolve() != fixture_path.resolve(): raise ValueError('unexpected original transcript fixture origin')
if api.sha(fixture_path.read_bytes()) != '244415dd30e3c57a23bc57b274f8041046a5f12e2834e332e552476a2f346840':
    raise ValueError('original transcript fixture pin drift')
PLAN = fixture.PLAN_RAW
RECORDS = []


def encode(value): return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()
def b64(raw): return base64.b64encode(raw).decode('ascii')
def set_flow(record, ordinal, flow):
    raw = encode(flow); record['phases'][ordinal].update(flowBase64=b64(raw), flowSha256=api.sha(raw))
def get_flow(record, ordinal): return api.decode(base64.b64decode(record['phases'][ordinal]['flowBase64']))


def record(reject=False, duplicates=2, second_attempt=False):
    pairs, histories = fixture.transcript_with_second_attempt_selected(reject) if second_attempt else (fixture.transcript(reject), None)
    phases = []
    for ordinal, (request, response) in enumerate(pairs):
        sends = [request] if histories is None else histories[ordinal]
        flow = dict(recordVersion='RDINP-V05-PHASE-FLOW-V1-CANDIDATE', qualificationStatus=api.Q,
            sourcePhasePlanSha256=api.PLAN_PIN, initiatorEgress=[b64(raw) for raw in sends],
            arrivalResponseMappings=[dict(sourceEgressIndex=len(sends)-1, requestBase64=b64(request), responseBase64=b64(response)) for _ in range(duplicates)],
            responderEgress=[dict(sourceArrivalIndex=index, responseBase64=b64(response)) for index in range(duplicates)])
        raw = encode(flow)
        phases.append(dict(phaseId=api.PHASES[ordinal], flowBase64=b64(raw), flowSha256=api.sha(raw), selectedArrivalIndex=0))
    return dict(recordVersion='RDINP-V05-NEGOTIATION-FLOW-V1-CANDIDATE', qualificationStatus=api.Q,
        sourcePhasePlanSha256=api.PLAN_PIN, declaredTranscriptTerminal='RESOURCE_REJECTED' if reject else 'RESOURCE_COMMITTED', phases=phases)


def checked(value, label, expected=False, extra=None):
    raw = encode(value)
    result = api.audit_negotiation_flow_bytes(PLAN, raw, api.PLAN_PIN, api.sha(raw))
    RECORDS.append(dict(label=label, recordBase64=b64(raw), recordSha256=api.sha(raw), result=result, extra={} if extra is None else extra))
    assert result['negotiationFlowAuditValid'] is expected, (label, result['errors'])
    assert all(result[field] is False for field in api.FALSE), label
    return result


def replace_phase_messages(value, ordinal, mutate_request=None, mutate_response=None):
    flow = get_flow(value, ordinal); req = api.decode(base64.b64decode(flow['initiatorEgress'][0]))
    res = api.decode(base64.b64decode(flow['arrivalResponseMappings'][0]['responseBase64']))
    if mutate_request: mutate_request(req)
    if mutate_response: mutate_response(res)
    request = encode(req); res['requestPayloadSha256'] = api.sha(api.phase_link.message.canonicalize(req))
    digest = 'decisionDigest' if res['messageType'] == 'INTENT_DECISION' else 'receiptDigest'
    res['body'][digest] = api.phase_link.message.compute_response_digest(res)
    response = encode(res); flow['initiatorEgress'] = [b64(request)]
    for item in flow['arrivalResponseMappings']: item.update(requestBase64=b64(request), responseBase64=b64(response))
    for item in flow['responderEgress']: item['responseBase64'] = b64(response)
    set_flow(value, ordinal, flow)


class NegotiationFlowTests(unittest.TestCase):
    def test_both_branches_bind_all_phase_flows_without_qualification(self):
        for reject in (False, True):
            for duplicates in (1, 2, 9):
                value = record(reject, duplicates); out = checked(value, 'branch-'+str(reject)+'-arrivals-'+str(duplicates), True)
                phases = 2 if reject else 4
                self.assertEqual(phases, len(out['phaseAudits']))
                self.assertEqual(phases*(1+duplicates), out['suppliedEndpointDatagrams'])
                self.assertEqual(36 if reject else 72, out['candidateBranchDatagramBudget'])
                self.assertEqual(1000 if reject else 2000, out['candidateDeclaredTerminalDeadlineMs'])
                self.assertEqual(1 if reject else 2, len(out['logicalOperations']))
                self.assertTrue(all(item['flowAuditValid'] for item in out['phaseAudits']))
                self.assertTrue(all(item['signatureVerified'] is False for item in out['phaseAudits']))

    def test_selected_pair_follows_arrival_and_actual_supplied_response_egress_indices(self):
        for reject in (False, True):
            value = record(reject, second_attempt=True)
            for ordinal, row in enumerate(value['phases']):
                flow = get_flow(value, ordinal); flow['responderEgress'].reverse(); set_flow(value, ordinal, flow)
                row['selectedArrivalIndex'] = 1
            out = checked(value, 'second-attempt-selected-reordered-egress-'+str(reject), True)
            self.assertEqual(2, out['phaseAudits'][0]['distinctAttempts'])
            self.assertTrue(all(row['selectedResponseEgressIndex'] == 0 and row['selectedArrivalIndex'] == 1 for row in out['selectedPairWireRows']))

    def test_closed_shape_phase_count_order_and_declared_branch(self):
        changes = [
            ('root-extra', lambda v:v.update(approved=True)),
            ('qualified', lambda v:v.update(qualificationStatus='QUALIFIED')),
            ('wrong-source-plan', lambda v:v.update(sourcePhasePlanSha256='0'*64)),
            ('recovery-terminal', lambda v:v.update(declaredTranscriptTerminal='RECOVERY_REQUIRED')),
            ('three-phases', lambda v:v['phases'].pop()),
            ('empty-phases', lambda v:v.update(phases=[])),
            ('phase-order', lambda v:v['phases'].reverse()),
            ('phase-extra', lambda v:v['phases'][0].update(approved=True)),
            ('selected-index-bool', lambda v:v['phases'][0].update(selectedArrivalIndex=True)),
            ('selected-index-outside', lambda v:v['phases'][0].update(selectedArrivalIndex=2)),
            ('declared-rejected-with-four', lambda v:v.update(declaredTranscriptTerminal='RESOURCE_REJECTED'))]
        for label, change in changes:
            value = record(); change(value); checked(value, label)
        value = record(True); value['declaredTranscriptTerminal'] = 'RESOURCE_COMMITTED'; checked(value, 'declared-committed-with-two')

    def test_exact_phase_flow_bytes_and_selected_pair_cannot_be_detached(self):
        for label, change in (
            ('flow-hash-mismatch', lambda v:v['phases'][0].update(flowSha256='0'*64)),
            ('flow-base64-invalid', lambda v:v['phases'][0].update(flowBase64='%%%')),
            ('flow-wrong-row-phase', lambda v:v['phases'][0].update(phaseId='INTENT_REPLAY'))):
            value = record(); change(value); checked(value, label)
        value = record(); value['phases'][0].update(flowBase64=value['phases'][1]['flowBase64'], flowSha256=value['phases'][1]['flowSha256'])
        checked(value, 'valid-other-phase-bytes-in-first-row')
        for label, change in (
            ('selected-response-egress-missing', lambda f:f['responderEgress'].pop()),
            ('arrival-detached-request', lambda f:f['arrivalResponseMappings'][0].update(sourceEgressIndex=1)),
            ('response-egress-reused-index', lambda f:f['responderEgress'][1].update(sourceArrivalIndex=0))):
            value = record(); flow = get_flow(value, 0); change(flow); set_flow(value, 0, flow); checked(value, label)

    def test_unselected_but_individually_valid_business_response_conflict_is_not_hidden(self):
        for ordinal, field in ((0, 'resourceEpoch'), (2, 'acceptedResourceEpoch')):
            value = record(); flow = get_flow(value, ordinal)
            res = api.decode(base64.b64decode(flow['arrivalResponseMappings'][1]['responseBase64']))
            res['body'][field] += 1
            digest = 'decisionDigest' if ordinal == 0 else 'receiptDigest'
            res['body'][digest] = api.phase_link.message.compute_response_digest(res)
            raw = encode(res); flow['arrivalResponseMappings'][1]['responseBase64'] = b64(raw)
            flow['responderEgress'][1]['responseBase64'] = b64(raw); set_flow(value, ordinal, flow)
            old = api.phase_link.audit_phase_flow_bytes(PLAN, encode(flow), api.PLAN_PIN, api.sha(encode(flow)))
            self.assertTrue(old['flowAuditValid'], old['errors'])
            out = checked(value, 'unselected-conflicting-business-response-'+str(ordinal), extra=dict(originalSinglePhaseAudit=old))
            self.assertIn('conflicting supplied business response', out['errors'][0])

    def test_cross_phase_operation_replay_and_offer_binding_rejected(self):
        cases = (
            ('replay-request-identity', 1, lambda q:q.update(requestId='req-other'), lambda r:r.update(requestId='req-other')),
            ('replay-operation-identity', 1, lambda q:q.update(operationId='op-other'), lambda r:r.update(operationId='op-other')),
            ('negotiation-changed', 1, lambda q:q.update(negotiationId='neg-other'), lambda r:r.update(negotiationId='neg-other')),
            ('replay-body-changed', 1, None, lambda r:r['body'].update(resourceEpoch=99)),
            ('commit-unbound-offer', 2, lambda q:q['body'].update(fencingToken=99), None),
            ('receipt-unbound-reservation', 2, None, lambda r:r['body'].update(reservationId='reservation-other')))
        for label, ordinal, req, res in cases:
            value = record(); replace_phase_messages(value, ordinal, req, res)
            checked(value, label)

    def test_external_bytes_and_private_dependency_read_drift_fail_closed(self):
        value = record(); raw = encode(value)
        for label, plan, record_raw, psha, rsha in (
            ('external-plan-sha', PLAN, raw, '0'*64, api.sha(raw)),
            ('external-record-sha', PLAN, raw, api.PLAN_PIN, '0'*64),
            ('invalid-record-utf8', PLAN, b'\xff', api.PLAN_PIN, api.sha(b'\xff')),
            ('duplicate-record-key', PLAN, b'{"phases":[],"phases":[]}', api.PLAN_PIN, api.sha(b'{"phases":[],"phases":[]}')),
            ('nonfinite-record', PLAN, b'{"x":NaN}', api.PLAN_PIN, api.sha(b'{"x":NaN}'))):
            out = api.audit_negotiation_flow_bytes(plan, record_raw, psha, rsha)
            RECORDS.append(dict(label=label, recordBase64=b64(record_raw), recordSha256=api.sha(record_raw), expectedPlanSha256=psha,
                expectedRecordSha256=rsha, result=out, extra={}))
            self.assertFalse(out['negotiationFlowAuditValid']); self.assertTrue(all(out[field] is False for field in api.FALSE))
        plan = json.dumps(json.loads(PLAN), indent=1).encode()
        out = api.audit_negotiation_flow_bytes(plan, raw, api.sha(plan), api.sha(raw))
        RECORDS.append(dict(label='rehashed-unreviewed-plan-generation', planBase64=b64(plan), recordBase64=b64(raw),
            recordSha256=api.sha(raw), expectedPlanSha256=api.sha(plan), expectedRecordSha256=api.sha(raw), result=out, extra={}))
        self.assertFalse(out['negotiationFlowAuditValid']); self.assertIn('unreviewed', out['errors'][0])
        original = Path.read_bytes
        sources = [api.SCHEMA_SOURCE, api.PHASE_SOURCE] + [api.phase_link.V05/name for name in api.phase_link.DEPENDENCIES]
        for target in sources:
            def controlled(path):
                got = original(path); return got+b' ' if path.resolve() == target.resolve() else got
            with patch.object(Path, 'read_bytes', controlled):
                out = checked(value, 'controlled-read-drift-'+target.name, extra=dict(controlledReadPath=target.relative_to(api.ROOT).as_posix()))
            self.assertIn('pin drift', out['errors'][0])
