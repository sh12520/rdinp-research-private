"""Actual temporary SQLite model paths with synthetic clock advances; no host experiment."""
import base64
import copy
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import commit_tail_audit_v1 as audit

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
V05=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate'
sys.path.insert(0,str(V05))
fixture=importlib.import_module('tests.test_resource_ledger')
if Path(fixture.__file__).resolve()!=(V05/'tests/test_resource_ledger.py').resolve():
    raise ValueError('unexpected original fixture origin')
OBSERVATIONS=[]


class ObservedConnection:
    """Delegate to real SQLite; advance only the controlled injected clock."""
    def __init__(self,db,clock,write_delay,commit_delay):
        self.db=db;self.clock=clock;self.write_delay=write_delay;self.commit_delay=commit_delay
        self.events={}
    def execute(self,sql,*args,**kwargs):
        if sql.startswith("UPDATE negotiations SET status='CONFIRMED'"):
            self.clock.ns+=self.write_delay
            self.events['stateWriteEnteredServerNs']=self.clock.ns
            result=self.db.execute(sql,*args,**kwargs)
            self.events['stateWriteReturnedServerNs']=self.clock.ns
            return result
        return self.db.execute(sql,*args,**kwargs)
    def commit(self):
        self.events['durableCommitEnteredServerNs']=self.clock.ns
        self.clock.ns+=self.commit_delay
        result=self.db.commit()
        self.events['durableCommitReturnedServerNs']=self.clock.ns
        return result
    def __getattr__(self,name):return getattr(self.db,name)


def exercise(write_delay=0,commit_delay=0,margin=1):
    with tempfile.TemporaryDirectory(prefix='rdinp-local-lease-tail-') as directory:
        clock=fixture.FakeClock();instance=fixture.ledger(Path(directory)/'resource.sqlite',clock)
        try:
            source=fixture.intent();offer=instance.handle_intent(source,'agent-a')
            expiry=instance.snapshot()['negotiations'][0]['leaseUntilServerNs']
            clock.ns=expiry-margin
            checked=instance._checked_clock_ns;reads=[]
            def sampled():
                value=checked();reads.append(value);return value
            observer=ObservedConnection(instance.db,clock,write_delay,commit_delay)
            instance.db=observer
            with patch.object(instance,'_checked_clock_ns',side_effect=sampled):
                receipt=instance.handle_commit(fixture.commit(source,offer),'agent-a')
            assert receipt['status']=='RESOURCE_COMMITTED' and len(reads)==3
            row=dict(recordVersion='RDINP-V05-COMMIT-TAIL-OBSERVATION-V1-CANDIDATE',
                timingDomain='SYNTHETIC_SERVER_LOCAL_MONOTONIC_NS',qualificationStatus=audit.Q,
                receiptStatus=receipt['status'],sourcePhasePlanSha256=audit.PLAN_PIN,
                leaseExpiryServerNs=expiry,finalLeaseCheckServerNs=reads[1],**observer.events)
            raw=json.dumps(row,sort_keys=True,separators=(',',':')).encode()
            result=audit.audit_commit_tail_bytes(fixture.PLAN_RAW,raw,audit.PLAN_PIN,audit.sha(raw))
            observer.db.close()
            # Reopen the actual saved database without altering source or injecting a second effect.
            reopened=fixture.ledger(Path(directory)/'resource.sqlite',clock)
            try:
                replay=reopened.handle_commit(fixture.commit(source,offer,'COMMIT_REPLAY'),'agent-a')
                snapshot=reopened.snapshot();events=reopened.audit()
                assert replay==receipt
                assert snapshot['negotiations'][0]['status']=='CONFIRMED'
                assert sum(e['event']=='COMMIT_APPLIED' for e in events)==1
                invariant=reopened.inspect_invariants()
                assert invariant['valid'] is True and invariant['hostTimingQualified'] is False
                database=reopened.db.serialize()
                record=dict(writeDelayNs=write_delay,commitDelayNs=commit_delay,readMarginNs=margin,
                    observationBase64=base64.b64encode(raw).decode(),observationSha256=audit.sha(raw),
                    commitClockReadSequenceNs=reads,receiptBody=receipt,replayReceiptBody=replay,
                    reopenedLedgerSnapshot=snapshot,reopenedAuditEvents=events,invariantAudit=invariant,
                    databaseSnapshotBase64=base64.b64encode(database).decode(),databaseSnapshotSha256=audit.sha(database),
                    audit=result,durableReopenConfirmed=True,replayBodyUnchanged=True,commitEffectCount=1,
                    currentInvariantAuditValid=True,currentInvariantHostTimingQualified=False,
                    clockAdvancesAreControlledNotMeasured=True,originalSourceModified=False)
                OBSERVATIONS.append(record)
                return row,result
            finally:reopened.close()
        finally:instance.close()


