"""Finite local caller-stream joins; no real messages, signatures, capture or resources."""
import base64
import copy
import importlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import phase_flow_link_v1 as link

fixture=importlib.import_module('tests.test_negotiation_message_pair')
if Path(fixture.__file__).resolve()!=(link.V05/'tests/test_negotiation_message_pair.py').resolve():
    raise ValueError('unexpected original fixture origin')
RECORDS=[]


def b64(raw):return base64.b64encode(raw).decode()


def flow(kind='INTENT_REQUEST',phase='INTENT_INITIAL',duplicates=2):
    request,response=fixture.pair(kind,phase)
    return dict(recordVersion='RDINP-V05-PHASE-FLOW-V1-CANDIDATE',qualificationStatus=link.Q,
        sourcePhasePlanSha256=link.PLAN_PIN,initiatorEgress=[b64(request)],
        arrivalResponseMappings=[dict(sourceEgressIndex=0,requestBase64=b64(request),responseBase64=b64(response)) for _ in range(duplicates)],
        responderEgress=[dict(sourceArrivalIndex=i,responseBase64=b64(response)) for i in range(duplicates)])


def checked(value,label):
    raw=json.dumps(value,sort_keys=True,separators=(',',':')).encode()
    result=link.audit_phase_flow_bytes(fixture.PLAN_RAW,raw,link.PLAN_PIN,link.sha(raw))
    RECORDS.append(dict(label=label,flowBase64=b64(raw),flowSha256=link.sha(raw),result=result))
    return result


