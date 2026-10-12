"""Only this new finite timeline composition suite; placeholder signatures and caller times."""
import base64
import copy
import importlib
import unittest
from pathlib import Path
from unittest.mock import patch
import trace_event_time_v1 as api

fixture=importlib.import_module('test_indexed_flow_loss_v1')
if Path(fixture.__file__).resolve()!=api.LOSS_SOURCE.parent/'test_indexed_flow_loss_v1.py' or api.sha(Path(fixture.__file__).read_bytes())!='5aea3af6a17f21b9373ee0de357085f01276c7bb3757db516e4d048935df608d':
    raise ValueError('unexpected preserved indexed-loss fixture')
PLAN,encode,b64=fixture.PLAN,fixture.encode,fixture.b64
RECORDS=[]


def sample(reject=False,copies=1,prefix=0,reordered=False):
    flow,loss=fixture.sample(reject,copies,prefix,reordered)
    plan=api.decode(PLAN);trace_phases=[];timeline_phases=[];start=0
    for ordinal,row in enumerate(flow['phases']):
        phase=fixture.fixture.get_flow(flow,ordinal);request_times=[start+50*i for i in range(copies+prefix)]
        arrivals=[request_times[item['sourceEgressIndex']]+10 for item in phase['arrivalResponseMappings']]
        sends=[arrivals[item['sourceArrivalIndex']]+10 for item in phase['responderEgress']]
        if reordered:
            sends=sorted(sends)
            # A reordered older response waits, whereas the newer response is already generated.
            sends=[max(sends[-1],max(arrivals))+i*5 for i in range(len(sends))]
        receives=[time+10 for time in sends]
        selected_arrival=copies-1;row['selectedArrivalIndex']=selected_arrival
        selected=next(i for i,item in enumerate(phase['responderEgress']) if item['sourceArrivalIndex']==selected_arrival)
        completed=receives[selected]
        req=api.decode(base64.b64decode(phase['arrivalResponseMappings'][selected_arrival]['requestBase64']))
        res=api.decode(base64.b64decode(phase['arrivalResponseMappings'][selected_arrival]['responseBase64']))
        trace_phases.append(dict(phaseId=row['phaseId'],startMs=start,completedAtMs=completed,requestAttemptsSent=len(request_times),
            responseToAttempt=req['messageAttempt'],responseDigest=res['body']['decisionDigest' if ordinal<2 else 'receiptDigest'],
            resultKind='REJECT' if reject else 'OFFER' if ordinal<2 else 'COMMIT_RECEIPT',
            boundDecisionDigest=None if ordinal<2 else req['body']['decisionDigest']))
        timeline_phases.append(dict(phaseId=row['phaseId'],requestSendAtMs=request_times,arrivalAtMs=arrivals,responseSendAtMs=sends,responseReceiveAtMs=receives))
        start=completed+10
    terminal='RESOURCE_REJECTED' if reject else 'RESOURCE_COMMITTED'
    trace=dict(protocol='6G-RDINP',version='0.5-candidate',traceId='SYNTHETIC-INDEXED-TIMELINE',traceStatus='SYNTHETIC_REFERENCE_ONLY',
        planId=plan['planId'],sourcePlanSha256=api.PLAN_PIN,terminal=terminal,terminalAtMs=trace_phases[-1]['completedAtMs']+1,
        phases=trace_phases,resourceEffects=dict(reserveCount=0 if reject else 1,rejectCount=1 if reject else 0,
            commitCount=0 if reject else 1,releaseCount=0,disposition='REJECTED' if reject else 'CONFIRMED'),
        signatureEvidenceValidated=False,hostEvidenceQualified=False)
    loss['negotiationFlowSha256']=api.sha(encode(flow))
    timeline=dict(recordVersion='RDINP-V05-TRACE-EVENT-TIME-V1-CANDIDATE',qualificationStatus=api.Q,
        sourcePhasePlanSha256=api.PLAN_PIN,negotiationFlowSha256=api.sha(encode(flow)),indexedLossRecordSha256=api.sha(encode(loss)),
        traceSha256=api.sha(encode(trace)),timingDomain='SHARED_MONOTONIC_CANDIDATE',clockOriginId='CALLER-SYNTHETIC-t0',phases=timeline_phases)
    return flow,loss,trace,timeline


