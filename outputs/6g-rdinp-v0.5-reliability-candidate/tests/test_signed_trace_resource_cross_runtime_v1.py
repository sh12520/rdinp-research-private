"""Exact immutable archive comparison plus no-resource raw recovery controls."""
import base64
import copy
import hashlib
import json
import subprocess
import unittest
from unittest.mock import patch

import local_evidence_bundle_v1 as archive
import signed_trace_resource_archive_v1 as replay
import signed_trace_resource_evidence_v1 as joint
from jcs_integer_profile import canonicalize
from negotiation_message import compute_response_digest
from tests import test_signed_trace_resource_evidence_v1 as fixtures

NODE = fixtures.exchange_tests.NODE
JWS, COSE = fixtures.JWS, fixtures.COSE
COMPARE = ('valid', 'localSignedEvidenceChainConsistent', 'allSuppliedMessageSignaturesVerified',
    'suppliedTraceLossBindingVerified', 'suppliedTraceTimeArithmeticConsistent',
    'localResourceCoRecordConsistent', 'requestLossBoundsHeldInGivenTrace', 'responseLossBoundsHeldInGivenTrace',
    'localTraceTerminal', 'localPrefixCandidateTerminal', 'localCandidateTerminalDerived',
    'manifest', 'manifestJcsSha256', 'remoteResourceOutcome', 'signatureScope')


