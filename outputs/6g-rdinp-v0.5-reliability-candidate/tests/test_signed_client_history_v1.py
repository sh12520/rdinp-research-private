"""Signed selected-prefix joins to every supplied request occurrence; no capture claim."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import signed_client_history_v1 as history_gate
from jcs_integer_profile import canonicalize
from tests import test_signed_client_prefix_v1 as prefix_tests

NODE=prefix_tests.NODE
JWS,COSE=prefix_tests.JWS,prefix_tests.COSE
COMPARE=('historyChecks','suppliedHistoryBindingVerified','suppliedHistoryRequestsSignatureVerified',
    'suppliedHistoryMessageIdsAndNoncesUnique','localPrefixCandidateTerminal','localCandidateTerminalDerived',
    'suppliedRequestOccurrences','distinctSignedRequestsChecked','remoteResourceOutcome','signatureScope')


@unittest.skipUnless(NODE,'Node unavailable; no signed history cross-runtime evidence')
class SignedClientHistoryV1Tests(unittest.TestCase):
    def setUp(self):
        self.source=prefix_tests.SignedClientPrefixV1Tests(methodName='runTest')
        self.source.setUp();self.addCleanup(self.source.doCleanups)

    def vector(self,q=JWS,s=COSE,reject=False):
        args=self.source.vector(q,s,reject)
        return [args[0],args[1],[[p[0]] for p in args[1]],*args[2:]]

    def extra(self,args,index,attempt=2,nonce=None,changes=None):
        message=json.loads(args[1][index][0]);message.update(messageAttempt=attempt,
            messageId='00000000-0000-4000-8000-%012d'%(100+index*20+attempt))
        if changes:message.update(changes)
        return self.source.fixture.sign(message,message['signature']['format'],nonce or 'history-%d-%d'%(index,attempt))

    def select(self,args,index,raw):
        args[1][index][0]=raw
        if args[1][index][1] is not None:
            response=json.loads(args[1][index][1]);response.update(
                responseToAttempt=json.loads(raw)['messageAttempt'],requestPayloadSha256=hashlib.sha256(raw).hexdigest())
            prefix_args=[args[0],args[1],*args[3:]]
            self.source.response(prefix_args,index,response)
        return args

    def checks(self,cases,wants,hook='',node_wants=None):
        payload=[]
        for a in cases:
            payload.append([base64.b64encode(a[0]).decode(),
                [[base64.b64encode(q).decode(),None if s is None else base64.b64encode(s).decode()] for q,s in a[1]],
                [[base64.b64encode(q).decode() for q in h] for h in a[2]],base64.b64encode(a[3]).decode(),*a[4:]])
        module=str(history_gate.ROOT/'signed_client_history_node_v1.js')
        code="const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;process.stdout.write(JSON.stringify(p.map(a=>v.auditSignedClientHistory(Buffer.from(a[0],'base64'),a[1].map(([q,s])=>[Buffer.from(q,'base64'),s===null?null:Buffer.from(s,'base64')]),a[2].map(h=>h.map(q=>Buffer.from(q,'base64'))),Buffer.from(a[3],'base64'),...a.slice(4)))));"%(json.dumps(module),hook)
        process=subprocess.run([NODE,'-e',code],input=json.dumps(payload,ensure_ascii=True).encode(),capture_output=True,timeout=40,cwd=history_gate.ROOT)
        self.assertEqual(0,process.returncode,process.stderr.decode())
        py=[history_gate.audit_signed_client_history_bytes(*args) for args in cases];node=json.loads(process.stdout)
        expected=wants if type(wants) is list else [wants]*len(cases)
        self.assertEqual(expected,[r['valid'] for r in py],[r['errors'] for r in py])
        self.assertEqual(expected if node_wants is None else node_wants,[r['valid'] for r in node],[r['errors'] for r in node])
        for p,n in zip(py,node):
            for name in prefix_tests.FALSE_GATES:self.assertIs(p[name],False,name);self.assertIs(n[name],False,name)
            self.assertEqual('UNKNOWN',p['remoteResourceOutcome']);self.assertEqual('UNKNOWN',n['remoteResourceOutcome'])
            if node_wants is None:
                for name in COMPARE:self.assertEqual(p.get(name),n.get(name),name)
                self.assertEqual(p['prefixAudit'] is None,n['prefixAudit'] is None)
                if p['prefixAudit'] is not None:
                    self.assertEqual(p['prefixAudit']['valid'],n['prefixAudit']['valid'])
                    for name in prefix_tests.COMPARE:self.assertEqual(p['prefixAudit'].get(name),n['prefixAudit'].get(name),name)
            if not p['valid']:
                self.assertIsNone(p['localPrefixCandidateTerminal']);self.assertFalse(p['localCandidateTerminalDerived'])
        return py,node

    def test_all_empty_and_commit_reject_prefixes_in_four_signature_combinations(self):
        cases=[]
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                for reject in (False,True):
                    original=self.vector(q,s,reject)
                    for count in range(len(original[1])+1):
                        args=copy.deepcopy(original);args[1]=args[1][:count];args[2]=args[2][:count];cases.append(args)
        py,_=self.checks(cases,True)
        for r in py:
            self.assertEqual(r['prefixAudit']['candidateTerminal'],r['localPrefixCandidateTerminal'])
            self.assertEqual(bool(r['historyChecks']),r['suppliedHistoryRequestsSignatureVerified'])

    def test_later_selected_attempt_and_nonselected_signed_requests_in_each_phase(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            args=self.vector(q,s)
            for i in range(4):
                args[2][i]+=[self.extra(args,i,2),self.extra(args,i,3)]
                self.select(args,i,args[2][i][-1])
            cases.append(args)
        py,_=self.checks(cases,True)
        for r in py:
            self.assertEqual(12,r['suppliedRequestOccurrences']);self.assertEqual(12,r['distinctSignedRequestsChecked'])
            self.assertEqual([3]*4,[h['selectedAttempt'] for h in r['historyChecks']])

    def test_identical_repeats_consume_occurrence_budget_and_ordered_histories_accept(self):
        cases=[]
        for format in (JWS,COSE):
            args=self.vector(format,format);q1=args[2][0][0];q2=self.extra(args,0)
            args[2][0]=[q1,q1,q2,q2];cases.append(args)
            args=self.vector(format,format);args[2][0]*=9;cases.append(args)
        py,_=self.checks(cases,True)
        self.assertEqual([2,8,2,8],[r['historyChecks'][0]['byteIdenticalRepeatOccurrences'] for r in py])
        self.assertEqual([4,9,4,9],[r['historyChecks'][0]['suppliedRawOccurrences'] for r in py])

    def test_nonselected_format_can_use_another_supplied_key_without_qualifying_rotation(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            args=self.vector(q,s);message=json.loads(self.extra(args,0))
            args[2][0].append(self.source.fixture.sign(message,s));cases.append(args)
        py,_=self.checks(cases,True)
        self.assertTrue(all(not r['keyValidityAndRevocationVerified'] and not r['senderKeyOwnershipAuthenticated'] for r in py))

    def test_pending_selected_request_must_be_last_history_occurrence(self):
        cases=[];wants=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            for count in range(1,5):
                args=self.vector(q,s);args[1]=args[1][:count];args[2]=args[2][:count];args[1][-1][1]=None
                args[2][-1].append(self.extra(args,count-1));cases.append(copy.deepcopy(args));wants.append(False)
                self.select(args,count-1,args[2][-1][-1]);cases.append(args);wants.append(True)
        py,_=self.checks(cases,wants)
        self.assertTrue(all(r['localPrefixCandidateTerminal'] is None for r in py))

    def test_selected_wire_must_exist_exactly_not_merely_signed_jcs_equivalent(self):
        cases=[]
        for format in (JWS,COSE):
            args=self.vector(format,format);args[2][0][0]=json.dumps(json.loads(args[2][0][0]),indent=2,ensure_ascii=True).encode();cases.append(args)
            args=self.vector(format,format);args[2][0]=[self.extra(args,0)];cases.append(args)
        self.checks(cases,False)

    def test_gap_regression_same_attempt_wire_conflicts_and_occurrence_overflow(self):
        cases=[]
        for format in (JWS,COSE):
            original=self.vector(format,format);q1=original[2][0][0];q2=self.extra(original,0);q3=self.extra(original,0,3)
            for seq in ([q1,q3],[q2,q1],[q1,q2,q1],[q1]*10,[q1,json.dumps(json.loads(q1),indent=2).encode()],
                [q1,self.extra(original,0,1)]):
                args=copy.deepcopy(original);args[2][0]=seq;cases.append(args)
            args=copy.deepcopy(original);args[2][0]=[q1,self.extra(original,0,10)];cases.append(args)
        self.checks(cases,False)

    def test_nonselected_bad_signature_or_unknown_key_cannot_hide_behind_good_prefix(self):
        cases=[]
        for format in (JWS,COSE):
            for field,value in (('createdAt','2026-09-24T00:00:01Z'),('signature',None)):
                args=self.vector(format,format);raw=self.extra(args,0);message=json.loads(raw)
                if field=='signature':message['signature']['kid']='unlisted-key'
                else:message[field]=value
                args[2][0].append(canonicalize(message));cases.append(args)
        py,_=self.checks(cases,False)
        self.assertTrue(all(r['prefixAudit']['valid'] and r['prefixAudit']['localCandidateTerminalDerived'] for r in py))

    def test_resigned_nonselected_business_or_identity_drift_rejects_even_good_single_requests(self):
        cases=[]
        for format in (JWS,COSE):
            for field,value in (('intentId','other'),('requestId','other-request'),('operationId','other-operation'),
                ('compositionProfileDigest','b'*64),('negotiationId','other-negotiation'),('phaseId','INTENT_REPLAY')):
                args=self.vector(format,format);args[2][0].append(self.extra(args,0,changes={field:value}));cases.append(args)
            for index in (0,2):
                args=self.vector(format,format);message=json.loads(self.extra(args,index))
                if index==0:message['body']['timingContractDigest']='b'*64
                else:message['body']['fencingToken']+=1
                args[2][index].append(self.source.fixture.sign(message,format));cases.append(args)
        self.checks(cases,False)

    def test_nonselected_cross_phase_and_response_identity_reuse_rejected(self):
        cases=[]
        for format in (JWS,COSE):
            for response in (False,True):
                for field in ('messageId','nonce'):
                    args=self.vector(format,format);other=json.loads(args[1][1][1 if response else 0]);message=json.loads(self.extra(args,0))
                    if field=='nonce':raw=self.source.fixture.sign(message,format,other['signature']['nonce'])
                    else:message[field]=other[field];raw=self.source.fixture.sign(message,format)
                    args[2][0].append(raw);cases.append(args)
            for field in ('messageId','nonce'):
                args=self.vector(format,format);message=json.loads(self.extra(args,0));first=json.loads(args[2][0][0])
                if field=='nonce':raw=self.source.fixture.sign(message,format,first['signature']['nonce'])
                else:message[field]=first[field];raw=self.source.fixture.sign(message,format)
                args[2][0].append(raw);cases.append(args)
        self.checks(cases,False)

    def test_history_count_empty_phase_and_phase_swap_fail_closed(self):
        cases=[]
        for mode in ('missing','extra','empty','swap','only-selected-later'):
            args=self.vector()
            if mode=='missing':args[2].pop()
            elif mode=='extra':args[2].append([args[1][0][0]])
            elif mode=='empty':args[2][0]=[]
            elif mode=='swap':args[2][0],args[2][1]=args[2][1],args[2][0]
            else:
                raw=self.extra(args,0);self.select(args,0,raw);args[2][0]=[raw]
            cases.append(args)
        self.checks(cases,False)

    def test_recovery_candidates_remain_recovery_after_history_join(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            for index in (1,2,3):
                args=self.vector(q,s);args[1]=args[1][:index+1];args[2]=args[2][:index+1]
                response=json.loads(args[1][index][1])
                if index==1:response['body']['reservationId']='conflicting-offer'
                elif index==2:
                    request=json.loads(args[1][index][0])
                    response['body']=dict(request['body'],status='COMMIT_NOT_APPLIED',reason='RESERVATION_EXPIRED',
                        commitApplied=False,receiptDigest='0'*64)
                else:response['body']['currentResourceEpoch']+=1
                self.source.response([args[0],args[1],*args[3:]],index,response);cases.append(args)
        py,_=self.checks(cases,True)
        self.assertTrue(all(r['localPrefixCandidateTerminal']=='RECOVERY_REQUIRED' and not r['localCandidateTerminalDerived'] for r in py))

    def test_supplied_empty_prefix_still_checks_plan_roster_and_shape(self):
        cases=[]
        args=self.vector();args[1]=[];args[2]=[];cases.append(copy.deepcopy(args))
        args[0]=b'{}';cases.append(copy.deepcopy(args))
        args=self.vector();args[1]=[];args[2]=[];args[3]=canonicalize(dict(json.loads(args[3]),approved=True));cases.append(args)
        args=self.vector();args[1]=[];cases.append(args)
        self.checks(cases,[True,False,False,False])

    def test_dependency_pins_fail_closed_without_modifying_originals(self):
        args=self.vector();args[1]=args[1][:1];args[2]=args[2][:1]
        original_read=Path.read_bytes
        for name in history_gate.PINS:
            target=history_gate.ROOT/name
            def read(path):
                value=original_read(path);return value+b' ' if path==target else value
            with patch.object(Path,'read_bytes',read):self.assertFalse(history_gate.audit_signed_client_history_bytes(*args)['valid'],name)
        module=str(history_gate.ROOT/'signed_client_history_node_v1.js')
        pins=json.loads(subprocess.check_output([NODE,'-e',"process.stdout.write(JSON.stringify(require(%s).PINS))"%json.dumps(module)]))
        for name in pins:
            hook="const orig=fs.readFileSync;fs.readFileSync=function(file,...a){const v=orig(file,...a);return String(file).replaceAll('\\\\','/').endsWith(%s)?Buffer.concat([v,Buffer.from(' ')]):v;}"%json.dumps('/'+name)
            self.checks([args],True,hook=hook,node_wants=[False])

    def test_input_type_and_tool_caps_do_not_authorize_bad_history(self):
        args=self.vector();args[1]=args[1][:1];args[2]=args[2][:1]
        bad=(None,'not histories',{},[None],['not history'],[[None]],[[bytearray(b'{}')]],[[1]],
            [[b'{}']*290],[[b'x'*(2*1024*1024+1)]],[[b'x'*(2*1024*1024)]*9])
        for value in bad:
            changed=copy.deepcopy(args);changed[2]=value
            result=history_gate.audit_signed_client_history_bytes(*changed)
            self.assertFalse(result['valid']);self.assertIsNone(result['localPrefixCandidateTerminal'])
        module=str(history_gate.ROOT/'signed_client_history_node_v1.js')
        code="const v=require(%s).auditSignedClientHistory,out=[];for(const h of [null,'not histories',{},[null],['not history'],[[null]],[[new Uint8Array([1])]],[[1]],[[...Array(290)].map(()=>Buffer.from('{}'))],[[Buffer.alloc(2*1024*1024+1)]],[[...Array(9)].map(()=>Buffer.alloc(2*1024*1024))]])out.push(v(Buffer.from('{}'),[],h,Buffer.from('{}'),'n','c','s').valid);process.stdout.write(JSON.stringify(out));"%json.dumps(module)
        self.assertEqual([False]*11,json.loads(subprocess.check_output([NODE,'-e',code],timeout=30)))


if __name__=='__main__':unittest.main()