def inputs(values):
    flow,loss,trace,timeline=copy.deepcopy(values)
    loss['negotiationFlowSha256']=api.sha(encode(flow))
    timeline.update(negotiationFlowSha256=api.sha(encode(flow)),indexedLossRecordSha256=api.sha(encode(loss)),traceSha256=api.sha(encode(trace)))
    raws=[PLAN,*map(encode,(flow,loss,trace,timeline))]
    return raws+[api.sha(raw) for raw in raws]


def checked(values,label,expected=False,extra=None,overrides=None):
    args=inputs(values)
    if overrides:
        for index,value in overrides.items():args[index]=value
    result=api.audit_trace_event_time_bytes(*args)
    RECORDS.append(dict(label=label,supplied=[b64(x) for x in args[:5]],externalSha256=args[5:],result=result,extra={} if extra is None else extra))
    assert result['traceEventTimeAuditValid'] is expected,(label,result['errors'])
    assert all(result[field] is False for field in api.FALSE)
    return result


def old_trace(values):
    args=inputs(values);flow=api.decode(args[1]);pairs=[];histories=[]
    for row in flow['phases']:
        phase=api.decode(api.loss_api.flow_api.flow_bytes(row['flowBase64']))
        mapping=phase['arrivalResponseMappings'][row['selectedArrivalIndex']]
        pairs.append((base64.b64decode(mapping['requestBase64']),base64.b64decode(mapping['responseBase64'])))
        histories.append([base64.b64decode(raw) for raw in phase['initiatorEgress']])
    return api.trace_api.audit_trace_transcript_attempt_histories_bytes(args[0],args[3],pairs,histories)


