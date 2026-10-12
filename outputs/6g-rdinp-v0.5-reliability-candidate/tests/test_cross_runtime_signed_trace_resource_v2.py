"""Automatic known/recovery/timeout evidence routing and fail-closed controls."""
import copy
import hashlib
import json
import os
import subprocess
import unittest
from unittest.mock import patch

import cross_runtime_signed_trace_resource_v2 as gate
from jcs_integer_profile import canonicalize
from tests import test_signed_intent_timeout_evidence_v1 as fixtures

NODE=fixtures.fixtures.exchange_tests.NODE
JWS,COSE=fixtures.fixtures.JWS,fixtures.fixtures.COSE


@unittest.skipUnless(NODE,'Node unavailable; no automatic joint evidence')
class CrossRuntimeSignedTraceResourceV2Tests(unittest.TestCase):
    records=[]

    @classmethod
    def setUpClass(cls): cls.records=[]

    @classmethod
    def tearDownClass(cls):
        print('UNIFIED_V2_EVIDENCE_ASSERTIONS '+json.dumps({
            'calls':len(cls.records),'acceptedKnown':sum(r['branch']=='KNOWN_RESOURCE' for r in cls.records),
            'acceptedRecovery':sum(r['branch']=='RECOVERY_REQUIRED' for r in cls.records),
            'acceptedTimeout':sum(r['branch']=='INTENT_TIMEOUT' for r in cls.records),
            'rejected':sum(not r['valid'] for r in cls.records),
            'acceptedRequestBoundFailures':sum(r['qFailure'] for r in cls.records),
            'acceptedResponseBoundFailures':sum(r['sFailure'] for r in cls.records)}))

    def setUp(self):
        self.source=fixtures.SignedIntentTimeoutEvidenceV1Tests(methodName='runTest')
        self.source.setUp();self.addCleanup(self.source.doCleanups)

    def timeout(self,*args,**kwargs): return self.source.vector(*args,**kwargs)+[None]

    def known(self,q=JWS,s=COSE,reject=False):
        data=self.source.source.build(q,s,reject)
        raw=gate.previous.python_archive.archive.export_local_evidence_bundle_bytes(*data[:7],data[-1])
        return data[:-1]+[raw]

    def check(self,data,want=True,branch=None):
        result=gate.audit_cross_runtime_signed_trace_resource_bytes(*data)
        self.assertEqual(want,result['valid'],result['errors'])
        for name in gate.FALSE_GATES:self.assertIs(result[name],False,name)
        self.assertFalse(result['actualTimeoutCauseEstablished']);self.assertFalse(result['fullInputFormalEquivalenceProof'])
        self.assertFalse(result['nodeAtomicSnapshotBindingVerified']);self.assertEqual('UNKNOWN',result['remoteResourceOutcome'])
        if want:
            self.assertTrue(result['crossRuntimeAgreementVerified']);self.assertTrue(result['sameInputEvidenceJoinVerified'])
            self.assertEqual(branch,result['selectedEvidenceBranch'])
            self.assertEqual(branch=='INTENT_TIMEOUT',result['timeoutCrossRuntimeAgreementVerified'])
            self.assertEqual(branch=='KNOWN_RESOURCE',result['pythonSameArchiveReplayVerified'])
            self.assertEqual(branch=='KNOWN_RESOURCE',result['nodeResourceProjectionBindingVerified'])
            self.assertEqual(hashlib.sha256(canonicalize(result['manifest'])).hexdigest(),result['manifestJcsSha256'])
        else:
            self.assertFalse(result['localCandidateTerminalDerived']);self.assertIsNone(result['localTraceTerminal'])
            self.assertIsNone(result['localPrefixCandidateTerminal']);self.assertIsNone(result['selectedEvidenceBranch'])
            self.assertNotIn('manifest',result);self.assertNotIn('agreedSignedExchangeEvidence',result)
        self.records.append({'valid':want,'branch':result['selectedEvidenceBranch'],
            'qFailure':want and not result['requestLossBoundsHeldInGivenTrace'],
            'sFailure':want and not result['responseLossBoundsHeldInGivenTrace']})
        return result

    def test_timeout_initial_replay_all_formats_and_prior_reject(self):
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                for n in (1,2):
                    for generated in (False,True):
                        self.check(self.timeout(n,generated,q,s),branch='INTENT_TIMEOUT')
                self.check(self.timeout(2,True,q,s,True),branch='INTENT_TIMEOUT')

    def test_known_commit_reject_all_formats_unchanged_immutable_archive(self):
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                for reject in (False,True):
                    data=self.known(q,s,reject);original=data[-1]
                    result=self.check(data,branch='KNOWN_RESOURCE')
                    self.assertEqual(original,data[-1]);self.assertTrue(result['localCandidateTerminalDerived'])
                    self.assertEqual(result['delegateAudit']['manifest'],result['manifest'])

    def test_existing_pending_commit_recovery_and_unknown_resource(self):
        for format in (JWS,COSE):
            for n in (3,4):
                for generated in (False,True):
                    data=self.source.source.build(format,format);arrival=copy.deepcopy(data[5][n-1])
                    self.source.source.recovery(data,n);data[-1]=None
                    if generated:data[4][-1]=[False];data[5][-1]=arrival;data[6][-1]=[True]
                    result=self.check(data,branch='RECOVERY_REQUIRED')
                    self.assertFalse(result['localCandidateTerminalDerived'])

    def test_no_archive_timeout_no_missing_archive_known_no_branch_fallback(self):
        known=self.known();timeout=self.timeout()
        timeout[-1]=known[-1];self.check(timeout,False)
        known[-1]=None;self.check(known,False)
        data=self.timeout(1,True);data[6][0][0]=False;self.check(data,False)
        data=self.timeout();trace=json.loads(data[1]);trace['terminal']='UNKNOWN';data[1]=canonicalize(trace);self.check(data,False)

    def test_timeout_missing_raised_and_nested_child_gates_rejected(self):
        data=self.timeout(1,True);base=self.check(data,branch='INTENT_TIMEOUT')
        py,node=base['pythonAudit'],base['nodeAudit']
        controls=[]
        for name in gate.FALSE_GATES:
            bad=copy.deepcopy(node);bad.pop(name);controls.append(bad)
            bad=copy.deepcopy(node);bad[name]=True;controls.append(bad)
        for name in ('localSignedTimeoutEvidenceConsistent','allSuppliedMessageSignaturesVerified',
                     'suppliedTraceLossBindingVerified','suppliedTraceTimeArithmeticConsistent'):
            bad=copy.deepcopy(node);bad[name]=False;controls.append(bad)
        for name in ('localCandidateTerminalDerived','atomicSnapshotBindingVerified','localResourceCoRecordConsistent',
                     'actualTimeoutCauseEstablished','nodeIndependentTimeoutJoinVerified'):
            bad=copy.deepcopy(node);bad[name]=True;controls.append(bad)
        for path in (('traceAudit',),('signedExchangeAudit',),('signedExchangeAudit','historyAudit'),
                     ('signedExchangeAudit','historyAudit','prefixAudit')):
            bad=copy.deepcopy(node);layer=bad
            for name in path:layer=layer[name]
            layer['valid']=False;controls.append(bad)
        bad=copy.deepcopy(node);bad['signedExchangeAudit']['deadlineIndependentlyVerified']=True;controls.append(bad)
        bad=copy.deepcopy(node);bad['acceptanceScope']='SIGNED_TRACE_RESOURCE_NODE_V1_LOCAL_PROJECTION_ONLY';controls.append(bad)
        bad=copy.deepcopy(node);bad['localPrefixCandidateTerminal']='RESOURCE_REJECTED';controls.append(bad)
        bad=copy.deepcopy(node);bad['status']='QUALIFIED';controls.append(bad)
        bad=copy.deepcopy(node);bad['remoteResourceOutcome']='REJECTED';controls.append(bad)
        with patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes',return_value=py):
            for bad in controls:
                with patch.object(gate,'_run_node_timeout',return_value=bad):self.check(data,False)
        for name in gate.FALSE_GATES:
            bad=copy.deepcopy(py);bad.pop(name)
            with patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes',return_value=bad), \
                    patch.object(gate,'_run_node_timeout',return_value=node):self.check(data,False)

    def test_two_equal_forged_manifests_or_finite_projections_do_not_pass(self):
        data=self.timeout(1,True);base=self.check(data,branch='INTENT_TIMEOUT')
        py,node=base['pythonAudit'],base['nodeAudit']
        pairs=[]
        p,n=copy.deepcopy(py),copy.deepcopy(node)
        for r in (p,n):
            r['manifest']['expectedNegotiationId']='another-caller'
            r['manifestJcsSha256']=hashlib.sha256(canonicalize(r['manifest'])).hexdigest()
        pairs.append((p,n))
        p,n=copy.deepcopy(py),copy.deepcopy(node)
        for r in (p,n):r['phaseLossAudits'][0]['generatedResponseCount']=0
        pairs.append((p,n))
        p,n=copy.deepcopy(py),copy.deepcopy(node)
        for r in (p,n):r['requestLossBoundsHeldInGivenTrace']=False
        pairs.append((p,n))
        for p,n in pairs:
            with patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes',return_value=p), \
                    patch.object(gate,'_run_node_timeout',return_value=n):self.check(data,False)
        for field in gate.AGREED_TIMEOUT_FIELDS:
            bad=copy.deepcopy(node);bad.pop(field)
            with patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes',return_value=py), \
                    patch.object(gate,'_run_node_timeout',return_value=bad):self.check(data,False)
        for field in gate.previous.EXCHANGE_FIELDS:
            bad=copy.deepcopy(node);bad['signedExchangeAudit'].pop(field)
            with patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes',return_value=py), \
                    patch.object(gate,'_run_node_timeout',return_value=bad):self.check(data,False)

    def test_private_mutable_caller_graph_and_finite_loss_failures(self):
        data=self.timeout(1,True);actual=gate.timeout_python.audit_signed_intent_timeout_evidence_bytes
        def mutate(*args):
            checked=actual(*args);data[6][0][0]=False;data[2][0][0]=b'{}';return checked
        with patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes',mutate):
            self.check(data,branch='INTENT_TIMEOUT')
        self.check(data,False)
        for generated in (False,True):
            data=self.timeout(1,generated)
            for i in (3,4,5,6):data[i][0]*=3
            trace=json.loads(data[1]);trace['phases'][0]['requestAttemptsSent']=3;data[1]=canonicalize(trace)
            self.check(data,branch='INTENT_TIMEOUT')

    def test_unavailable_runtime_process_errors_and_transport_contract(self):
        data=self.timeout(1,True);base=self.check(data,branch='INTENT_TIMEOUT');node=base['nodeAudit']
        with patch.object(gate.shutil,'which',return_value=None):self.check(data,False)
        for error in (OSError('local tool absent'),subprocess.TimeoutExpired('local-node',30)):
            with patch.object(gate.subprocess,'run',side_effect=error):self.check(data,False)
        for code,raw in ((2,b'{}'),(1,canonicalize(node)),(0,b'\xff'),(0,b'{"valid":true,"valid":true}'),
                         (0,b'[]'),(0,b' '*(gate.previous.MAX_NODE_OUTPUT_BYTES+1))):
            process=subprocess.CompletedProcess([],code,stdout=raw,stderr=b'')
            with patch.object(gate.subprocess,'run',return_value=process):self.check(data,False)
        process=subprocess.CompletedProcess([],0,stdout=canonicalize(node),stderr=b'')
        with patch.dict(os.environ,{'NODE_OPTIONS':'--unreviewed-local-hook'}), \
                patch.object(gate.subprocess,'run',return_value=process) as run:
            self.check(data,branch='INTENT_TIMEOUT')  # Environment transport probe only, mocked Node output.
            kwargs=run.call_args.kwargs
            self.assertNotIn('NODE_OPTIONS',kwargs['env']);self.assertFalse(kwargs['shell'])
            envelope=json.loads(kwargs['input']);self.assertNotIn('resourceBundleB64',envelope)
            self.assertIsInstance(envelope['requestDrops'][0],list)
            self.assertIsInstance(envelope['responseDrops'][0],list)

    def test_dependency_drift_input_types_caps_and_bad_signature_no_fallback(self):
        data=self.timeout()
        for name in gate.PINS:
            with patch.dict(gate.PINS,{name:'0'*64}), patch.object(gate,'_run_node_timeout') as run, \
                    patch.object(gate.timeout_python,'audit_signed_intent_timeout_evidence_bytes') as child:
                self.check(data,False);run.assert_not_called();child.assert_not_called()
        for index,value in ((0,b' '*(2*1024*1024+1)),(1,bytearray(data[1])),(2,'not-native'),
                            (7,b' '*(128*1024+1)),(11,{})):
            bad=copy.deepcopy(data);bad[index]=value;self.check(bad,False)
        bad=copy.deepcopy(data);q=json.loads(bad[3][0][0]);q['createdAt']='2026-09-24T00:00:01Z'
        bad[3][0][0]=canonicalize(q);bad[2][0][0]=bad[3][0][0]
        with patch.object(gate,'_run_node_timeout') as run:self.check(bad,False);run.assert_not_called()

    def test_delegate_failure_never_partially_exports_known_candidate(self):
        data=self.known();base=self.check(data,branch='KNOWN_RESOURCE')['delegateAudit']
        controls=[]
        for field in ('manifest','agreedSignedExchangeEvidence','nodeAudit'):
            bad=copy.deepcopy(base);bad.pop(field);controls.append(bad)
        for field in gate.FALSE_GATES:
            bad=copy.deepcopy(base);bad[field]=True;controls.append(bad)
        for field in ('fullInputFormalEquivalenceProof','nodeAtomicSnapshotBindingVerified',
                      'nodeResourceSnapshotReplayEquivalent'):
            bad=copy.deepcopy(base);bad[field]=True;controls.append(bad)
        bad=copy.deepcopy(base);bad['manifest']['traceWireSha256']='f'*64
        bad['manifestJcsSha256']=hashlib.sha256(canonicalize(bad['manifest'])).hexdigest();controls.append(bad)
        bad=copy.deepcopy(base);bad['requestLossBoundsHeldInGivenTrace']=1;controls.append(bad)
        for bad in controls:
            with patch.object(gate.previous,'audit_cross_runtime_signed_trace_resource_bytes',return_value=bad):
                self.check(data,False)

    def test_actual_closed_timeout_runner_negative_envelopes(self):
        data=self.timeout(1,True);actual=gate.subprocess.run;captured=[]
        def observe(*args,**kwargs):captured.append(kwargs['input']);return actual(*args,**kwargs)
        with patch.object(gate.subprocess,'run',observe):self.check(data,branch='INTENT_TIMEOUT')
        envelope=json.loads(captured[0]);negatives=[]
        bad=copy.deepcopy(envelope);bad['resourceBundleB64']=None;negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad.pop('expectedInitiatorId');negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['contract']='old-contract';negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['traceB64']+='=';negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['requestDrops']=[[1]];negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['expectedResponderId']=None;negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['pairs'][0].append(None);negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['arrivalHistories'][0][0][1]=[];negatives.append(canonicalize(bad))
        bad=copy.deepcopy(envelope);bad['requestHistories'][0]*=290;negatives.append(canonicalize(bad))
        negatives.extend((b'\xff',b'{"contract":"other",'+captured[0][1:]))
        for raw in negatives:
            process=actual([NODE,str(gate.ROOT/'signed_intent_timeout_node_runner_v1.js')],input=raw,
                capture_output=True,timeout=30,cwd=gate.ROOT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            self.assertEqual(1,process.returncode);self.assertIs(json.loads(process.stdout)['valid'],False)
