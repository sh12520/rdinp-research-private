"""Finite local evidence joins, preserving original helper contracts."""
import base64
import copy
import importlib
import unittest
from pathlib import Path
from unittest.mock import patch
import indexed_flow_loss_v1 as api

fixture = importlib.import_module('test_negotiation_flow_v1')
FIXTURE = api.FLOW_SOURCE.parent/'test_negotiation_flow_v1.py'
if Path(fixture.__file__).resolve() != FIXTURE.resolve() or api.sha(FIXTURE.read_bytes()) != '9af5e6f393bfe21ff75d55b44ad4766cc49870094994afb43a77597808078a9d':
    raise ValueError('unexpected preserved composition fixture')
PLAN, encode, b64 = fixture.PLAN, fixture.encode, fixture.b64
RECORDS = []


def sample(reject=False, copies=1, dropped_prefix=0, reordered=False):
    value = fixture.record(reject, duplicates=1)
    rows = []
    for ordinal, phase_row in enumerate(value['phases']):
        phase = fixture.get_flow(value, ordinal)
        request = phase['initiatorEgress'][0]; response = phase['responderEgress'][0]['responseBase64']
        phase['initiatorEgress'] = [request]*(copies+dropped_prefix)
        phase['arrivalResponseMappings'] = [dict(sourceEgressIndex=i+dropped_prefix, requestBase64=request, responseBase64=response) for i in range(copies)]
        phase['responderEgress'] = [dict(sourceArrivalIndex=i, responseBase64=response) for i in range(copies)]
        if reordered: phase['responderEgress'].reverse()
        fixture.set_flow(value, ordinal, phase)
        rows.append(dict(phaseId=phase_row['phaseId'], requestDropped=[True]*dropped_prefix+[False]*copies, responseDropped=[False]*copies))
    raw = encode(value)
    return value, dict(recordVersion='RDINP-V05-INDEXED-FLOW-LOSS-V1-CANDIDATE', qualificationStatus=api.Q,
        sourcePhasePlanSha256=api.PLAN_PIN, negotiationFlowSha256=api.sha(raw), phases=rows)


def checked(flow, loss, label, expected=False, extra=None, overrides=None):
    fraw, lraw = encode(flow), encode(loss)
    args = [PLAN, fraw, lraw, api.PLAN_PIN, api.sha(fraw), api.sha(lraw)]
    if overrides:
        for index, value in overrides.items(): args[index] = value
    out = api.audit_indexed_flow_loss_bytes(*args)
    RECORDS.append(dict(label=label, supplied=[b64(x) for x in args[:3]], externalSha256=args[3:],
        result=out, extra={} if extra is None else extra))
    assert out['indexedFlowLossAuditValid'] is expected, (label, out['errors'])
    assert all(out[field] is False for field in api.FALSE)
    return out


def old_args(flow, loss, ordinal=0):
    phase = fixture.get_flow(flow, ordinal)
    return (PLAN, [base64.b64decode(x) for x in phase['initiatorEgress']], loss['phases'][ordinal]['requestDropped'],
        [(base64.b64decode(row['requestBase64']), [base64.b64decode(row['responseBase64'])]) for row in phase['arrivalResponseMappings']],
        loss['phases'][ordinal]['responseDropped'])