class PhaseFlowLinkV1Tests(unittest.TestCase):
    def test_four_phase_shapes_and_identical_repeated_arrivals_have_distinct_egress(self):
        for kind,phase in (('INTENT_REQUEST','INTENT_INITIAL'),('INTENT_REQUEST','INTENT_REPLAY'),
            ('COMMIT_REQUEST','COMMIT_INITIAL'),('COMMIT_REQUEST','COMMIT_REPLAY')):
            result=checked(flow(kind,phase),phase)
            self.assertTrue(result['flowAuditValid'],result['errors'])
            self.assertEqual((1,2,2,3),(result['requestEgressCount'],result['suppliedArrivalCount'],result['responseEgressCount'],result['suppliedEndpointDatagrams']))
            self.assertEqual([0,1],[r['sourceArrivalIndex'] for r in result['responseEgressWireRows']])

    def test_original_same_phase_mapping_is_not_single_operation_evidence(self):
        request,response=fixture.pair('INTENT_REQUEST','INTENT_INITIAL')
        other_request=json.loads(request);other_response=json.loads(response)
        for key in ('negotiationId','intentId','requestId','operationId'):
            other_request[key]+='-other';other_response[key]+='-other'
        q=fixture.encode(other_request);other_response['requestPayloadSha256']=link.sha(q)
        other_response['body']['decisionDigest']=link.message.compute_response_digest(other_response)
        r=fixture.encode(other_response)
        old=link.message.audit_arrival_response_mapping_bytes(fixture.PLAN_RAW,[(request,[response]),(q,[r])])
        self.assertTrue(old['valid'],old['errors'])
        value=flow();value['arrivalResponseMappings'][1].update(requestBase64=b64(q),responseBase64=b64(r))
        value['responderEgress'][1]['responseBase64']=b64(r)
        out=checked(value,'mixed-operation-original-mapping-accepts')
        RECORDS[-1]['originalArrivalMappingAudit']=old
        self.assertFalse(out['flowAuditValid'])
        self.assertIn('indexed initiator egress',out['errors'][0])

    def test_missing_reused_or_unassociated_response_egress_rejected(self):
        for label,change in (
            ('missing-response-egress',lambda x:x['responderEgress'].pop()),
            ('response-index-reused',lambda x:x['responderEgress'][1].update(sourceArrivalIndex=0)),
            ('response-index-bool',lambda x:x['responderEgress'][1].update(sourceArrivalIndex=True)),
            ('response-index-outside',lambda x:x['responderEgress'][1].update(sourceArrivalIndex=2)),
            ('extra-response-egress',lambda x:x['responderEgress'].append(copy.deepcopy(x['responderEgress'][0])))):
            value=flow();change(value);self.assertFalse(checked(value,label)['flowAuditValid'])

    def test_wire_layout_is_distinct_even_when_pair_jcs_binding_passes(self):
        value=flow();response=base64.b64decode(value['responderEgress'][0]['responseBase64'])
        pretty=json.dumps(json.loads(response),indent=2).encode()
        request=base64.b64decode(value['initiatorEgress'][0])
        self.assertTrue(link.message.audit_pair_bytes(fixture.PLAN_RAW,request,pretty)['valid'])
        value['responderEgress'][0]['responseBase64']=b64(pretty)
        self.assertFalse(checked(value,'response-wire-layout-not-joined')['flowAuditValid'])
        value=flow();request=base64.b64decode(value['initiatorEgress'][0])
        value['arrivalResponseMappings'][0]['requestBase64']=b64(json.dumps(json.loads(request),indent=2).encode())
        self.assertFalse(checked(value,'request-wire-layout-not-joined')['flowAuditValid'])

    def test_duplicate_requests_and_arrivals_count_toward_existing_budget(self):
        value=flow(duplicates=9);result=checked(value,'nine-arrivals-one-supplied-request')
        self.assertTrue(result['flowAuditValid'])
        self.assertEqual(10,result['suppliedEndpointDatagrams'])
        self.assertFalse(checked(flow(duplicates=10),'ten-arrivals-over-existing-cap')['flowAuditValid'])
        value=flow(duplicates=1);value['initiatorEgress']*=10
        self.assertFalse(checked(value,'ten-actual-request-entries-same-attempt')['flowAuditValid'])

    def test_multiple_attempts_distinct_egress_links_not_only_attempt_numbers(self):
        value=flow(duplicates=1);request=base64.b64decode(value['initiatorEgress'][0]);q=fixture.next_attempt(request,2)
        response=json.loads(base64.b64decode(value['responderEgress'][0]['responseBase64']))
        response.update(responseToAttempt=2,requestPayloadSha256=link.sha(q))
        response['messageId']='00000000-0000-4000-8000-000000000020'
        response['signature']['nonce']='synthetic-response-2'
        r=fixture.encode(response)
        value['initiatorEgress'].append(b64(q));value['arrivalResponseMappings'].append(dict(sourceEgressIndex=1,requestBase64=b64(q),responseBase64=b64(r)))
        value['responderEgress'].append(dict(sourceArrivalIndex=1,responseBase64=b64(r)))
        result=checked(value,'two-attempt-exact-indexed-flow')
        self.assertTrue(result['flowAuditValid'],result['errors'])
        self.assertEqual(2,result['distinctAttempts'])
        value['arrivalResponseMappings'][1]['sourceEgressIndex']=0
        self.assertFalse(checked(value,'right-attempt-wrong-actual-egress')['flowAuditValid'])

    def test_closed_streams_context_and_encoding_fail_closed(self):
        for field,value in (('approved',True),('sourcePhasePlanSha256','0'*64),('qualificationStatus','QUALIFIED'),
            ('initiatorEgress',[]),('arrivalResponseMappings',[]),('responderEgress',[]),('initiatorEgress',['%%%'])):
            item=flow();item[field]=value;self.assertFalse(checked(item,'malformed-'+field)['flowAuditValid'])
        value=flow();value['arrivalResponseMappings'][0]['sourceEgressIndex']=False
        self.assertFalse(checked(value,'arrival-index-bool')['flowAuditValid'])
        value=flow();value['responderEgress'][0]['unexpected']=1
        self.assertFalse(checked(value,'unknown-egress-field')['flowAuditValid'])

    def test_external_digests_exact_bytes_and_source_generation_required(self):
        raw=json.dumps(flow()).encode()
        for index,value in ((0,bytearray(fixture.PLAN_RAW)),(1,raw+b' '),(2,True),(3,None)):
            args=[fixture.PLAN_RAW,raw,link.PLAN_PIN,link.sha(raw)];args[index]=value
            self.assertFalse(link.audit_phase_flow_bytes(*args)['flowAuditValid'])
        plan=fixture.PLAN_RAW+b' '
        self.assertFalse(link.audit_phase_flow_bytes(plan,raw,link.sha(plan),link.sha(raw))['flowAuditValid'])
        for value in (b'\xff',b'[]',b'{"a":1,"a":2}',b'{"a":NaN}'):
            self.assertFalse(link.audit_phase_flow_bytes(fixture.PLAN_RAW,value,link.PLAN_PIN,link.sha(value))['flowAuditValid'])

    def test_positive_supplied_flow_never_qualifies_capture_signature_or_timing(self):
        result=checked(flow(),'positive-all-qualification-false')
        self.assertTrue(result['flowAuditValid'])
        for field in link.FALSE:self.assertIs(result[field],False)

    def test_preserved_schema_and_auditor_dependency_drift_rejected_without_edits(self):
        original=Path.read_bytes
        for name in link.DEPENDENCIES:
            target=(link.V05/name).resolve()
            def controlled(path):
                raw=original(path)
                return raw+b' ' if path.resolve()==target else raw
            with patch.object(Path,'read_bytes',controlled):
                result=checked(flow(),'synthetic-dependency-byte-drift-'+name)
                self.assertFalse(result['flowAuditValid'])
                self.assertIn('dependency pin drift',result['errors'][0])


if __name__=='__main__':unittest.main()