class TraceEventTimeTests(unittest.TestCase):
    def test_both_branches_join_repeated_actual_sends_prefix_loss_and_reorder(self):
        for reject in (False,True):
            for copies,prefix,reordered in ((1,0,False),(2,2,False),(2,0,True)):
                result=checked(sample(reject,copies,prefix,reordered),'branch-'+str(reject)+'-'+str((copies,prefix,reordered)),True)
                self.assertTrue(result['candidateRequestRetryCadenceHeldInGivenTimeline'])
                if not reordered:self.assertTrue(result['candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline'])
                self.assertTrue(result['originalTraceHistoryAudit']['valid'])
                self.assertEqual(2 if reject else 4,len(result['phaseEventTimeJoins']))

    def test_old_trace_can_pass_but_selected_event_receive_is_detached(self):
        values=sample();values[3]['phases'][0]['responseReceiveAtMs'][0]+=1
        old=old_trace(values);self.assertTrue(old['valid'])
        result=checked(values,'selected-receive-detached-from-completion',extra=dict(originalTraceHistoryAudit=old))
        self.assertIn('differs from traced completion',result['errors'][0])

    def test_causality_send_order_loss_and_time_types(self):
        cases=(('arrival-before-request',lambda v:v[3]['phases'][0]['arrivalAtMs'].__setitem__(1,49)),
            ('response-before-arrival',lambda v:v[3]['phases'][0]['responseSendAtMs'].__setitem__(1,59)),
            ('receive-before-send',lambda v:v[3]['phases'][0]['responseReceiveAtMs'].__setitem__(1,69)),
            ('request-send-order',lambda v:v[3]['phases'][0].update(requestSendAtMs=[50,0])),
            ('response-send-order',lambda v:v[3]['phases'][0].update(responseSendAtMs=[70,20])),
            ('request-after-completion',lambda v:v[3]['phases'][0]['requestSendAtMs'].__setitem__(1,81)),
            ('request-before-phase',lambda v:v[3]['phases'][1]['requestSendAtMs'].__setitem__(0,0)),
            ('receive-missing-for-delivered',lambda v:v[3]['phases'][0]['responseReceiveAtMs'].__setitem__(0,None)),
            ('time-bool',lambda v:v[3]['phases'][0]['arrivalAtMs'].__setitem__(0,True)),
            ('time-negative',lambda v:v[3]['phases'][0]['arrivalAtMs'].__setitem__(0,-1)),
            ('time-float',lambda v:v[3]['phases'][0]['arrivalAtMs'].__setitem__(0,10.0)),
            ('time-unsafe',lambda v:v[3]['phases'][0]['arrivalAtMs'].__setitem__(0,9007199254740992)))
        for label,mutate in cases:
            values=sample(copies=2);mutate(values);checked(values,label)
        values=sample(copies=2);values[1]['phases'][0]['responseDropped'][0]=True
        checked(values,'dropped-response-with-receive')
        values[3]['phases'][0]['responseReceiveAtMs'][0]=None
        checked(values,'dropped-response-null-receive',True)

    def test_observed_assumption_failure_and_late_unselected_response_are_not_hidden(self):
        values=sample();row=values[3]['phases'][-1];traced=values[2]['phases'][-1]
        row['responseReceiveAtMs'][0]=row['requestSendAtMs'][0]+71
        traced['completedAtMs']=row['responseReceiveAtMs'][0];values[2]['terminalAtMs']=traced['completedAtMs']+1
        result=checked(values,'delivered-exchange-C-exceeded',True)
        self.assertFalse(result['candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline'])
        values=sample(copies=2);values[3]['phases'][0]['requestSendAtMs'][1]+=5
        result=checked(values,'request-retry-cadence-differs',True)
        self.assertFalse(result['candidateRequestRetryCadenceHeldInGivenTimeline'])
        values=sample(copies=2);values[3]['phases'][0]['responseReceiveAtMs'][0]=500
        result=checked(values,'late-unselected-delivered-response',True)
        self.assertFalse(result['candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline'])
        self.assertEqual(500,result['phaseEventTimeJoins'][0]['responseEventTimeRows'][0]['receiveAtMs'])
        result=checked(sample(copies=2),'earlier-delivered-response-no-latch-proof',True)
        self.assertEqual([0],result['phaseEventTimeJoins'][0]['earlierDeliveredResponseEgressIndices'])
        self.assertFalse(result['firstEligibleResponseSelectedVerified'])

    def test_trace_count_digest_terminal_deadline_and_phase_boundaries(self):
        cases=(('trace-count-detached',lambda v:v[2]['phases'][0].update(requestAttemptsSent=2)),
            ('trace-digest-detached',lambda v:[row.update(responseDigest='f'*64) for row in v[2]['phases'][:2]]),
            ('trace-phase-deadline-equality',lambda v:v[2]['phases'][-1].update(completedAtMs=v[2]['phases'][-1]['startMs']+480)),
            ('trace-overall-deadline-equality',lambda v:v[2].update(terminalAtMs=2000)),
            ('trace-transition-outside',lambda v:v[2]['phases'][1].update(startMs=41)),
            ('trace-resource-effects-handwritten',lambda v:v[2]['resourceEffects'].update(commitCount=0)))
        for label,mutate in cases:
            values=sample();mutate(values);checked(values,label)

    def test_closed_root_phase_shapes_and_external_digests(self):
        cases=(('root-extra',lambda v:v[3].update(approved=True)),('qualified',lambda v:v[3].update(qualificationStatus='QUALIFIED')),
            ('clock-domain-changed',lambda v:v[3].update(timingDomain='REAL_CLOCK')),
            ('clock-origin-empty',lambda v:v[3].update(clockOriginId='')),('timeline-phase-count',lambda v:v[3]['phases'].pop()),
            ('timeline-phase-order',lambda v:v[3]['phases'].reverse()),('timeline-phase-extra',lambda v:v[3]['phases'][0].update(approved=True)),
            ('timestamp-count',lambda v:v[3]['phases'][0].update(arrivalAtMs=[])))
        for label,mutate in cases:
            values=sample();mutate(values);checked(values,label)
        for index in range(5,10):checked(sample(),'external-sha-'+str(index),overrides={index:'0'*64})
        for label,raw in (('duplicate-json-key',b'{"phases":[],"phases":[]}'),('invalid-utf8',b'\xff'),('nonfinite-json',b'{"x":NaN}')):
            checked(sample(),label,overrides={4:raw,9:api.sha(raw)})
        args=inputs(sample());timeline=api.decode(args[4]);timeline['traceSha256']='0'*64;raw=encode(timeline)
        checked(sample(),'timeline-source-sha-detached',overrides={4:raw,9:api.sha(raw)})

    def test_dependencies_reject_private_read_drift_without_edits(self):
        original=Path.read_bytes
        for target in (api.LOSS_SOURCE,api.TRACE_SOURCE,api.loss_api.V05/'negotiation_terminal_trace.py'):
            def read(path):
                raw=original(path);return raw+b' ' if path.resolve()==target.resolve() else raw
            with patch.object(Path,'read_bytes',read):
                result=checked(sample(),'controlled-read-drift-'+target.name,extra=dict(controlledReadPath=target.relative_to(api.ROOT).as_posix()))
            self.assertIn('pin drift',result['errors'][0])