class IndexedLossTests(unittest.TestCase):
    def test_both_branches_actual_send_loss_prefix_and_same_bytes(self):
        for reject in (False, True):
            for prefix in (0, 2):
                flow, loss = sample(reject, copies=2, dropped_prefix=prefix)
                out = checked(flow, loss, 'branch-'+str(reject)+'-lost-prefix-'+str(prefix), True)
                self.assertTrue(out['requestLossBoundsHeldInGivenTrace'])
                self.assertTrue(out['responseLossBoundsHeldInGivenTrace'])
                self.assertEqual(prefix+2, len(out['phaseEventJoins'][0]['requestEventRows']))

    def test_identical_request_multiset_cannot_substitute_reported_dropped_index(self):
        flow, loss = sample(dropped_prefix=1)
        phase = fixture.get_flow(flow, 0); phase['arrivalResponseMappings'][0]['sourceEgressIndex'] = 0
        fixture.set_flow(flow, 0, phase); loss['negotiationFlowSha256'] = api.sha(encode(flow))
        old = api.loss_api.audit_bidirectional_exchange_loss_bytes(*old_args(flow, loss))
        structural = api.flow_api.audit_negotiation_flow_bytes(PLAN, encode(flow), api.PLAN_PIN, api.sha(encode(flow)))
        self.assertTrue(old['valid']); self.assertTrue(structural['negotiationFlowAuditValid'])
        out = checked(flow, loss, 'identical-request-dropped-index-alias', extra=dict(originalPhaseLossAudit=old, originalStructuralAudit=structural))
        self.assertIn('request event index', out['errors'][0])

    def test_identical_selected_response_must_be_its_delivered_send(self):
        flow, loss = sample(copies=2); loss['phases'][0]['responseDropped'] = [True, False]
        old = api.loss_api.audit_bidirectional_exchange_loss_bytes(*old_args(flow, loss))
        args = old_args(flow, loss); selected = args[3][0][1][0]
        byte_member = selected in [row[1][0] for row, dropped in zip(args[3], args[4]) if not dropped]
        self.assertTrue(old['valid']); self.assertTrue(byte_member)
        out = checked(flow, loss, 'identical-selected-response-dropped-index-alias', extra=dict(originalPhaseLossAudit=old, selectedBytesInDeliveredMultiset=byte_member))
        self.assertIn('selected response event index', out['errors'][0])

    def test_reordered_response_send_bits_follow_egress_not_arrivals(self):
        for reject in (False, True):
            flow, loss = sample(reject, copies=2, reordered=True)
            loss['phases'][0]['responseDropped'] = [True, False]
            out = checked(flow, loss, 'reordered-selected-response-delivered-'+str(reject), True)
            rows = out['phaseEventJoins'][0]['responseEventRows']
            self.assertEqual([1, 0], [r['sourceArrivalIndex'] for r in rows]); self.assertEqual([True, False], [r['dropped'] for r in rows])
            self.assertEqual(1, out['phaseEventJoins'][0]['selectedResponseEgressIndex'])
            bad = copy.deepcopy(loss); bad['phases'][0]['responseDropped'].reverse()
            checked(flow, bad, 'reordered-selected-response-lost-'+str(reject))

    def test_bound_failure_is_valid_observation_not_future_guarantee(self):
        for direction in ('request', 'response'):
            flow, loss = sample(copies=4 if direction == 'response' else 1, dropped_prefix=3 if direction == 'request' else 0)
            if direction == 'response':
                flow['phases'][0]['selectedArrivalIndex'] = 3
                loss['negotiationFlowSha256'] = api.sha(encode(flow)); loss['phases'][0]['responseDropped'] = [True, True, True, False]
            out = checked(flow, loss, 'bound-exceeded-'+direction, True)
            self.assertFalse(out[direction+'LossBoundsHeldInGivenTrace'])
            scope = out['originalPhaseLossAudits'][0][direction+'Scope']
            self.assertEqual(3, scope['phaseDirectionMaxConsecutiveLoss'])

    def test_flow_arrival_duplication_is_not_loss_profile_approval(self):
        flow, loss = sample(copies=2); phase = fixture.get_flow(flow, 0)
        phase['initiatorEgress'].pop(); phase['arrivalResponseMappings'][1]['sourceEgressIndex'] = 0
        fixture.set_flow(flow, 0, phase); loss['negotiationFlowSha256'] = api.sha(encode(flow)); loss['phases'][0]['requestDropped'] = [False]
        structural = api.flow_api.audit_negotiation_flow_bytes(PLAN, encode(flow), api.PLAN_PIN, api.sha(encode(flow)))
        self.assertTrue(structural['negotiationFlowAuditValid'])
        checked(flow, loss, 'duplicate-arrival-outside-old-loss-profile', extra=dict(originalStructuralAudit=structural))

    def test_closed_loss_shape_strict_bits_length_order_and_source_digest(self):
        changes = (
            ('root-extra', lambda v:v.update(approved=True)),
            ('qualified', lambda v:v.update(qualificationStatus='QUALIFIED')),
            ('wrong-version', lambda v:v.update(recordVersion='FROZEN')),
            ('wrong-plan-context', lambda v:v.update(sourcePhasePlanSha256='0'*64)),
            ('wrong-flow-context', lambda v:v.update(negotiationFlowSha256='0'*64)),
            ('phase-count', lambda v:v['phases'].pop()),
            ('phase-order', lambda v:v['phases'].reverse()),
            ('phase-extra', lambda v:v['phases'][0].update(approved=True)),
            ('request-bit-int', lambda v:v['phases'][0].update(requestDropped=[0])),
            ('response-bit-int', lambda v:v['phases'][0].update(responseDropped=[0])),
            ('request-count', lambda v:v['phases'][0].update(requestDropped=[])),
            ('response-count', lambda v:v['phases'][0].update(responseDropped=[])),
            ('request-dropped-with-arrival', lambda v:v['phases'][0].update(requestDropped=[True])))
        for label, mutate in changes:
            flow, loss = sample(); mutate(loss); checked(flow, loss, label)
        for index in (3, 4, 5):
            flow, loss = sample(); checked(flow, loss, 'external-sha-'+str(index), overrides={index:'0'*64})
        for label, raw in (('duplicate-json-key', b'{"phases":[],"phases":[]}'), ('invalid-utf8', b'\xff'), ('nonfinite-json', b'{"x":NaN}')):
            flow, loss = sample(); checked(flow, loss, label, overrides={2:raw, 5:api.sha(raw)})
        flow, loss = sample(); flow['phases'][0]['selectedArrivalIndex'] = 5
        loss['negotiationFlowSha256'] = api.sha(encode(flow)); checked(flow, loss, 'invalid-upstream-flow')

    def test_private_dependency_read_drift_fails_closed(self):
        original = Path.read_bytes
        targets = [api.FLOW_SOURCE, api.flow_api.SCHEMA_SOURCE, api.flow_api.PHASE_SOURCE] + [api.V05/name for name in api.LOSS_PINS]
        for target in targets:
            flow, loss = sample()
            def controlled(path):
                raw = original(path); return raw+b' ' if path.resolve() == target.resolve() else raw
            with patch.object(Path, 'read_bytes', controlled):
                out = checked(flow, loss, 'controlled-read-drift-'+target.name, extra=dict(controlledReadPath=target.relative_to(api.ROOT).as_posix()))
            self.assertIn('pin drift', out['errors'][0])