class CommitLeaseTailV1Tests(unittest.TestCase):
    def test_no_tail_strictly_early_control(self):
        row,result=exercise(margin=10)
        self.assertTrue(result['observationAuditValid'])
        self.assertTrue(result['durableCommitCompletedStrictlyBeforeExpiry'])
        self.assertEqual(10,result['observedDurableCommitStrictSlackNs'])

    def test_post_check_pre_state_write_gap_can_cross_or_equal_expiry(self):
        for delay in (1,2):
            with self.subTest(delay=delay):
                row,result=exercise(write_delay=delay)
                self.assertFalse(result['stateWriteCompletedStrictlyBeforeExpiry'])
                self.assertFalse(result['durableCommitCompletedStrictlyBeforeExpiry'])
                self.assertTrue(result['observationAuditValid'])

    def test_state_write_before_expiry_does_not_imply_durable_commit_before_expiry(self):
        for delay in (1,2):
            with self.subTest(delay=delay):
                row,result=exercise(commit_delay=delay)
                self.assertTrue(result['stateWriteCompletedStrictlyBeforeExpiry'])
                self.assertFalse(result['durableCommitCompletedStrictlyBeforeExpiry'])
                self.assertEqual('COUNTEREXAMPLE_FINAL_CHECK_DOES_NOT_ENSURE_DURABLE_COMPLETION',result['classification'])

    def test_clock_jump_before_final_check_still_rejects_in_original_model(self):
        with tempfile.TemporaryDirectory(prefix='rdinp-local-lease-recheck-') as directory:
            clock=fixture.JumpAfterReadClock();instance=fixture.ledger(Path(directory)/'resource.sqlite',clock)
            try:
                source=fixture.intent();offer=instance.handle_intent(source,'agent-a')
                clock.ns=instance.snapshot()['negotiations'][0]['leaseUntilServerNs']-1
                clock.jump_after_next_read_ns=2
                result=instance.handle_commit(fixture.commit(source,offer),'agent-a')
                self.assertEqual('COMMIT_NOT_APPLIED',result['status'])
                self.assertEqual(0,sum(e['event']=='COMMIT_APPLIED' for e in instance.audit()))
            finally:instance.close()

    def test_closed_witness_order_integer_and_context_rejected(self):
        row,_=exercise(margin=10)
        for field,value in (('approved',True),('finalLeaseCheckServerNs',True),
            ('stateWriteEnteredServerNs',-1),('durableCommitReturnedServerNs',audit.MAX+1),
            ('stateWriteReturnedServerNs',row['stateWriteEnteredServerNs']-1),
            ('qualificationStatus','QUALIFIED'),('receiptStatus','COMMIT_NOT_APPLIED'),
            ('sourcePhasePlanSha256','0'*64),('leaseExpiryServerNs',row['finalLeaseCheckServerNs'])):
            changed=copy.deepcopy(row);changed[field]=value;raw=json.dumps(changed).encode()
            self.assertFalse(audit.audit_commit_tail_bytes(fixture.PLAN_RAW,raw,audit.PLAN_PIN,audit.sha(raw))['observationAuditValid'])
        for raw in (b'[]',b'{}',b'\xff',b'{"a":1,"a":2}',b'{"a":NaN}'):
            self.assertFalse(audit.audit_commit_tail_bytes(fixture.PLAN_RAW,raw,audit.PLAN_PIN,audit.sha(raw))['observationAuditValid'])

    def test_external_source_digest_and_generation_required(self):
        row,_=exercise(margin=10);raw=json.dumps(row).encode()
        for index,value in ((0,bytearray(fixture.PLAN_RAW)),(1,raw+b' '),(2,True),(3,None)):
            args=[fixture.PLAN_RAW,raw,audit.PLAN_PIN,audit.sha(raw)];args[index]=value
            self.assertFalse(audit.audit_commit_tail_bytes(*args)['observationAuditValid'])
        plan=fixture.PLAN_RAW+b' '
        self.assertFalse(audit.audit_commit_tail_bytes(plan,raw,audit.sha(plan),audit.sha(raw))['observationAuditValid'])

    def test_positive_observation_never_qualifies_bound_or_host(self):
        _,result=exercise(margin=10)
        for field in ('hostTimingQualified','resourceLeaseProven','executionAuthenticated',
            'qualifiedCommitTailBoundAvailable','fullProtocolQualified','parametersFrozen','formalHostRunAllowed'):
            self.assertIs(result[field],False)
        self.assertTrue(result['observedTailIsNotQualifiedWcet'])
        self.assertFalse(result['clientTerminalClockComparisonPerformed'])


if __name__=='__main__':unittest.main()
