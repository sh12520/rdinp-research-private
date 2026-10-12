"""All supplied arrivals/replies, not real delivery, loss or resource proof."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import signed_client_exchanges_v1 as exchanges
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from tests import test_signed_client_history_v1 as history_tests
from tests import test_signed_client_prefix_v1 as prefix_tests

NODE=history_tests.NODE
JWS,COSE=history_tests.JWS,history_tests.COSE
COMPARE=('exchangeChecks','suppliedArrivalResponseMappingVerified','suppliedArrivalPairSignaturesVerified',
    'suppliedResponseDecisionsConsistentWithinPhase','suppliedSelectedPairsLocated','localPrefixCandidateTerminal',
    'localCandidateTerminalDerived','suppliedRequestOccurrences','suppliedArrivalOccurrences','suppliedResponseOccurrences',
    'suppliedMessageOccurrences','distinctSignedResponseWiresChecked','remoteResourceOutcome','signatureScope')


@unittest.skipUnless(NODE,'Node unavailable; no signed exchange cross-runtime evidence')
class SignedClientExchangesV1Tests(unittest.TestCase):
    def setUp(self):
        self.source=history_tests.SignedClientHistoryV1Tests(methodName='runTest')
        self.source.setUp();self.addCleanup(self.source.doCleanups)
        self.fixture=self.source.source.fixture;self.reply_number=0

    def vector(self,q=JWS,s=COSE,reject=False):
        a=self.source.vector(q,s,reject)
        return [a[0],a[1],a[2],[[[p[0],[p[1]]]] for p in a[1]],*a[3:]]

    def extra(self,args,index,attempt=2):
        return self.source.extra([args[0],args[1],args[2],*args[4:]],index,attempt)

    def reply(self,args,index,request_raw,format=None,nonce=None,changes=None):
        raw=args[1][index][1] or args[3][index][0][1][0]
        response=json.loads(raw);self.reply_number+=1
        response.update(responseToAttempt=json.loads(request_raw)['messageAttempt'],
            requestPayloadSha256=hashlib.sha256(request_raw).hexdigest(),
            messageId='00000000-0000-4000-8000-%012d'%(1000+self.reply_number))
        if changes:response.update(changes)
        digest_field='decisionDigest' if response['messageType']=='INTENT_DECISION' else 'receiptDigest'
        response['body'][digest_field]=compute_response_digest(response)
        return self.fixture.sign(response,format or response['signature']['format'],nonce or 'arrival-response-%d'%self.reply_number)

    def checks(self,cases,wants,hook='',node_wants=None):
        payload=[]
        for a in cases:
            b64=lambda raw:base64.b64encode(raw).decode()
            payload.append([b64(a[0]),[[b64(q),None if s is None else b64(s)] for q,s in a[1]],
                [[b64(q) for q in h] for h in a[2]],[[[b64(q),[b64(s) for s in replies]] for q,replies in p] for p in a[3]],
                b64(a[4]),*a[5:]])
        module=str(exchanges.ROOT/'signed_client_exchanges_node_v1.js')
        code="const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;process.stdout.write(JSON.stringify(p.map(a=>v.auditSignedClientExchanges(Buffer.from(a[0],'base64'),a[1].map(([q,s])=>[Buffer.from(q,'base64'),s===null?null:Buffer.from(s,'base64')]),a[2].map(h=>h.map(q=>Buffer.from(q,'base64'))),a[3].map(h=>h.map(([q,s])=>[Buffer.from(q,'base64'),s.map(r=>Buffer.from(r,'base64'))])),Buffer.from(a[4],'base64'),...a.slice(5)))));"%(json.dumps(module),hook)
        process=subprocess.run([NODE,'-e',code],input=json.dumps(payload,ensure_ascii=True).encode(),capture_output=True,timeout=60,cwd=exchanges.ROOT)
        self.assertEqual(0,process.returncode,process.stderr.decode())
        py=[exchanges.audit_signed_client_exchanges_bytes(*a) for a in cases];node=json.loads(process.stdout)
        expected=wants if type(wants) is list else [wants]*len(cases)
        self.assertEqual(expected,[r['valid'] for r in py],[r['errors'] for r in py])
        self.assertEqual(expected if node_wants is None else node_wants,[r['valid'] for r in node],[r['errors'] for r in node])
        for p,n in zip(py,node):
            for name in (*prefix_tests.FALSE_GATES,'responseEgressVerified'):
                self.assertIs(p[name],False,name);self.assertIs(n[name],False,name)
            self.assertEqual('UNKNOWN',p['remoteResourceOutcome']);self.assertEqual('UNKNOWN',n['remoteResourceOutcome'])
            if node_wants is None:
                for name in COMPARE:self.assertEqual(p.get(name),n.get(name),name)
                self.assertEqual(p['historyAudit'] is None,n['historyAudit'] is None)
                if p['historyAudit'] is not None:
                    self.assertEqual(p['historyAudit']['valid'],n['historyAudit']['valid'])
                    for name in history_tests.COMPARE:self.assertEqual(p['historyAudit'].get(name),n['historyAudit'].get(name),name)
                    if p['historyAudit']['prefixAudit'] is not None:
                        for name in prefix_tests.COMPARE:self.assertEqual(p['historyAudit']['prefixAudit'].get(name),n['historyAudit']['prefixAudit'].get(name),name)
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
                        args=copy.deepcopy(original)
                        for index in (1,2,3):args[index]=args[index][:count]
                        cases.append(args)
        py,_=self.checks(cases,True)
        for r in py:
            self.assertEqual(2*r['suppliedRequestOccurrences'],r['suppliedMessageOccurrences'])
            self.assertEqual(bool(r['exchangeChecks']),r['suppliedArrivalPairSignaturesVerified'])

    def test_nonselected_retries_and_arrival_reordering_and_unmapped_requests(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            args=self.vector(q,s)
            for i in range(4):
                raw=self.extra(args,i);args[2][i].append(raw);args[3][i].append([raw,[self.reply(args,i,raw)]])
                args[3][i].reverse()
            cases.append(copy.deepcopy(args))
            for phase in args[3]:phase.pop(0)
            cases.append(args)
        py,_=self.checks(cases,True)
        self.assertEqual([16,12,16,12],[r['suppliedMessageOccurrences'] for r in py])
        self.assertEqual([0,4,0,4],[sum(h['unmappedSuppliedRequestOccurrences'] for h in r['exchangeChecks']) for r in py])

    def test_repeated_request_arrivals_and_identical_or_fresh_responses_are_counted(self):
        cases=[]
        for format in (JWS,COSE):
            original=self.vector(format,format);q,s=original[1][0]
            args=copy.deepcopy(original);args[2][0].append(q);args[3][0].append([q,[s]]);cases.append(args)
            args=copy.deepcopy(original);args[2][0].append(q);args[3][0].append([q,[self.reply(args,0,q)]]);cases.append(args)
            args=copy.deepcopy(original);args[2][0]*=9;args[3][0]*=9;cases.append(args)
        py,_=self.checks(cases,True)
        self.assertEqual([5,5,12]*2,[r['suppliedResponseOccurrences'] for r in py])
        self.assertEqual([4,5,4]*2,[r['distinctSignedResponseWiresChecked'] for r in py])

    def test_one_response_per_occurrence_not_zero_or_deduplicated_two(self):
        cases=[]
        for format in (JWS,COSE):
            for count in (0,2):
                args=self.vector(format,format);args[3][0][0][1]*=count;cases.append(args)
        self.checks(cases,False)

    def test_arrivals_cannot_exceed_exact_request_occurrence_multiplicity(self):
        cases=[]
        for format in (JWS,COSE):
            original=self.vector(format,format)
            args=copy.deepcopy(original);args[3][0]*=2;cases.append(args)
            args=copy.deepcopy(original);raw=self.extra(args,0);args[3][0].append([raw,[self.reply(args,0,raw)]]);cases.append(args)
            args=copy.deepcopy(original);q,s=args[1][0];args[3][0][0][0]=json.dumps(json.loads(q),indent=2).encode();cases.append(args)
            args=copy.deepcopy(original);args[2][0]*=9;args[3][0]*=10;cases.append(args)
        self.checks(cases,False)

    def test_completed_selected_pair_requires_exact_response_wire_not_jcs_alias(self):
        cases=[]
        for format in (JWS,COSE):
            original=self.vector(format,format)
            for i in range(4):
                args=copy.deepcopy(original);args[3][i]=[];cases.append(args)
            args=copy.deepcopy(original);s=args[3][0][0][1][0];args[3][0][0][1][0]=json.dumps(json.loads(s),indent=2).encode();cases.append(args)
        self.checks(cases,False)

    def test_nonselected_reply_signature_key_request_link_or_phase_failure_blocks_candidate(self):
        cases=[]
        for format in (JWS,COSE):
            for mode in ('signature','unknown-key','request-hash','attempt','phase'):
                args=self.vector(format,format);raw=self.extra(args,0);args[2][0].append(raw)
                response=json.loads(self.reply(args,0,raw))
                if mode=='signature':response['createdAt']='2026-09-24T00:00:01Z'
                elif mode=='unknown-key':response['signature']['kid']='unknown-key'
                elif mode=='request-hash':response['requestPayloadSha256']='b'*64
                elif mode=='attempt':response['responseToAttempt']=1
                else:response['phaseId']='INTENT_REPLAY'
                if mode in ('signature','unknown-key'):signed=canonicalize(response)
                else:signed=self.fixture.sign(response,format)
                args[3][0].append([raw,[signed]]);cases.append(args)
        py,_=self.checks(cases,False)
        self.assertTrue(all(r['historyAudit']['valid'] and r['historyAudit']['localCandidateTerminalDerived'] for r in py))

    def test_validly_signed_nonselected_authoritative_body_drift_also_fails(self):
        cases=[]
        for format in (JWS,COSE):
            for index in range(4):
                args=self.vector(format,format);raw=self.extra(args,index);args[2][index].append(raw)
                body=copy.deepcopy(json.loads(args[1][index][1])['body'])
                if index<2:body['reservationId']='different-offer'
                else:body['currentResourceEpoch']+=1
                args[3][index].append([raw,[self.reply(args,index,raw,changes={'body':body})]]);cases.append(args)
            args=self.vector(format,format,True);raw=self.extra(args,0);args[2][0].append(raw)
            body=copy.deepcopy(json.loads(args[1][0][1])['body']);body['reason']='RESOURCE_EPOCH_CHANGED'
            args[3][0].append([raw,[self.reply(args,0,raw,changes={'body':body})]]);cases.append(args)
        self.checks(cases,False)

    def test_response_ids_and_nonces_cannot_alias_another_wire_or_request_direction(self):
        cases=[]
        for format in (JWS,COSE):
            for response in (False,True):
                for field in ('messageId','nonce'):
                    args=self.vector(format,format);raw=self.extra(args,0);args[2][0].append(raw)
                    other=json.loads(args[1][1][1 if response else 0]);reply=json.loads(self.reply(args,0,raw))
                    if field=='messageId':reply[field]=other[field]
                    nonce=other['signature']['nonce'] if field=='nonce' else reply['signature']['nonce']
                    args[3][0].append([raw,[self.fixture.sign(reply,format,nonce)]]);cases.append(args)
        self.checks(cases,False)

    def test_pending_client_phase_stays_waiting_even_with_server_statement_or_no_arrival(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            for count in range(1,5):
                args=self.vector(q,s)
                for index in (1,2,3):args[index]=args[index][:count]
                args[1][-1][1]=None;cases.append(copy.deepcopy(args));args[3][-1]=[];cases.append(args)
        py,_=self.checks(cases,True)
        self.assertTrue(all(r['localPrefixCandidateTerminal'] is None and not r['localCandidateTerminalDerived'] for r in py))
        self.assertTrue(all(r['historyAudit']['prefixAudit']['pendingRequests']==1 for r in py))

    def test_cross_phase_recovery_and_pending_nonapplication_are_not_published_terminals(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            for index,pending in ((1,False),(2,False),(2,True)):
                args=self.vector(q,s)
                for n in (1,2,3):args[n]=args[n][:index+1]
                body=copy.deepcopy(json.loads(args[1][index][1])['body'])
                if index==1:body['reservationId']='conflict'
                else:body=dict(json.loads(args[1][index][0])['body'],status='COMMIT_NOT_APPLIED',
                    reason='RESERVATION_EXPIRED',commitApplied=False,receiptDigest='0'*64)
                raw=self.reply(args,index,args[1][index][0],changes={'body':body})
                args[1][index][1]=None if pending else raw;args[3][index][0][1]=[raw];cases.append(args)
        py,_=self.checks(cases,True)
        self.assertEqual(['RECOVERY_REQUIRED','RECOVERY_REQUIRED',None]*2,[r['localPrefixCandidateTerminal'] for r in py])
        self.assertTrue(all(not r['localCandidateTerminalDerived'] for r in py))

    def test_arrival_shape_phase_count_and_empty_prefix_cannot_bypass_parent_contract(self):
        cases=[]
        original=self.vector()
        args=copy.deepcopy(original);args[3].pop();cases.append(args)
        args=copy.deepcopy(original);args[3].append(args[3][0]);cases.append(args)
        args=copy.deepcopy(original);args[3][0],args[3][1]=args[3][1],args[3][0];cases.append(args)
        args=copy.deepcopy(original)
        for n in (1,2,3):args[n]=[]
        args[0]=b'{}';cases.append(args)
        args=copy.deepcopy(original)
        for n in (1,2,3):args[n]=[]
        args[4]=canonicalize(dict(json.loads(args[4]),approved=True));cases.append(args)
        for format in (JWS,COSE):
            args=self.vector(format,format);request=json.loads(self.extra(args,0))
            request['createdAt']='2026-09-24T00:00:01Z';args[2][0].append(canonicalize(request));cases.append(args)
        self.checks(cases,False)

    def test_other_known_signature_format_is_checked_without_authorizing_rotation(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            args=self.vector(q,s);raw=self.extra(args,0);args[2][0].append(raw)
            args[3][0].append([raw,[self.reply(args,0,raw,format=q)]]);cases.append(args)
        self.checks(cases,True)

    def test_dependency_pins_fail_closed_without_touching_historical_bytes(self):
        args=self.vector()
        for n in (1,2,3):args[n]=args[n][:1]
        original_read=Path.read_bytes
        for name in exchanges.PINS:
            target=exchanges.ROOT/name
            def read(path):
                value=original_read(path);return value+b' ' if path==target else value
            with patch.object(Path,'read_bytes',read):self.assertFalse(exchanges.audit_signed_client_exchanges_bytes(*args)['valid'],name)
        module=str(exchanges.ROOT/'signed_client_exchanges_node_v1.js')
        pins=json.loads(subprocess.check_output([NODE,'-e',"process.stdout.write(JSON.stringify(require(%s).PINS))"%json.dumps(module)]))
        for name in pins:
            hook="const orig=fs.readFileSync;fs.readFileSync=function(file,...a){const v=orig(file,...a);return String(file).replaceAll('\\\\','/').endsWith(%s)?Buffer.concat([v,Buffer.from(' ')]):v;}"%json.dumps('/'+name)
            self.checks([args],True,hook=hook,node_wants=[False])

    def test_native_input_types_and_exchange_tool_caps_fail_closed(self):
        args=self.vector();q,s=args[1][0]
        bad=(None,'not arrivals',{},[None],['not phase'],[[None]],[[[]]],[[[q]]],[[[q,[]]]],[[[q,[s,s]]]],
            [[[None,[s]]]],[[[q,[None]]]],[[[bytearray(q),[s]]]],[[[q,[bytearray(s)]]]],
            [[[q,[s]]]*290],[[[b'x'*(2*1024*1024+1),[s]]]],
            [[[b'x'*(2*1024*1024),[b'x'*(2*1024*1024)]]]*9])
        for value in bad:
            changed=copy.deepcopy(args);changed[3]=value
            result=exchanges.audit_signed_client_exchanges_bytes(*changed)
            self.assertFalse(result['valid']);self.assertIsNone(result['historyAudit'])
        b64=lambda raw:base64.b64encode(raw).decode()
        payload=[b64(args[0]),[[b64(q),b64(s)] for q,s in args[1]],[[b64(q) for q in h] for h in args[2]],b64(args[4]),*args[5:]]
        module=str(exchanges.ROOT/'signed_client_exchanges_node_v1.js')
        code="const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s).auditSignedClientExchanges,a=[Buffer.from(p[0],'base64'),p[1].map(([q,s])=>[Buffer.from(q,'base64'),Buffer.from(s,'base64')]),p[2].map(h=>h.map(q=>Buffer.from(q,'base64'))),null,Buffer.from(p[3],'base64'),...p.slice(4)],[q,s]=a[1][0],out=[];for(const h of [null,'not arrivals',{},[null],['not phase'],[[null]],[[[]]],[[[q]]],[[[q,[]]]],[[[q,[s,s]]]],[[[null,[s]]]],[[[q,[null]]]],[[[new Uint8Array(q),[s]]]],[[[q,[new Uint8Array(s)]]]],[[...Array(290)].map(()=>[q,[s]])],[[[Buffer.alloc(2*1024*1024+1),[s]]]],[[...Array(9)].map(()=>[Buffer.alloc(2*1024*1024),[Buffer.alloc(2*1024*1024)]])]]){a[3]=h;const r=v(...a);out.push([r.valid,r.historyAudit]);}process.stdout.write(JSON.stringify(out));"%json.dumps(module)
        self.assertEqual([[False,None]]*17,json.loads(subprocess.check_output([NODE,'-e',code],input=json.dumps(payload).encode(),timeout=40)))


if __name__=='__main__':unittest.main()