@unittest.skipUnless(NODE, 'Node unavailable; no independent signed trace/resource evidence')
class SignedTraceResourceCrossRuntimeV1Tests(unittest.TestCase):
    records = []

    def setUp(self):
        self.source = fixtures.SignedTraceResourceEvidenceV1Tests(methodName='runTest')
        self.source.setUp()
        self.addCleanup(self.source.doCleanups)

    @classmethod
    def setUpClass(cls):
        cls.records = []

    @classmethod
    def tearDownClass(cls):
        print('SIGNED_TRACE_RESOURCE_COMPARISONS ' + json.dumps({
            'cases': len(cls.records), 'accepted': sum(r['accepted'] for r in cls.records),
            'rejected': sum(not r['accepted'] for r in cls.records),
            'sameArchiveCases': sum(r['sameArchive'] for r in cls.records),
            'rawRecoveryCases': sum(not r['sameArchive'] for r in cls.records),
            'acceptedRequestBoundFailures': sum(r['qBoundFailure'] for r in cls.records),
            'acceptedResponseBoundFailures': sum(r['sBoundFailure'] for r in cls.records)}))

    def raw_archive(self, data):
        return archive.export_local_evidence_bundle_bytes(*data[:7], data[-1])

    def nodes(self, cases, bundles, hook=''):
        b64 = lambda raw: base64.b64encode(raw).decode()
        payload = []
        for a, bundle in zip(cases, bundles):
            payload.append([b64(a[0]), b64(a[1]), [[b64(q), None if s is None else b64(s)] for q,s in a[2]],
                [[b64(q) for q in h] for h in a[3]], a[4],
                [[[b64(q), [b64(s) for s in replies]] for q,replies in h] for h in a[5]], a[6],
                b64(a[7]), *a[8:11], None if bundle is None else b64(bundle)])
        module = str(joint.ROOT / 'signed_trace_resource_evidence_node_v1.js')
        code = "const fs=require('node:fs'),p=JSON.parse(fs.readFileSync(0,'utf8')),v=require(%s);%s;const b=s=>Buffer.from(s,'base64');process.stdout.write(JSON.stringify(p.map(a=>v.auditSignedTraceResourceEvidence(b(a[0]),b(a[1]),a[2].map(([q,s])=>[b(q),s===null?null:b(s)]),a[3].map(h=>h.map(b)),a[4],a[5].map(h=>h.map(([q,s])=>[b(q),s.map(b)])),a[6],b(a[7]),...a.slice(8,11),a[11]===null?null:b(a[11])))));" % (json.dumps(module), hook)
        process = subprocess.run([NODE, '-e', code], input=json.dumps(payload).encode(),
            capture_output=True, timeout=60, cwd=joint.ROOT)
        self.assertEqual(0, process.returncode, process.stderr.decode())
        return json.loads(process.stdout)

    def checks(self, cases, wants, bundles=None):
        # Known cases feed exactly one archive to BOTH engines; never independently
        # audit the live source DB and claim it is the same archived read version.
        if bundles is None:
            bundles = [None if a[-1] is None else self.raw_archive(a) for a in cases]
        py = []
        for a, bundle in zip(cases, bundles):
            if bundle is None:
                result = joint.audit_signed_trace_resource_evidence_bytes(*a)
            else:
                image = lambda value: tuple(image(v) for v in value) if type(value) in (list,tuple) else value
                self.assertEqual(image(a[:7]), image(archive._inputs(json.loads(bundle))))
                outer = replay.audit_signed_trace_resource_archive_bytes(bundle, *a[7:11])
                for name in joint.FALSE_GATES:
                    self.assertIs(outer[name], False, name)
                result = outer['signedTraceResourceAudit'] or outer
                self.assertEqual(outer['valid'], result['valid'])
            py.append(result)
        nodes = self.nodes(cases, bundles)
        expected = wants if type(wants) is list else [wants]*len(cases)
        self.assertEqual(expected, [r['valid'] for r in py], [r['errors'] for r in py])
        self.assertEqual(expected, [r['valid'] for r in nodes], [r['errors'] for r in nodes])
        for a,b,p,n,want in zip(cases,bundles,py,nodes,expected):
            for name in joint.FALSE_GATES:
                self.assertIs(p[name], False, name); self.assertIs(n[name], False, name)
            self.assertFalse(n['atomicSnapshotBindingVerified'])  # Node does not run SQLite.
            self.assertFalse(n['nodeResourceSnapshotReplayEquivalent'])
            if want:
                for name in COMPARE:
                    self.assertEqual(p.get(name), n.get(name), name)
                self.assertEqual(b is not None, n['nodeResourceProjectionBindingVerified'])
            else:
                for r in (p,n):
                    self.assertFalse(r.get('localCandidateTerminalDerived', False))
                    self.assertIsNone(r.get('localPrefixCandidateTerminal'))
                    self.assertNotIn('manifest', r)
            self.records.append({'accepted':want,'sameArchive':b is not None,
                'qBoundFailure':want and not p['requestLossBoundsHeldInGivenTrace'],
                'sBoundFailure':want and not p['responseLossBoundsHeldInGivenTrace']})
        return py, nodes

    def test_all_signature_combinations_known_commit_reject_same_archive(self):
        cases = [self.source.build(q,s,reject) for q in (JWS,COSE) for s in (JWS,COSE) for reject in (False,True)]
        dumps = [list(a[-1].db.iterdump()) for a in cases]
        self.checks(cases, True)
        self.assertEqual(dumps, [list(a[-1].db.iterdump()) for a in cases])

    def test_all_arrived_nonselected_attempts_in_every_phase_and_reordering(self):
        cases = []
        for format in (JWS,COSE):
            data = self.source.build(format, format)
            for i in range(4):
                self.source.extra(data, i)
                data[5][i].reverse(); data[6][i].reverse()
            cases.append(data)
        self.checks(cases, True)

    def test_finite_loss_bounds_false_are_not_evidence_invalidity(self):
        cases = []
        for count in (3,4):
            data = self.source.build()
            data[3][0] *= count; data[4][0] *= count; data[5][0] *= count
            data[6][0] = [True]*(count-1)+[False]
            cases.append(self.source.refresh(data))
        data = self.source.build(COSE,COSE)
        for attempt in (2,3,4):
            data[3][0].append(self.source.source.extra(self.source.exchange_args(data),0,attempt)); data[4][0].append(True)
        cases.append(self.source.refresh(data))
        py,_ = self.checks(cases, True)
        self.assertTrue(py[0]['responseLossBoundsHeldInGivenTrace'])
        self.assertFalse(py[1]['responseLossBoundsHeldInGivenTrace'])
        self.assertFalse(py[2]['requestLossBoundsHeldInGivenTrace'])

    def test_pending_commit_with_dropped_request_or_generated_lost_reply_stays_unknown(self):
        cases = []
        for format in (JWS,COSE):
            for count in (3,4):
                for generated in (False,True):
                    data = self.source.build(format,format)
                    arrival = copy.deepcopy(data[5][count-1])
                    self.source.recovery(data,count); data[-1]=None
                    if generated:
                        data[4][-1]=[False]; data[5][-1]=arrival; data[6][-1]=[True]
                    cases.append(data)
        py,_ = self.checks(cases, True)
        self.assertTrue(all(r['localPrefixCandidateTerminal'] is None and r['remoteResourceOutcome']=='UNKNOWN' for r in py))

    def test_signed_intent_conflict_recovery_is_not_resource_reject(self):
        cases = []
        for format in (JWS,COSE):
            data = self.source.build(format,format,True)
            response = json.loads(data[2][1][1]); response['body']['reason']='RESOURCE_EPOCH_CHANGED'
            response['body']['decisionDigest']=compute_response_digest(response)
            raw = self.source.fixture.sign(response,format,'trace-cross-conflict-'+format)
            data[2][1][1]=raw; data[5][1][0][1]=[raw]
            trace=json.loads(data[1]);trace['terminal']='RECOVERY_REQUIRED';trace['resourceEffects']['disposition']='UNKNOWN'
            data[1]=canonicalize(trace);data[-1]=None;self.source.refresh(data);cases.append(data)
        self.checks(cases,True)

    def test_legacy_export_cannot_hide_invalid_signed_reply_or_dropped_request(self):
        cases=[]
        for format in (JWS,COSE):
            data=self.source.extra(self.source.build(format,format))
            response=json.loads(data[5][0][-1][1][0]);response['createdAt']='2026-09-24T00:00:01Z'
            data[5][0][-1][1]=[canonicalize(response)];cases.append(data)
            data=self.source.extra(self.source.build(format,format,True),dropped=True)
            request=json.loads(data[3][0][-1]);request['createdAt']='2026-09-24T00:00:01Z'
            data[3][0][-1]=canonicalize(request);cases.append(data)
        self.checks(cases,False)

    def test_wrong_caller_ids_and_keys_and_trace_recovery_negative_controls(self):
        known=self.source.build(); bundle=self.raw_archive(known)
        cases=[]
        for index in (8,9,10):
            data=copy.deepcopy(known[:-1])+[known[-1]];data[index]='wrong-caller-id';cases.append(data)
        for mode in ('wrong-key','empty-roster','duplicate-binding'):
            data=copy.deepcopy(known[:-1])+[known[-1]];roster=json.loads(data[7])
            if mode=='wrong-key':roster['bindings'][0]['publicKeySpkiPem']=roster['bindings'][-1]['publicKeySpkiPem']
            elif mode=='empty-roster':roster['bindings']=[]
            else:roster['bindings'].append(copy.deepcopy(roster['bindings'][0]))
            data[7]=canonicalize(roster);cases.append(data)
        self.checks(cases,False,[bundle]*len(cases))
        recovery=self.source.recovery(self.source.build(COSE,COSE));recovery[-1]=None
        cases=[]
        for mode in ('digest','count','response-lost','request-delivered','invalid-bit','known-promotion'):
            data=copy.deepcopy(recovery);trace=json.loads(data[1])
            if mode=='digest':trace['phases'][0]['responseDigest']='b'*64
            elif mode=='count':trace['phases'][0]['requestAttemptsSent']=2
            elif mode=='response-lost':data[6][0]=[True]
            elif mode=='request-delivered':data[4][-1]=[False]
            elif mode=='invalid-bit':data[4][-1]=[1]
            else:trace['terminal']='RESOURCE_COMMITTED'
            data[1]=canonicalize(trace);cases.append(data)
        self.checks(cases,False)

    def test_node_same_archive_binding_and_no_later_snapshot_promotion(self):
        data=self.source.build(); raw=self.raw_archive(data)
        variants=[]
        for mode in ('pretty-trace','drop-label','missing-archive','roster'):
            a=copy.deepcopy(data[:-1])+[data[-1]]
            if mode=='pretty-trace':a[1]=json.dumps(json.loads(a[1]),indent=2).encode()
            elif mode=='drop-label':a[6][0]=[True]
            elif mode=='roster':a[7]=canonicalize({'contract':'wrong','bindings':[]})
            variants.append(a)
        outputs=self.nodes(variants,[raw,raw,None,raw])
        self.assertTrue(all(not r['valid'] and 'manifest' not in r for r in outputs))
        recovered=self.source.recovery(self.source.build(COSE,COSE));recovered[-1]=None
        result=self.nodes([recovered],[raw])[0]
        self.assertFalse(result['valid']);self.assertIn('recovery requires null',' '.join(result['errors']))

    def test_pin_drift_fail_closed_in_both_implementations(self):
        data=self.source.build();raw=self.raw_archive(data)
        for name in replay.PINS:
            with patch.dict(replay.PINS,{name:'0'*64}):
                result=replay.audit_signed_trace_resource_archive_bytes(raw,*data[7:11])
                self.assertFalse(result['valid']);self.assertIsNone(result['archiveAudit'])
        hook="const real=fs.readFileSync,names=Object.keys(v.PINS);global.pinChecks=names.map(name=>{fs.readFileSync=function(file,...rest){return String(file).replaceAll(String.fromCharCode(92),'/').endsWith(name)?Buffer.from('drift'):real.call(this,file,...rest);};const r=v.auditSignedTraceResourceEvidence();fs.readFileSync=real;return r;});"
        # Separate native API pin controls; not same-input acceptance comparisons.
        module=str(joint.ROOT/'signed_trace_resource_evidence_node_v1.js')
        code="const fs=require('node:fs'),v=require(%s);%s;process.stdout.write(JSON.stringify(global.pinChecks));"%(json.dumps(module),hook)
        process=subprocess.run([NODE,'-e',code],capture_output=True,timeout=60,cwd=joint.ROOT)
        self.assertEqual(0,process.returncode,process.stderr.decode())
        outputs=json.loads(process.stdout)
        self.assertTrue(outputs)
        for result in outputs:
            self.assertFalse(result['valid']);self.assertIsNone(result['signedExchangeAudit'])
            self.assertIn('unreviewed',' '.join(result['errors']))

    def test_source_snapshot_changes_cannot_be_combined_with_archived_success(self):
        data=self.source.extra(self.source.build())
        raw=self.raw_archive(data)
        data[-1].db.execute("DELETE FROM request_attempts WHERE phase_id='INTENT_INITIAL' AND message_attempt=2")
        data[-1].db.commit()
        current=joint.audit_signed_trace_resource_evidence_bytes(*data)
        self.assertFalse(current['valid'])
        # Both engines read snapshot A from the SAME bytes. Neither audits the
        # now-different live source B and labels it the archived snapshot A.
        self.checks([data],True,[raw])
        with self.assertRaisesRegex(ValueError,'captured evidence rejected'):
            self.raw_archive(data)

    def test_resealed_archive_corruption_is_not_repaired_by_valid_signatures(self):
        data=self.source.extra(self.source.build())
        original=json.loads(self.raw_archive(data));bundles=[]
        for mode in ('missing-attempt','missing-apply-event','capacity'):
            b=copy.deepcopy(original)
            if mode=='missing-attempt':
                b['ledgerSnapshot']['request_attempts']=[r for r in b['ledgerSnapshot']['request_attempts'] if r[2]!='INTENT_INITIAL' or r[3]!=2]
            elif mode=='missing-apply-event':
                b['ledgerSnapshot']['audit']=[r for r in b['ledgerSnapshot']['audit'] if r[2]!='COMMIT_APPLIED']
            else:b['ledgerSnapshot']['metadata'][0][1]=1
            b['bundleJcsSha256']=archive._bundle_digest(b)
            bundles.append(canonicalize(b))
        self.checks([data]*len(bundles),False,bundles)

    def test_node_private_buffers_and_drop_lists_cannot_be_replaced_after_signature_audit(self):
        data=self.source.extra(self.source.build());raw=self.raw_archive(data)
        normal=self.nodes([data],[raw])[0]
        gate=str(joint.ROOT/'signed_client_exchanges_node_v1.js')
        hook="const sg=require(%s),original=v.auditSignedTraceResourceEvidence,verify=sg.auditSignedClientExchanges;v.auditSignedTraceResourceEvidence=function(...a){sg.auditSignedClientExchanges=function(...inner){const r=verify(...inner);a[5][0][1][1][0].fill(0);a[6][0][0]=true;return r;};let first;try{first=original(...a);}finally{sg.auditSignedClientExchanges=verify;}first.callerMutationReAudit=original(...a);return first;};"%json.dumps(gate)
        changed=self.nodes([data],[raw],hook)[0]
        self.assertTrue(normal['valid']);self.assertTrue(changed['valid'],changed['errors'])
        self.assertEqual(normal['manifest'],changed['manifest'])
        self.assertEqual(normal['manifestJcsSha256'],changed['manifestJcsSha256'])
        self.assertFalse(changed['callerMutationReAudit']['valid'])
        self.assertNotIn('manifest',changed['callerMutationReAudit'])
