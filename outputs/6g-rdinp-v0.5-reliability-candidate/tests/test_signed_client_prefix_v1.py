"""Selected signed-prefix transitions, not a live client's time/send history."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

import signed_client_prefix_v1 as client
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from tests import test_signed_local_evidence_bundle_v1 as fixtures
from tests.test_negotiation_message_pair import PLAN_RAW

NODE=shutil.which('node')
JWS,COSE=fixtures.FORMATS
FALSE_GATES=('trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
    'noncePersistenceVerified','captureProvenanceVerified','requestAttemptHistoryVerified','actualRequestEgressVerified',
    'responseArrivalVerified','actualHttpRouteVerified','planSourceAuthenticated','timingContractDigestVerified',
    'compositionProfileQualified','operationPrerequisitesVerified','resourceEffectsIndependentlyVerified',
    'deadlineIndependentlyVerified','futureLossBoundQualified','knownTerminalVerified','recoveryWindowVerified',
    'safeToApplyResourceEffect','publicationEligible','hostEvidenceQualified','fullProtocolQualified')
COMPARE=('state','candidateTerminal','expectedNextPhase','pairedPhases','pendingRequests','transitionLog',
    'selectedMessageChecks','callerBindingsValidated','suppliedMessageIdsAndNoncesUnique','signedSelectedMessagesVerified',
    'localIntentReplayConfirmed','localCommitReplayConfirmed','commitBoundToConfirmedOffer','localCandidateTerminalDerived',
    'remoteResourceOutcome','signatureScope','planWireSha256','bindingsWireSha256')


@unittest.skipUnless(NODE,'Node unavailable; no signed client-prefix cross-runtime evidence')
class SignedClientPrefixV1Tests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.SignedLocalEvidenceBundleTests(methodName='runTest')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.cache={}

    def vector(self,q=JWS,s=COSE,reject=False):
        cache_key=(q,s,reject)
        if cache_key not in self.cache:
            raw,keys=self.fixture.build(q,reject=reject,unicode=True)
            bundle=json.loads(raw);roster=json.loads(keys)
            if q!=s:
                _,extra=self.fixture.signer(s);roster['bindings']+=json.loads(extra)['bindings']
            pairs=[]
            for phase in bundle['phases']:
                request=base64.b64decode(bundle['wires'][phase['selectedRequestWireSha256']])
                response=base64.b64decode(bundle['wires'][phase['selectedResponseWireSha256']])
                pairs.append([request,self.fixture.sign(json.loads(response),s)])
            self.cache[cache_key]=[PLAN_RAW,pairs,canonicalize(roster),'neg-1','agent-c','agent-s']
        return copy.deepcopy(self.cache[cache_key])

    def checks(self,cases,wants,hook='',node_wants=None):
        payload=[]
        for args in cases:
            payload.append([base64.b64encode(args[0]).decode(),
                [[base64.b64encode(q).decode(),None if s is None else base64.b64encode(s).decode()] for q,s in args[1]],
                base64.b64encode(args[2]).decode(),*args[3:]])
        module=str(client.ROOT/'signed_client_prefix_node_v1.js')
        code="const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;process.stdout.write(JSON.stringify(p.map(a=>v.auditSignedClientPrefix(Buffer.from(a[0],'base64'),a[1].map(([q,s])=>[Buffer.from(q,'base64'),s===null?null:Buffer.from(s,'base64')]),Buffer.from(a[2],'base64'),...a.slice(3)))));"%(json.dumps(module),hook)
        process=subprocess.run([NODE,'-e',code],input=json.dumps(payload,ensure_ascii=True).encode(),capture_output=True,timeout=30,cwd=client.ROOT)
        self.assertEqual(0,process.returncode,process.stderr.decode())
        py=[client.audit_signed_client_prefix_bytes(*args) for args in cases];node=json.loads(process.stdout)
        expected=wants if type(wants) is list else [wants]*len(cases)
        self.assertEqual(expected,[x['valid'] for x in py],[x['errors'] for x in py])
        self.assertEqual(expected if node_wants is None else node_wants,[x['valid'] for x in node],[x['errors'] for x in node])
        for p,n in zip(py,node):
            for name in FALSE_GATES:self.assertIs(p[name],False,name);self.assertIs(n[name],False,name)
            self.assertEqual('UNKNOWN',p['remoteResourceOutcome']);self.assertEqual('UNKNOWN',n['remoteResourceOutcome'])
            if node_wants is None:
                for name in COMPARE:self.assertEqual(p.get(name),n.get(name),name)
        return py,node

    def response(self,args,index,message):
        field='decisionDigest' if message['messageType']=='INTENT_DECISION' else 'receiptDigest'
        message['body'][field]=compute_response_digest(message)
        args[1][index][1]=self.fixture.sign(message,message['signature']['format'])
        return args

    def request(self,args,index,message,nonce=None):
        args[1][index][0]=self.fixture.sign(message,message['signature']['format'],nonce)
        if args[1][index][1] is not None:
            response=json.loads(args[1][index][1]);response['requestPayloadSha256']=hashlib.sha256(args[1][index][0]).hexdigest()
            self.response(args,index,response)
        return args

    def test_every_committed_and_rejected_prefix_in_all_four_format_combinations(self):
        cases=[];expected=[]
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                for reject in (False,True):
                    original=self.vector(q,s,reject)
                    for count in range(len(original[1])+1):
                        args=copy.deepcopy(original);args[1]=args[1][:count];cases.append(args)
                        expected.append(('RESOURCE_REJECTED' if reject else 'RESOURCE_COMMITTED') if count==len(original[1]) else None)
        py,_=self.checks(cases,True)
        self.assertEqual(expected,[x['candidateTerminal'] for x in py])
        self.assertTrue(all(not x['localCandidateTerminalDerived'] for x in py if x['candidateTerminal'] is None))

    def test_absent_last_response_waits_at_each_phase_without_timeout_or_known_outcome(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            original=self.vector(q,s)
            for count in range(1,5):
                args=copy.deepcopy(original);args[1]=args[1][:count];args[1][-1][1]=None;cases.append(args)
        py,_=self.checks(cases,True)
        for count,item in zip([1,2,3,4]*2,py):
            self.assertEqual(count-1,item['pairedPhases']);self.assertEqual(1,item['pendingRequests'])
            self.assertIsNone(item['candidateTerminal']);self.assertEqual(client.PHASES[count-1],item['expectedNextPhase'])
            self.assertEqual(count>=3,item['commitBoundToConfirmedOffer'])

    def test_signed_intent_replay_conflicts_preserve_recovery_not_resource_rejection(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            args=self.vector(q,s);args[1]=args[1][:2]
            response=json.loads(args[1][1][1]);response['body']['reservationId']='other'
            cases.append(self.response(args,1,response))
            args=self.vector(q,s,True);response=json.loads(args[1][1][1]);response['body']['reason']='RESOURCE_EPOCH_CHANGED'
            cases.append(self.response(args,1,response))
        py,_=self.checks(cases,True)
        self.assertTrue(all(x['candidateTerminal']=='RECOVERY_REQUIRED' and not x['localCandidateTerminalDerived'] for x in py))

    def test_receipt_replay_conflict_and_nonapplication_receipts_never_publish_committed(self):
        cases=[]
        for q,s in ((JWS,COSE),(COSE,JWS)):
            args=self.vector(q,s);response=json.loads(args[1][3][1]);response['body']['currentResourceEpoch']+=1
            cases.append(self.response(args,3,response))
            for index in (2,3):
                args=self.vector(q,s);args[1]=args[1][:index+1]
                request=json.loads(args[1][index][0]);response=json.loads(args[1][index][1])
                response['body']=dict(request['body'],status='COMMIT_NOT_APPLIED',reason='RESERVATION_EXPIRED',commitApplied=False,receiptDigest='0'*64)
                cases.append(self.response(args,index,response))
        py,_=self.checks(cases,True)
        self.assertTrue(all(x['candidateTerminal']=='RECOVERY_REQUIRED' and not x['localCommitReplayConfirmed'] for x in py))

    def test_commit_must_bind_confirmed_offer_before_even_a_pending_request_is_admitted(self):
        cases=[]
        for format in (JWS,COSE):
            for pending in (False,True):
                for field,value in (('reservationId','other'),('resourceEpoch',99),('fencingToken',99),('decisionDigest','b'*64)):
                    args=self.vector(format,format);args[1]=args[1][:3]
                    request=json.loads(args[1][2][0]);request['body'][field]=value
                    if pending:args[1][2][1]=None
                    else:
                        response=json.loads(args[1][2][1]);response['body'][{'resourceEpoch':'acceptedResourceEpoch'}.get(field,field)]=value
                        self.response(args,2,response)
                    cases.append(self.request(args,2,request))
        py,_=self.checks(cases,False)
        self.assertTrue(all(x['pairedPhases']==2 and x['candidateTerminal'] is None for x in py))

    def test_request_replay_drift_and_intent_commit_operation_alias_are_rejected(self):
        cases=[]
        for format in (JWS,COSE):
            for index,field,value in ((1,'intentId','other'),(1,'requestId','other'),(1,'operationId','other'),
                                     (1,'compositionProfileDigest','b'*64),(2,'requestId','intent-request'),(2,'operationId','intent-operation')):
                args=self.vector(format,format);args[1]=args[1][:index+1]
                request=json.loads(args[1][index][0])
                if index==2:value=json.loads(args[1][0][0])[field]
                request[field]=value
                response=json.loads(args[1][index][1]);response[field]=value;self.response(args,index,response)
                cases.append(self.request(args,index,request))
            for index in (1,3):
                args=self.vector(format,format);args[1]=args[1][:index+1]
                request=json.loads(args[1][index][0])
                if index==1:request['body']['requestedResources']['cpuMilli']+=1
                else:
                    request['body']['reservationId']='other';response=json.loads(args[1][index][1]);response['body']['reservationId']='other'
                    self.response(args,index,response)
                cases.append(self.request(args,index,request))
        self.checks(cases,False)

    def test_global_message_id_and_nonce_uniqueness_and_phase_order(self):
        cases=[]
        for format in (JWS,COSE):
            for which in ('request-id','request-nonce','response-id','response-nonce'):
                args=self.vector(format,format);args[1]=args[1][:2]
                first=json.loads(args[1][0][0])
                if which.startswith('request'):
                    request=json.loads(args[1][1][0])
                    if which.endswith('id'):request['messageId']=first['messageId']
                    cases.append(self.request(args,1,request,first['signature']['nonce'] if which.endswith('nonce') else None))
                else:
                    response=json.loads(args[1][1][1])
                    if which.endswith('id'):response['messageId']=first['messageId']
                    else:response['signature']['nonce']=first['signature']['nonce']
                    cases.append(self.response(args,1,response))
            args=self.vector(format,format);args[1]=[args[1][1],args[1][0]];cases.append(args)
            args=self.vector(format,format);args[1]=[args[1][0],args[1][2]];cases.append(args)
        self.checks(cases,False)

    def test_invalid_signature_or_cross_body_pair_cannot_create_a_transition(self):
        cases=[]
        for format in (JWS,COSE):
            for index in range(4):
                args=self.vector(format,format);args[1]=args[1][:index+1]
                response=json.loads(args[1][index][1]);response['createdAt']='2099-01-01T00:00:00Z'
                args[1][index][1]=canonicalize(response)  # Deliberately no re-sign; stable digest unchanged.
                cases.append(args)
        py,_=self.checks(cases,False)
        self.assertEqual([0,1,2,3]*2,[x['pairedPhases'] for x in py])

    def test_no_continuation_after_reject_or_conflict_and_missing_middle_response(self):
        cases=[]
        args=self.vector();rejected=self.vector(reject=True);rejected[1].append(args[1][2]);cases.append(rejected)
        args=self.vector();response=json.loads(args[1][1][1]);response['body']['reservationId']='other'
        cases.append(self.response(args,1,response))
        args=self.vector();args[1][1][1]=None;cases.append(args)
        self.checks(cases,False)

    def test_key_roster_shape_duplicate_missing_swapped_and_false_qualification_fail_closed(self):
        cases=[]
        original=self.vector();roster=json.loads(original[2])
        for field,value in (('status','APPROVED'),('ownerApproved',True),('contract','wrong')):
            args=copy.deepcopy(original);args[2]=canonicalize(dict(roster,**{field:value}));cases.append(args)
        for action in ('duplicate','missing','swap','wrong-role','wrong-alg','wrong-format','unknown-field'):
            args=copy.deepcopy(original);changed=copy.deepcopy(roster)
            if action=='duplicate':changed['bindings'].append(copy.deepcopy(changed['bindings'][0]))
            elif action=='missing':changed['bindings'].pop(0)
            elif action=='swap':changed['bindings'][0]['publicKeySpkiPem']=changed['bindings'][1]['publicKeySpkiPem']
            elif action=='wrong-role':changed['bindings'][0]['role']='UNKNOWN'
            elif action=='wrong-alg':changed['bindings'][0]['alg']='Ed25519'
            elif action=='wrong-format':changed['bindings'][0]['format']='unknown'
            else:changed['bindings'][0]['trusted']=True
            args[2]=canonicalize(changed);cases.append(args)
        args=copy.deepcopy(original);args[2]=json.dumps(roster,indent=2).encode();cases.append(args)
        for i,value in ((3,'wrong'),(4,'wrong'),(5,'wrong'),(5,'agent-c')):
            args=copy.deepcopy(original);args[i]=value;cases.append(args)
        self.checks(cases,False)

    def test_plan_and_input_caps_and_empty_prefix_do_not_bypass_contracts(self):
        original=self.vector();cases=[]
        for raw in (b'{}',b'null',b'\xff',b'['*1500+b'0'+b']'*1500,b'x'*(2*1024*1024+1)):
            args=copy.deepcopy(original);args[0]=raw;args[1]=[];cases.append(args)
        for raw in (b'{}',b'null',b'\xff',b'x'*(128*1024+1)):
            args=copy.deepcopy(original);args[2]=raw;args[1]=[];cases.append(args)
        self.checks(cases,False)
        args=copy.deepcopy(original);args[1]=[];args[2]=canonicalize(dict(json.loads(args[2]),bindings=[]));self.checks([args],False)
        # A roster may contain valid unused future keys; empty prefix has no signatures or terminal.
        args=copy.deepcopy(original);args[1]=[];py,_=self.checks([args],True)
        self.assertFalse(py[0]['signedSelectedMessagesVerified']);self.assertIsNone(py[0]['candidateTerminal'])

    def test_dependency_pins_fail_closed_in_both_runtimes(self):
        args=self.vector();args[1]=args[1][:1]
        original_read=Path.read_bytes
        for name in client.PINS:
            target=client.ROOT/name
            def read(path):
                value=original_read(path);return value+b' ' if path==target else value
            with patch.object(Path,'read_bytes',read):self.assertFalse(client.audit_signed_client_prefix_bytes(*args)['valid'],name)
        module=str(client.ROOT/'signed_client_prefix_node_v1.js')
        pins=json.loads(subprocess.check_output([NODE,'-e',"process.stdout.write(JSON.stringify(require(%s).PINS))"%json.dumps(module)]))
        for name in pins:
            hook="const orig=fs.readFileSync;fs.readFileSync=function(file,...a){const v=orig(file,...a);return String(file).replaceAll('\\\\','/').endsWith(%s)?Buffer.concat([v,Buffer.from(' ')]):v;}"%json.dumps('/'+name)
            self.checks([args],True,hook=hook,node_wants=[False])

    def test_raw_types_malformed_entries_and_scalar_identity_inputs_fail_closed(self):
        args=self.vector()
        for index in (0,2):
            for value in (None,'not bytes',bytearray(b'{}'),1,[]):
                changed=copy.deepcopy(args);changed[index]=value
                self.assertFalse(client.audit_signed_client_prefix_bytes(*changed)['valid'])
        bad_pairs=(None,'not pairs',{},[[]],[[None,None]],args[1]+[args[1][0]])
        for value in bad_pairs:
            changed=copy.deepcopy(args);changed[1]=value
            self.assertFalse(client.audit_signed_client_prefix_bytes(*changed)['valid'])
        for index in (3,4,5):
            for value in (None,'',[], '\ud800'):
                changed=copy.deepcopy(args);changed[index]=value
                self.assertFalse(client.audit_signed_client_prefix_bytes(*changed)['valid'])
        module=str(client.ROOT/'signed_client_prefix_node_v1.js')
        code="const v=require(%s).auditSignedClientPrefix,p=JSON.parse(require('node:fs').readFileSync(0,'utf8')),a=[Buffer.from(p[0],'base64'),p[1].map(([q,s])=>[Buffer.from(q,'base64'),Buffer.from(s,'base64')]),Buffer.from(p[2],'base64'),...p.slice(3)],out=[];for(const i of [0,2])for(const value of [null,'not Buffer',new Uint8Array([1]),1,[]]){const x=[...a];x[i]=value;out.push(v(...x).valid);}for(const value of [null,'not pairs',{},[[]],[[null,null]],[...a[1],a[1][0]]]){const x=[...a];x[1]=value;out.push(v(...x).valid);}for(const i of [3,4,5])for(const value of [null,'',[],'\\ud800']){const x=[...a];x[i]=value;out.push(v(...x).valid);}process.stdout.write(JSON.stringify(out));"%json.dumps(module)
        payload=[base64.b64encode(args[0]).decode(),[[base64.b64encode(q).decode(),base64.b64encode(s).decode()] for q,s in args[1]],base64.b64encode(args[2]).decode(),*args[3:]]
        output=subprocess.check_output([NODE,'-e',code],input=json.dumps(payload).encode(),timeout=30)
        self.assertEqual([False]*28,json.loads(output))

    def test_binding_schema_is_validated_from_same_checked_bytes_not_a_later_read(self):
        args=self.vector();args[1]=[]
        args[2]=canonicalize(dict(json.loads(args[2]),unsafeApproval=True))
        original_read=Path.read_bytes;reads=[0]
        def once(path):
            if path.name=='local-message-key-bindings-v1.schema.json':
                reads[0]+=1
                if reads[0]>1:return b'{}'
            return original_read(path)
        with patch.object(Path,'read_bytes',once):self.assertFalse(client.audit_signed_client_prefix_bytes(*args)['valid'])
        self.assertEqual(1,reads[0])
        hook="let reads=0;const orig=fs.readFileSync;fs.readFileSync=function(file,...a){if(String(file).endsWith('local-message-key-bindings-v1.schema.json')&&++reads>1)return Buffer.from('{}');return orig(file,...a);};process.on('exit',()=>{if(reads!==1)process.exitCode=2;});"
        self.checks([args],False,hook=hook)


if __name__=='__main__':unittest.main()
