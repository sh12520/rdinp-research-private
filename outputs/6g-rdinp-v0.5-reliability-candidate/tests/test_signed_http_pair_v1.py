"""Pure local signed pair vectors; keys are ephemeral, no endpoint is run."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import signed_http_pair_v1 as pair_gate
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest, audit_pair_bytes
from tests import test_signed_local_evidence_bundle_v1 as fixtures
from tests.test_negotiation_message_pair import PLAN_RAW

NODE = shutil.which('node')
JWS, COSE = fixtures.FORMATS
FALSE_GATES = ('trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
    'noncePersistenceVerified','planSourceAuthenticated','timingContractDigestVerified','compositionProfileQualified',
    'operationPrerequisitesVerified','requestAttemptHistoryVerified','resourceEffectsIndependentlyVerified',
    'deadlineIndependentlyVerified','futureLossBoundQualified','safeToApplyResourceEffect','hostEvidenceQualified',
    'fullProtocolQualified','knownTerminalVerified','recoveryWindowVerified','responseArrivalVerified')


@unittest.skipUnless(NODE, 'No Node runtime; no signed-pair cross-implementation evidence')
class SignedHttpPairV1Tests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SignedLocalEvidenceBundleTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def vectors(self, request_format=JWS, response_format=COSE, reject=False, unicode=True):
        raw, keys = self.fixture.build(request_format, reject=reject, unicode=unicode)
        request_key = next(k for k in json.loads(keys)['bindings'] if k['role']=='INITIATOR')
        _, response_keys = self.fixture.signer(response_format)
        response_key = next(k for k in json.loads(response_keys)['bindings'] if k['role']=='RESPONDER')
        bundle = json.loads(raw)
        out = []
        for phase in bundle['phases']:
            request = base64.b64decode(bundle['wires'][phase['selectedRequestWireSha256']])
            response = self.fixture.sign(json.loads(base64.b64decode(bundle['wires'][phase['selectedResponseWireSha256']])), response_format)
            message = json.loads(request)
            out.append([PLAN_RAW,request,response,'intents' if message['messageType']=='INTENT_REQUEST' else 'commits',
                message['negotiationId'],message['phaseId'],message['sender']['agentId'],message['recipient']['agentId'],
                request_key['kid'],request_key['publicKeySpkiPem'],response_key['kid'],response_key['publicKeySpkiPem']])
        return out

    def checks(self, cases, expected, hook='', node_expected=None):
        payload = [[base64.b64encode(x).decode() for x in args[:3]]+args[3:] for args in cases]
        module = str(pair_gate.ROOT/'signed_http_pair_node_v1.js')
        code = "const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;process.stdout.write(JSON.stringify(p.map(x=>v.auditSignedHttpPair(...x.map((a,i)=>i<3?Buffer.from(a,'base64'):a)))));" % (json.dumps(module),hook)
        process = subprocess.run([NODE,'-e',code],input=json.dumps(payload,ensure_ascii=True).encode(),
            capture_output=True,timeout=30,cwd=pair_gate.ROOT)
        self.assertEqual(0,process.returncode,process.stderr.decode())
        node = json.loads(process.stdout)
        py = [pair_gate.audit_signed_http_pair_bytes(*args) for args in cases]
        wants = expected if type(expected) is list else [expected]*len(cases)
        self.assertEqual(wants,[x['valid'] for x in py],[x['errors'] for x in py])
        self.assertEqual(wants if node_expected is None else node_expected,[x['valid'] for x in node],[x['errors'] for x in node])
        for p,n in zip(py,node):
            for name in FALSE_GATES:
                self.assertIs(p[name],False,name);self.assertIs(n[name],False,name)
            if p['valid'] and n['valid']:
                for name in ('signatureScope','planWireSha256','requestWireSha256','requestJcsSha256','requestBinding',
                    'responseWireSha256','responseJcsSha256','responseBinding','responseSemanticDigest',
                    'commitReceiptRequestFieldsMatched','isRecoveryReceipt'):
                    self.assertEqual(p[name],n[name],name)
                for name in ('responseSchemaValidated','responseSignatureVerified','responseCallerKeyBindingMatched',
                             'signatureVerified','responseBindingVerified','responseDigestVerified'):
                    self.assertIs(p[name],True,name);self.assertIs(n[name],True,name)
                self.assertFalse(p['requestAudit']['responseBindingVerified'])
                self.assertFalse(n['requestAudit']['responseBindingVerified'])
        return py,node

    def response(self,args,message,recompute=True,nonce=None):
        changed=list(args)
        if recompute:
            field='decisionDigest' if message['messageType']=='INTENT_DECISION' else 'receiptDigest'
            message['body'][field]=compute_response_digest(message)
        changed[2]=self.fixture.sign(message,json.loads(args[2])['signature']['format'],nonce)
        return changed

    def test_all_four_phases_and_reject_branch_in_all_four_signature_format_combinations(self):
        cases=[]
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                for reject in (False,True):
                    for unicode in (False,True): cases.extend(self.vectors(q,s,reject,unicode))
        self.checks(cases,True)

    def test_crypto_valid_wrong_identity_attempt_digest_phase_and_endpoints_reject(self):
        cases=[]
        for format in (JWS,COSE):
            args=self.vectors(format,format)[0]
            original=json.loads(args[2])
            mutations=[('negotiationId','other'),('intentId','other'),('requestId','other'),('operationId','other'),
                       ('compositionProfileDigest','b'*64),('phasePlanSha256','b'*64),('phaseId','INTENT_REPLAY'),
                       ('responseToAttempt',2),('requestPayloadSha256','b'*64)]
            for field,value in mutations:
                message=copy.deepcopy(original);message[field]=value
                cases.append(self.response(args,message))
            message=copy.deepcopy(original);message['recipient']['agentId']='other'
            cases.append(self.response(args,message))
            message=copy.deepcopy(original);message['messageId']=json.loads(args[1])['messageId']
            cases.append(self.response(args,message))
            message=copy.deepcopy(original)
            cases.append(self.response(args,message,nonce=json.loads(args[1])['signature']['nonce']))
            message=copy.deepcopy(original);message['body']['decisionDigest']='b'*64
            cases.append(self.response(args,message,recompute=False))
        self.checks(cases,False)

    def test_valid_signature_and_stable_receipt_digest_do_not_bypass_commit_request_field_binding(self):
        cases=[]
        for format in (JWS,COSE):
            args=self.vectors(format,format)[2]
            original=json.loads(args[2])
            for field,value in (('reservationId','other'),('fencingToken',99),('decisionDigest','b'*64),('acceptedResourceEpoch',99)):
                message=copy.deepcopy(original);message['body'][field]=value
                changed=self.response(args,message)
                self.assertTrue(audit_pair_bytes(*changed[:3])['valid'])  # Old shape/digest-only pair lacks this cross-body check.
                cases.append(changed)
        self.checks(cases,False)

    def test_valid_recovery_receipt_is_not_known_terminal_or_expiry_or_recovery_window_proof(self):
        cases=[]
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                args=self.vectors(q,s)[2]
                request=json.loads(args[1]);message=json.loads(args[2])
                message['body']=dict(request['body'],status='COMMIT_NOT_APPLIED',reason='RESERVATION_EXPIRED',commitApplied=False,receiptDigest='0'*64)
                cases.append(self.response(args,message))
        py,_=self.checks(cases,True)
        self.assertTrue(all(x['isRecoveryReceipt'] for x in py))
        negatives=[]
        for args in cases:
            message=json.loads(args[2]);message['body']['resourceEpoch']+=1
            negatives.append(self.response(args,message))
        self.checks(negatives,False)

    def test_request_and_response_tampering_each_rejects_even_when_structural_pair_passes(self):
        cases=[]
        for format in (JWS,COSE):
            args=self.vectors(format,format)[0]
            for position in (1,2):
                message=json.loads(args[position])
                value=message['signature']['value'];tail=value.split('.')[-1]
                bits=bytearray(base64.urlsafe_b64decode(tail+'='*(-len(tail)%4)));bits[0]^=1
                bad=base64.urlsafe_b64encode(bits).decode().rstrip('=')
                message['signature']['value']=value[:-len(tail)]+bad
                changed=list(args);changed[position]=canonicalize(message)
                if position==1:
                    response=json.loads(args[2]);response['requestPayloadSha256']=hashlib.sha256(changed[1]).hexdigest()
                    changed=self.response(changed,response)
                self.assertTrue(audit_pair_bytes(*changed[:3])['valid'])
                cases.append(changed)
        self.checks(cases,False)

    def test_json_layout_changes_wire_not_signed_object_or_stable_digest(self):
        for format in (JWS,COSE):
            args=self.vectors(format,format)[0]
            changed=list(args)
            for i in (1,2): changed[i]=json.dumps(json.loads(args[i]),ensure_ascii=True,indent=2).encode()
            py,_=self.checks([args,changed],True)
            for name in ('requestJcsSha256','responseJcsSha256','responseSemanticDigest'):
                self.assertEqual(py[0][name],py[1][name])
            for name in ('requestWireSha256','responseWireSha256'):
                self.assertNotEqual(py[0][name],py[1][name])

    def test_request_artifact_alias_requires_new_response_link_but_does_not_change_stable_decision(self):
        alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        for format in (JWS,COSE):
            args=self.vectors(format,format)[0]
            for size in range(1,4):
                args[1]=self.fixture.sign(json.loads(args[1]),format,'q'*size)
                request=json.loads(args[1]);tail=request['signature']['value'].split('.')[-1]
                if len(tail)%4 in (2,3): break
            else: self.fail('fixture lacks pad bit alias')
            message=json.loads(args[2]);message['requestPayloadSha256']=hashlib.sha256(args[1]).hexdigest()
            args=self.response(args,message)
            alias=tail[:-1]+alphabet[alphabet.index(tail[-1])|1]
            request['signature']['value']=request['signature']['value'][:-len(tail)]+alias
            changed=list(args);changed[1]=canonicalize(request)
            self.checks([changed],False)
            message=json.loads(changed[2]);message['requestPayloadSha256']=hashlib.sha256(changed[1]).hexdigest()
            fixed=self.response(changed,message)
            py,_=self.checks([args,fixed],True)
            self.assertNotEqual(py[0]['requestJcsSha256'],py[1]['requestJcsSha256'])
            self.assertEqual(py[0]['responseSemanticDigest'],py[1]['responseSemanticDigest'])

    def test_current_epoch_and_signed_timestamp_are_statements_not_live_resource_clock_proof(self):
        for format in (JWS,COSE):
            args=self.vectors(format,format)[2]
            response=json.loads(args[2]);response['body']['currentResourceEpoch']=999
            response['createdAt']='2099-01-01T00:00:00Z'
            self.checks([self.response(args,response)],True)

    def test_wrong_key_binding_private_or_wrong_curve_and_route_reject(self):
        private=ec.generate_private_key(ec.SECP256R1()).private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode()
        curve=ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        cases=[]
        for format in (JWS,COSE):
            args=self.vectors(format,format)[0]
            for i,value in ((3,'commits'),(4,'wrong'),(5,'COMMIT_INITIAL'),(6,'other'),(7,'other'),(8,'other'),
                           (9,args[11]),(10,'other'),(10,None),(11,None),(11,args[9]),(11,private),(11,curve),(11,'公钥')):
                changed=list(args);changed[i]=value;cases.append(changed)
        self.checks(cases,False)

    def test_pair_attempt_admission_is_plan_bounded_not_a_claim_of_prior_send_history(self):
        cases=[];wants=[]
        for format in (JWS,COSE):
            for original in self.vectors(format,format):
                for attempt,wanted in ((1,True),(9,True),(10,False),(289,False),(0,False)):
                    args=list(original);request=json.loads(args[1]);request['messageAttempt']=attempt
                    args[1]=self.fixture.sign(request,format)
                    response=json.loads(args[2]);response['responseToAttempt']=attempt
                    response['requestPayloadSha256']=hashlib.sha256(args[1]).hexdigest()
                    cases.append(self.response(args,response));wants.append(wanted)
        self.checks(cases,wants)

    def test_byte_api_rejects_nonbytes_and_nonbuffer_in_all_three_positions(self):
        args=self.vectors()[0]
        for i in (0,1,2):
            for value in (None,'not bytes',bytearray(b'{}'),1,[]):
                changed=list(args);changed[i]=value
                self.assertFalse(pair_gate.audit_signed_http_pair_bytes(*changed)['valid'])
        module=str(pair_gate.ROOT/'signed_http_pair_node_v1.js')
        code="const v=require(%s).auditSignedHttpPair,p=JSON.parse(require('node:fs').readFileSync(0,'utf8')),a=p.map((x,i)=>i<3?Buffer.from(x,'base64'):x),out=[];for(const i of [0,1,2])for(const value of [null,'not Buffer',new Uint8Array([1]),1,[]]){const x=[...a];x[i]=value;out.push(v(...x).valid);}process.stdout.write(JSON.stringify(out));"%json.dumps(module)
        payload=[base64.b64encode(x).decode() for x in args[:3]]+args[3:]
        result=subprocess.check_output([NODE,'-e',code],input=json.dumps(payload).encode(),timeout=30)
        self.assertEqual([False]*15,json.loads(result))

    def test_response_closed_schema_wrong_direction_and_strict_bytes_fail_closed(self):
        cases=[]
        for format in (JWS,COSE):
            args=self.vectors(format,format)[0];original=json.loads(args[2])
            for field,value in (('approved',True),('version','0.4'),('responseToAttempt',True),('createdAt','invalid')):
                message=dict(original,**{field:value});cases.append(self.response(args,message))
            changed=list(args);changed[2]=args[1];cases.append(changed)
            for value in (b'{}',b'null',b'\xff',b'\xef\xbb\xbf'+args[2],b'{"protocol":"6G-RDINP",'+args[2][1:],
                          args[2].replace(b'"responseToAttempt":1',b'"responseToAttempt":1.0'),
                          args[2].replace(b'"responseToAttempt":1',b'"responseToAttempt":1e0'),
                          args[2].replace(b'"responseToAttempt":1',b'"responseToAttempt":9007199254740992'),
                          json.dumps(dict(original,intentId='\ud800'),ensure_ascii=True).encode(),
                          b'['*1500+b'0'+b']'*1500,b'x'*(2*1024*1024+1)):
                changed=list(args);changed[2]=value;cases.append(changed)
        self.checks(cases,False)

    def test_dependency_drift_and_response_schema_validation_use_checked_read(self):
        args=self.vectors()[0];original_read=Path.read_bytes
        for name in pair_gate.PINS:
            target=pair_gate.ROOT/name
            def read(path):
                value=original_read(path);return value+b' ' if path==target else value
            with patch.object(Path,'read_bytes',read): self.assertFalse(pair_gate.audit_signed_http_pair_bytes(*args)['valid'],name)
        module=str(pair_gate.ROOT/'signed_http_pair_node_v1.js')
        pins=json.loads(subprocess.check_output([NODE,'-e',"process.stdout.write(JSON.stringify(require(%s).PINS))"%json.dumps(module)]))
        for name in pins:
            hook="const orig=fs.readFileSync;fs.readFileSync=function(file,...a){const v=orig(file,...a);return String(file).replaceAll('\\\\','/').endsWith(%s)?Buffer.concat([v,Buffer.from(' ')]):v;}"%json.dumps('/'+name)
            self.checks([args],True,hook=hook,node_expected=[False])
        # Pair gate and composed ingress each read and pin once; no third Schema read for validation.
        reads=[0]
        def twice(path):
            if path.name=='negotiation-message.schema.json':
                reads[0]+=1
                if reads[0]>2:return b'{}'
            return original_read(path)
        with patch.object(Path,'read_bytes',twice): self.assertTrue(pair_gate.audit_signed_http_pair_bytes(*args)['valid'])
        self.assertEqual(2,reads[0])
        hook="let reads=0;const orig=fs.readFileSync;fs.readFileSync=function(file,...a){if(String(file).endsWith('negotiation-message.schema.json')&&++reads>2)return Buffer.from('{}');return orig(file,...a);};"
        self.checks([args],True,hook=hook)


if __name__=='__main__': unittest.main()
