"""Fail-closed dual-runtime composition; tests are not qualified host samples."""
import copy
import hashlib
import json
import subprocess
import unittest
from unittest.mock import patch

import cross_runtime_signed_trace_resource_v1 as joint
import local_evidence_bundle_v1 as archive
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from tests import test_signed_trace_resource_evidence_v1 as fixtures

JWS,COSE=fixtures.JWS,fixtures.COSE
NODE=fixtures.exchange_tests.NODE


@unittest.skipUnless(NODE,'Node unavailable; no dual-runtime evidence')
class CrossRuntimeSignedTraceResourceV1Tests(unittest.TestCase):
    records=[]

    def setUp(self):
        self.source=fixtures.SignedTraceResourceEvidenceV1Tests(methodName='runTest')
        self.source.setUp();self.addCleanup(self.source.doCleanups)

    @classmethod
    def setUpClass(cls):cls.records=[]

    @classmethod
    def tearDownClass(cls):
        print('UNIFIED_SIGNED_TRACE_RESOURCE_ASSERTIONS '+json.dumps({
            'assertedCalls':len(cls.records),'acceptedKnown':sum(r['known'] for r in cls.records),
            'acceptedRecovery':sum(r['recovery'] for r in cls.records),'rejected':sum(r['rejected'] for r in cls.records),
            'mockContractControls':sum(r['mock'] for r in cls.records),
            'acceptedRequestBoundFailures':sum(r['qfail'] for r in cls.records),
            'acceptedResponseBoundFailures':sum(r['sfail'] for r in cls.records)}))

    def args(self,q=JWS,s=COSE,reject=False):
        d=self.source.build(q,s,reject)
        raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1])
        return d[:11]+[raw]

    def audit(self,args,wants=True,mock=False):
        r=joint.audit_cross_runtime_signed_trace_resource_bytes(*args)
        self.assertEqual(wants,r['valid'],r['errors'])
        for name in joint.FALSE_GATES:self.assertIs(r[name],False,name)
        self.assertEqual('UNKNOWN',r['remoteResourceOutcome'])
        self.assertFalse(r['nodeAtomicSnapshotBindingVerified']);self.assertFalse(r['nodeResourceSnapshotReplayEquivalent'])
        self.assertFalse(r['fullInputFormalEquivalenceProof'])
        if wants:
            self.assertTrue(r['crossRuntimeAgreementVerified']);self.assertTrue(r['sameInputEvidenceJoinVerified'])
            self.assertEqual(args[-1] is not None,r['pythonSameArchiveReplayVerified'])
            self.assertEqual(hashlib.sha256(canonicalize(r['manifest'])).hexdigest(),r['manifestJcsSha256'])
        else:
            self.assertFalse(r['crossRuntimeAgreementVerified']);self.assertFalse(r['sameInputEvidenceJoinVerified'])
            self.assertFalse(r['localCandidateTerminalDerived']);self.assertIsNone(r['localTraceTerminal'])
            self.assertIsNone(r['localPrefixCandidateTerminal']);self.assertNotIn('manifest',r)
            self.assertNotIn('agreedSignedExchangeEvidence',r)
        self.records.append({'known':wants and args[-1] is not None,'recovery':wants and args[-1] is None,
            'rejected':not wants,'mock':mock,'qfail':wants and not r['requestLossBoundsHeldInGivenTrace'],
            'sfail':wants and not r['responseLossBoundsHeldInGivenTrace']})
        return r

    def test_all_signature_combinations_commit_and_reject(self):
        for q in (JWS,COSE):
            for s in (JWS,COSE):
                for reject in (False,True):self.audit(self.args(q,s,reject))

    def test_pending_commit_recovery_both_formats_and_generated_lost_reply(self):
        for format in (JWS,COSE):
            for count in (3,4):
                for generated in (False,True):
                    d=self.source.build(format,format);arrival=copy.deepcopy(d[5][count-1])
                    self.source.recovery(d,count);d[-1]=None
                    if generated:d[4][-1]=[False];d[5][-1]=arrival;d[6][-1]=[True]
                    r=self.audit(d[:11]+[None]);self.assertEqual('RECOVERY_REQUIRED',r['localTraceTerminal'])
                    self.assertIsNone(r['localPrefixCandidateTerminal'])

    def test_signed_intent_conflict_recovery_is_not_promoted(self):
        for format in (JWS,COSE):
            d=self.source.build(format,format,True);body=copy.deepcopy(json.loads(d[2][1][1])['body'])
            body['reason']='RESOURCE_EPOCH_CHANGED'
            raw=self.source.source.reply(self.source.exchange_args(d),1,d[2][1][0],changes={'body':body})
            d[2][1][1]=raw;d[5][1]=[[d[2][1][0],[raw]]]
            trace=json.loads(d[1]);trace['terminal']='RECOVERY_REQUIRED';trace['resourceEffects']['disposition']='UNKNOWN'
            d[1]=canonicalize(trace);self.source.refresh(d)
            r=self.audit(d[:11]+[None]);self.assertEqual('RECOVERY_REQUIRED',r['localPrefixCandidateTerminal'])

    def test_all_nonselected_arrivals_are_in_same_archive_and_dropped_inputs_are_signed(self):
        d=self.source.build()
        for i in range(4):self.source.extra(d,i)
        raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1]);self.audit(d[:11]+[raw])
        response=json.loads(d[5][0][-1][1][0]);response['createdAt']='2026-09-24T00:00:01Z'
        d[5][0][-1][1]=[canonicalize(response)]
        raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1])
        with patch.object(joint,'_run_node') as runner:self.audit(d[:11]+[raw],False)
        runner.assert_not_called()
        d=self.source.extra(self.source.build(COSE,COSE,True),dropped=True)
        raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1]);self.audit(d[:11]+[raw])
        request=json.loads(d[3][0][-1]);request['createdAt']='2026-09-24T00:00:01Z';d[3][0][-1]=canonicalize(request)
        raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1])
        with patch.object(joint,'_run_node') as runner:self.audit(d[:11]+[raw],False)
        runner.assert_not_called()

    def test_finite_response_and_request_burst_failure_does_not_raise_qualification(self):
        for count in (3,4):
            d=self.source.build();d[3][0]*=count;d[4][0]*=count;d[5][0]*=count;d[6][0]=[True]*(count-1)+[False]
            self.source.refresh(d);raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1])
            r=self.audit(d[:11]+[raw]);self.assertEqual(count==3,r['responseLossBoundsHeldInGivenTrace'])
        d=self.source.build(COSE,COSE)
        for attempt in (2,3,4):
            d[3][0].append(self.source.source.extra(self.source.exchange_args(d),0,attempt));d[4][0].append(True)
        self.source.refresh(d);raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1])
        self.assertFalse(self.audit(d[:11]+[raw])['requestLossBoundsHeldInGivenTrace'])

    def test_missing_node_no_resource_known_and_recovery_with_later_known_archive_fail_closed(self):
        a=self.args();good=self.audit(a)
        with patch.object(joint.shutil,'which',return_value=None):
            r=self.audit(a,False);self.assertTrue(r['pythonAudit']['valid'])
        b=copy.deepcopy(a);b[-1]=None
        with patch.object(joint,'_run_node') as runner:self.audit(b,False)
        runner.assert_not_called()
        d=self.source.build();self.source.recovery(d)
        with patch.object(joint,'_run_node') as runner:self.audit(d[:11]+[a[-1]],False)
        runner.assert_not_called();self.assertTrue(good['crossRuntimeAgreementVerified'])

    def test_equal_children_cannot_agree_on_manifest_for_different_caller_input(self):
        a=self.args();good=self.audit(a);py=copy.deepcopy(good['pythonArchiveAudit']);node=copy.deepcopy(good['nodeAudit'])
        changed=copy.deepcopy(node['manifest']);changed['expectedInitiatorId']='not-the-caller'
        digest=hashlib.sha256(canonicalize(changed)).hexdigest()
        py['signedTraceResourceAudit']['manifest']=changed;py['signedTraceResourceAudit']['manifestJcsSha256']=digest
        node['manifest']=copy.deepcopy(changed);node['manifestJcsSha256']=digest
        with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=py),patch.object(joint,'_run_node',return_value=node):
            r=self.audit(a,False,True)
        self.assertIn('actual private caller inputs',' '.join(r['errors']))

    def test_node_missing_raised_nested_qualification_gates_and_scope_claims_reject(self):
        a=self.args(COSE,COSE);good=self.audit(a);controls=[]
        for name in joint.FALSE_GATES:
            controls.append(dict(good['nodeAudit'],**{name:True}))
            if name in good['nodeAudit']:
                missing=copy.deepcopy(good['nodeAudit']);del missing[name];controls.append(missing)
        nested=copy.deepcopy(good['nodeAudit']);nested['signedExchangeAudit']['historyAudit']['hostEvidenceQualified']=True;controls.append(nested)
        nested=copy.deepcopy(good['nodeAudit']);nested['resourceEvidenceAudit']['archiveSourceAuthenticated']=True;controls.append(nested)
        missing=copy.deepcopy(good['nodeAudit']);del missing['resourceEvidenceAudit']['archiveSourceAuthenticated'];controls.append(missing)
        for field,value in (('atomicSnapshotBindingVerified',True),('nodeResourceSnapshotReplayEquivalent',True),
                ('nodeResourceProjectionBindingVerified',False),('acceptanceScope','wrong-scope')):
            controls.append(dict(good['nodeAudit'],**{field:value}))
        for field in ('offlineReplayVerified','fullPythonAuditEquivalent'):
            changed=copy.deepcopy(good['nodeAudit']);changed['resourceEvidenceAudit'][field]=True;controls.append(changed)
        for control in controls:
            with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=good['pythonArchiveAudit']),patch.object(joint,'_run_node',return_value=control):
                self.audit(a,False,True)

    def test_manifest_exchange_summary_loss_and_child_gate_disagreements_reject(self):
        a=self.args();good=self.audit(a);controls=[dict(good['nodeAudit'],valid=False,errors=['independent rejection'])]
        for name in joint.AGREED_FIELDS:
            changed=copy.deepcopy(good['nodeAudit']);value=changed[name]
            changed[name]=not value if type(value) is bool else 'different' if type(value) is str else None
            controls.append(changed)
        for name in joint.EXCHANGE_FIELDS:
            changed=copy.deepcopy(good['nodeAudit']);value=changed['signedExchangeAudit'][name]
            changed['signedExchangeAudit'][name]=not value if type(value) is bool else 999 if type(value) is int else None
            controls.append(changed)
        for layer in ('traceLossAudit','signedExchangeAudit','resourceEvidenceAudit'):
            changed=copy.deepcopy(good['nodeAudit']);changed[layer]['valid']=False;controls.append(changed)
        for field in ('wireMessageSchemaValidated','resourceCoreReplayed','protocolTimingReplayed','manifestRecomputed'):
            changed=copy.deepcopy(good['nodeAudit']);changed['resourceEvidenceAudit'][field]=False;controls.append(changed)
        changed=copy.deepcopy(good['nodeAudit']);changed['resourceEvidenceAudit']['protocolSummary']['requestLossBoundsHeldInGivenTrace']=False;controls.append(changed)
        for control in controls:
            with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=good['pythonArchiveAudit']),patch.object(joint,'_run_node',return_value=control):
                self.audit(a,False,True)

    def test_python_incomplete_or_qualified_result_cannot_be_promoted_by_good_node(self):
        a=self.args();good=self.audit(a);controls=[]
        for name in joint.FALSE_GATES:
            changed=copy.deepcopy(good['pythonArchiveAudit']);changed[name]=True;controls.append(changed)
        changed=copy.deepcopy(good['pythonArchiveAudit']);changed['sameArchiveSignedTraceResourceReplayVerified']=False;controls.append(changed)
        changed=copy.deepcopy(good['pythonArchiveAudit']);changed['signedTraceResourceAudit']['resourceEvidenceAudit']['hostEvidenceQualified']=True;controls.append(changed)
        changed=copy.deepcopy(good['pythonArchiveAudit']);changed['signedTraceResourceAudit']['atomicSnapshotBindingVerified']=False;controls.append(changed)
        changed=copy.deepcopy(good['pythonArchiveAudit']);del changed['archiveSourceAuthenticated'];controls.append(changed)
        for control in controls:
            with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=control),patch.object(joint,'_run_node',return_value=good['nodeAudit']):
                self.audit(a,False,True)

    def test_private_caller_graph_is_retained_across_python_audit_and_node_dispatch(self):
        d=self.source.extra(self.source.build());raw=archive.export_local_evidence_bundle_bytes(*d[:7],d[-1]);a=d[:11]+[raw]
        normal=self.audit(a);real=joint.python_archive.audit_signed_trace_resource_archive_bytes
        def substitute(*args):
            result=real(*args);response=json.loads(a[5][0][-1][1][0]);response['createdAt']='2026-09-24T00:00:01Z'
            a[5][0][-1][1]=[canonicalize(response)];a[6][0][0]=True;return result
        with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',side_effect=substitute):
            changed=self.audit(a)
        self.assertEqual(normal['manifestJcsSha256'],changed['manifestJcsSha256'])
        with patch.object(joint,'_run_node') as runner:self.audit(a,False)
        runner.assert_not_called()

    def test_runtime_failure_timeout_malformed_output_exit_mismatch_and_preload_removal(self):
        a=self.args();good=self.audit(a);payload=canonicalize(good['nodeAudit'])
        controls=[(9,payload),(1,payload),(0,b'{"valid":false,"errors":[]}'),(0,b'{"valid":true,"valid":true}'),
            (0,b'[]'),(0,b'\xff'),(0,b'x'*(joint.MAX_NODE_OUTPUT_BYTES+1))]
        for code,output in controls:
            with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=good['pythonArchiveAudit']),patch.object(joint.subprocess,'run',return_value=subprocess.CompletedProcess([],code,output,b'diagnostic')):
                self.audit(a,False,True)
        for error in (OSError('runtime unavailable'),subprocess.TimeoutExpired('node',30)):
            with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=good['pythonArchiveAudit']),patch.object(joint.subprocess,'run',side_effect=error):
                self.audit(a,False,True)
        with patch.dict(joint.os.environ,{'NODE_OPTIONS':'--require forbidden-preload.js'}),patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes',return_value=good['pythonArchiveAudit']),patch.object(joint.subprocess,'run',return_value=subprocess.CompletedProcess([],0,payload,b'')) as process:
            self.audit(a,True,True)
        self.assertNotIn('NODE_OPTIONS',process.call_args.kwargs['env']);self.assertFalse(process.call_args.kwargs['shell'])
        envelope=json.loads(process.call_args.kwargs['input'])
        self.assertEqual(a[4],envelope['requestDrops']);self.assertEqual(a[6],envelope['responseDrops'])

    def test_native_input_and_pin_caps_reject_before_any_child_or_process(self):
        a=self.args()
        cases=[]
        for index,values in ((0,(None,'not-bytes',b'x'*(2*1024*1024+1))),
                (1,(None,b'x'*(2*1024*1024+1))),(7,(None,b'x'*(128*1024+1))),
                (11,('not-bytes',b'x'*(archive.MAX_BUNDLE_BYTES+1)))):
            for value in values:b=copy.deepcopy(a);b[index]=value;cases.append(b)
        b=copy.deepcopy(a);b[2]='not-a-native-list';cases.append(b)
        for b in cases:
            with patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes') as child,patch.object(joint,'_run_node') as runner:
                self.audit(b,False)
            child.assert_not_called();runner.assert_not_called()
        for name in joint.PINS:
            with patch.dict(joint.PINS,{name:'0'*64}),patch.object(joint.python_archive,'audit_signed_trace_resource_archive_bytes') as child,patch.object(joint,'_run_node') as runner:
                self.audit(a,False)
            child.assert_not_called();runner.assert_not_called()
