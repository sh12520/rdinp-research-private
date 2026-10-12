"""Independent Node timeout join, not source/time/resource qualification."""
import base64
import copy
import hashlib
import json
import subprocess
import unittest

from jcs_integer_profile import canonicalize
from tests import test_signed_intent_timeout_evidence_v1 as fixtures
from tests import test_signed_client_exchanges_v1 as exchanges

COMPARE = ('valid','localSignedTimeoutEvidenceConsistent','allSuppliedMessageSignaturesVerified',
    'suppliedTraceLossBindingVerified','suppliedTraceTimeArithmeticConsistent',
    'requestLossBoundsHeldInGivenTrace','responseLossBoundsHeldInGivenTrace',
    'localTraceTerminal','localPrefixCandidateTerminal','localCandidateTerminalDerived',
    'remoteResourceOutcome','actualTimeoutCauseEstablished','signatureScope','manifest','manifestJcsSha256')
PHASE_COMPARE = ('requestBoundHeldInGivenTrace','responseBoundHeldInGivenTrace',
    'deliveredRequestCount','generatedResponseCount','observedLogicalDatagrams',
    'withinRegistered2ABudget','requestArrivalResponseBindingVerified','responseWireSha256')


@unittest.skipUnless(exchanges.NODE, 'Node unavailable; independent timeout evidence absent')
class SignedIntentTimeoutCrossRuntimeV1Tests(unittest.TestCase):
    records=[]

    @classmethod
    def setUpClass(cls): cls.records=[]

    @classmethod
    def tearDownClass(cls):
        print('SIGNED_INTENT_TIMEOUT_COMPARISONS '+json.dumps({
            'cases':len(cls.records),'accepted':sum(r['accepted'] for r in cls.records),
            'rejected':sum(not r['accepted'] for r in cls.records),
            'finiteRequestBoundFailuresAccepted':sum(r['qFailure'] for r in cls.records),
            'finiteResponseBoundFailuresAccepted':sum(r['sFailure'] for r in cls.records)}))

    def setUp(self):
        self.source=fixtures.SignedIntentTimeoutEvidenceV1Tests(methodName='runTest')
        self.source.setUp();self.addCleanup(self.source.doCleanups)

    def nodes(self,cases,hook=''):
        b64=lambda raw:base64.b64encode(raw).decode()
        payload=[[b64(a[0]),b64(a[1]),[[b64(q),None if s is None else b64(s)] for q,s in a[2]],
            [[b64(q) for q in h] for h in a[3]],a[4],
            [[[b64(q),[b64(s) for s in replies]] for q,replies in h] for h in a[5]],a[6],b64(a[7]),*a[8:]] for a in cases]
        module=str(fixtures.gate.ROOT/'signed_intent_timeout_evidence_node_v1.js')
        code="const fs=require('node:fs'),input=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;const b=s=>Buffer.from(s,'base64');process.stdout.write(JSON.stringify(input.map(a=>v.auditSignedIntentTimeoutEvidence(b(a[0]),b(a[1]),a[2].map(([q,s])=>[b(q),s===null?null:b(s)]),a[3].map(h=>h.map(b)),a[4],a[5].map(h=>h.map(([q,s])=>[b(q),s.map(b)])),a[6],b(a[7]),...a.slice(8)))));"%(json.dumps(module),hook)
        process=subprocess.run([exchanges.NODE,'-e',code],input=json.dumps(payload).encode(),capture_output=True,timeout=60,cwd=fixtures.gate.ROOT)
        self.assertEqual(0,process.returncode,process.stderr.decode());return json.loads(process.stdout)

    def checks(self,cases,wants):
        expected=wants if type(wants) is list else [wants]*len(cases)
        py=[fixtures.gate.audit_signed_intent_timeout_evidence_bytes(*a) for a in cases]
        node=self.nodes(cases)
        self.assertEqual(expected,[r['valid'] for r in py],[r['errors'] for r in py])
        self.assertEqual(expected,[r['valid'] for r in node],[r['errors'] for r in node])
        for p,n,want in zip(py,node,expected):
            for r in (p,n):
                for name in fixtures.gate.FALSE_GATES:self.assertIs(r[name],False,name)
                self.assertFalse(r['atomicSnapshotBindingVerified']);self.assertFalse(r['localResourceCoRecordConsistent'])
                self.assertFalse(r['nodeIndependentTimeoutJoinVerified']);self.assertEqual('UNKNOWN',r['remoteResourceOutcome'])
            if want:
                for name in COMPARE:self.assertEqual(p.get(name),n.get(name),name)
                self.assertEqual(len(p['phaseLossAudits']),len(n['phaseLossAudits']))
                for a,b in zip(p['phaseLossAudits'],n['phaseLossAudits']):
                    for name in PHASE_COMPARE:self.assertEqual(a[name],b[name],name)
                for name in exchanges.COMPARE:
                    self.assertEqual(p['signedExchangeAudit'][name],n['signedExchangeAudit'][name],name)
                self.assertEqual(hashlib.sha256(canonicalize(n['manifest'])).hexdigest(),n['manifestJcsSha256'])
            else:
                for r in (p,n):
                    self.assertFalse(r['localCandidateTerminalDerived']);self.assertIsNone(r['localTraceTerminal'])
                    self.assertNotIn('manifest',r)
            self.records.append({'accepted':want,'qFailure':want and not p['requestLossBoundsHeldInGivenTrace'],
                'sFailure':want and not p['responseLossBoundsHeldInGivenTrace']})
        return py,node

    def test_all_signature_formats_initial_replay_dropped_requests_or_replies(self):
        cases=[self.source.vector(n,g,q,s) for q in (exchanges.JWS,exchanges.COSE)
            for s in (exchanges.JWS,exchanges.COSE) for n in (1,2) for g in (False,True)]
        cases += [self.source.vector(2,True,q,s,True) for q in (exchanges.JWS,exchanges.COSE) for s in (exchanges.JWS,exchanges.COSE)]
        self.checks(cases,True)

    def test_nonselected_lost_reply_and_reordering_requires_all_signatures(self):
        good=[];bad=[]
        for format in (exchanges.JWS,exchanges.COSE):
            data=self.source.vector(2,True,format,format);original=self.source.source
            for i in range(2):
                request=original.source.extra(original.exchange_args(data),i)
                response=original.source.reply(original.exchange_args(data),i,request)
                data[3][i].append(request);data[4][i].append(False)
                data[5][i].append([request,[response]]);data[6][i].append(True)
                data[5][i].reverse();data[6][i].reverse()
                if i==1:data[2][i][0]=request
            trace=json.loads(data[1])
            for p in trace['phases']:p['requestAttemptsSent']=2
            data[1]=canonicalize(trace);good.append(data)
            corrupted=copy.deepcopy(data);response=json.loads(corrupted[5][1][0][1][0]);response['createdAt']='2026-09-24T00:00:01Z'
            corrupted[5][1][0][1][0]=canonicalize(response);bad.append(corrupted)
        self.checks(good,True);self.checks(bad,False)

    def test_loss_multiset_strict_labels_and_completed_response_delivery(self):
        original=self.source.vector(2,True);cases=[]
        for i,value in ((4,[[False],[True]]),(6,[[True],[True]]),(6,[[False],[False]]),
                        (4,[[False],[1]]),(6,[[False],[]])):
            data=copy.deepcopy(original);data[i]=value;cases.append(data)
        data=copy.deepcopy(original);data[5][1]=[];data[6][1]=[];cases.append(data)
        self.checks(cases,False)

    def test_wrong_expected_ids_key_bindings_and_dropped_request_signature(self):
        original=self.source.vector(1,False);cases=[]
        for i in (8,9,10):
            data=copy.deepcopy(original);data[i]='wrong-expected-identity';cases.append(data)
        data=copy.deepcopy(original);roster=json.loads(data[7]);roster['bindings']=[];data[7]=canonicalize(roster);cases.append(data)
        for format in (exchanges.JWS,exchanges.COSE):
            data=self.source.vector(1,False,format,format)
            q=json.loads(data[3][0][0]);q['createdAt']='2026-09-24T00:00:01Z'
            data[3][0][0]=canonicalize(q);data[2][0][0]=data[3][0][0];cases.append(data)
        self.checks(cases,False)

    def test_trace_binding_time_resource_and_terminal_negative_controls(self):
        original=self.source.vector(2,True);cases=[]
        for field,value in (('responseDigest','f'*64),('responseToAttempt',2),('requestAttemptsSent',2),('resultKind','REJECT')):
            data=copy.deepcopy(original);trace=json.loads(data[1]);trace['phases'][0][field]=value;data[1]=canonicalize(trace);cases.append(data)
        for field,value in (('terminalAtMs',958),('terminalAtMs',1001),('terminal','RESOURCE_REJECTED'),
                            ('sourcePlanSha256','f'*64),('hostEvidenceQualified',True)):
            data=copy.deepcopy(original);trace=json.loads(data[1]);trace[field]=value;data[1]=canonicalize(trace);cases.append(data)
        data=copy.deepcopy(original);trace=json.loads(data[1]);trace['resourceEffects']['disposition']='REJECTED';data[1]=canonicalize(trace);cases.append(data)
        data=copy.deepcopy(original);trace=json.loads(data[1]);trace['phases'].pop();data[1]=canonicalize(trace);cases.append(data)
        self.checks(cases,False)
        data=self.source.vector(1,False);trace=json.loads(data[1]);trace['terminalAtMs']=1000;data[1]=canonicalize(trace)
        self.checks([data],True)

    def test_finite_bound_failures_and_empty_stream_vacuity_never_prove_cause(self):
        cases=[]
        for generated in (False,True):
            data=self.source.vector(1,generated)
            for i in (3,4,5,6):data[i][0]*=3
            trace=json.loads(data[1]);trace['phases'][0]['requestAttemptsSent']=3;data[1]=canonicalize(trace);cases.append(data)
        py,_=self.checks(cases,True)
        self.assertFalse(py[0]['requestLossBoundsHeldInGivenTrace']);self.assertFalse(py[1]['responseLossBoundsHeldInGivenTrace'])
        self.assertTrue(py[0]['responseLossBoundsHeldInGivenTrace'])
        self.assertTrue(all(not r['actualTimeoutCauseEstablished'] for r in py))

    def test_exact_trace_wire_manifest_and_strict_json_profile(self):
        original=self.source.vector(1,True)
        layout=copy.deepcopy(original);layout[1]=json.dumps(json.loads(layout[1]),indent=2).encode()
        py,_=self.checks([original,layout],True)
        self.assertNotEqual(py[0]['manifestJcsSha256'],py[1]['manifestJcsSha256'])
        self.assertNotEqual(py[0]['manifest']['traceWireSha256'],py[1]['manifest']['traceWireSha256'])
        cases=[]
        for raw in (b'\xff',b'{"terminal":"ASSUMPTION_BOUND_EXCEEDED",'+original[1][1:]):
            data=copy.deepcopy(original);data[1]=raw;cases.append(data)
        for field,value in (('terminalAtMs',480.0),('terminalAtMs',9007199254740992),('traceId','\ud800')):
            data=copy.deepcopy(original);trace=json.loads(data[1]);trace[field]=value
            data[1]=json.dumps(trace,ensure_ascii=True).encode();cases.append(data)
        self.checks(cases,False)

    def test_node_dependency_drift_native_caps_and_caller_image_copy(self):
        data=self.source.vector(1,True)
        module_path=str(fixtures.gate.ROOT/'signed_intent_timeout_evidence_node_v1.js')
        inventory=subprocess.run([exchanges.NODE,'-e',"const v=require(%s);process.stdout.write(JSON.stringify(Object.keys(v.PINS)))"%json.dumps(module_path)],capture_output=True,timeout=30)
        self.assertEqual(0,inventory.returncode,inventory.stderr.decode())
        for name in json.loads(inventory.stdout):
            hook="const old=fs.readFileSync;fs.readFileSync=function(p,...args){return String(p).replaceAll('\\\\','/').endsWith(%s)?Buffer.from('drift'):old.call(this,p,...args)}"%json.dumps(name)
            self.assertFalse(self.nodes([data],hook)[0]['valid'],name)
        for index,value in ((0,"'not-a-buffer'"),(1,'null'),(2,'null'),(3,'{}'),
                            (4,'[[1]]'),(5,'[[[a[2][0][0],[]]]]'),(6,'[[false]]'),(7,'null')):
            hook="const old=v.auditSignedIntentTimeoutEvidence;v.auditSignedIntentTimeoutEvidence=function(...a){a[%d]=%s;return old(...a)}"%(index,value)
            self.assertFalse(self.nodes([data],hook)[0]['valid'],index)
        for i,value in ((0,b' '*(2*1024*1024+1)),(7,b' '*(128*1024+1))):
            bad=copy.deepcopy(data);bad[i]=value;self.checks([bad],False)
        module=str(fixtures.gate.ROOT/'signed_client_exchanges_node_v1.js')
        # Mutation after signed child is a probe of private input bytes AND loss
        # arrays, not an atomic snapshot guarantee for concurrent caller threads.
        hook="const run=v.auditSignedIntentTimeoutEvidence,s=require(%s),old=s.auditSignedClientExchanges;let outer,mutated=false;v.auditSignedIntentTimeoutEvidence=function(...a){outer=a;const first=run(...a),second=run(...a);first.mutatedCallerSecondInvocationValid=second.valid;return first};s.auditSignedClientExchanges=function(...args){const checked=old(...args);if(!mutated){mutated=true;outer[6][0][0]=false;outer[1].fill(0);outer[2][0][0].fill(0);}return checked};"%json.dumps(module)
        original=fixtures.gate.audit_signed_intent_timeout_evidence_bytes(*data)
        result=self.nodes([data],hook)[0]
        self.assertTrue(result['valid'],result['errors']);self.assertEqual(original['manifest'],result['manifest'])
        self.assertFalse(result['mutatedCallerSecondInvocationValid'])
