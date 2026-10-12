"""Read-only byte/SQLite state verification of saved synthetic vectors, not timing qualification."""
import ast
import base64
import hashlib
import json
import re
import sqlite3
from datetime import datetime,timezone
from pathlib import Path
import commit_tail_audit_v1 as audit

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def pins_match(pins,base=ROOT,substitutions=None):
    substitutions={} if substitutions is None else substitutions
    for path,digest in pins.items():
        target=(ROOT/substitutions[path]) if path in substitutions else ((ROOT/path) if path.startswith('outputs/') else (base/path))
        assert sha(target.read_bytes())==digest,path
    return len(pins)


def main():
    report=json.loads((HERE/'test-report-v1-20261008.json').read_bytes())
    pins_match(report['sha256'])
    raw=(ROOT/report['finalRun']['path']).read_bytes();assert sha(raw)==report['finalRun']['sha256']
    run=json.loads(raw)
    assert (run['testsRun'],run['failures'],run['errors'],run['skipped'],run['exitCode'])==(7,0,0,0,0)
    assert run['sourceSha256Before']==run['sourceSha256After'] and run['sourceHashesUnchanged'] is True
    number=pins_match(run['sourceSha256Before']);assert number==192
    assert all(value is False for value in report['qualification'].values())
    checkpoint=report['preservedCheckpoint']
    old=json.loads((ROOT/checkpoint['path']).read_bytes())
    assert old['sourceSha256Before']==old['sourceSha256After']
    substitutions={checkpoint['changedTestSourcePath']:checkpoint['originalTestSnapshotPath']}
    old_count=pins_match(old['sourceSha256Before'],substitutions=substitutions)
    plan=(ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/examples/b2-four-phase-shared-clock-candidate.json').read_bytes()
    assert sha(plan)==audit.PLAN_PIN
    observations=run['syntheticSqliteObservations'];assert len(observations)==8
    hashes=set();counterexamples=0;durable_only=0;state_late=0;strict_equal=0
    for item in observations:
        witness=base64.b64decode(item['observationBase64'],validate=True)
        assert base64.b64encode(witness).decode()==item['observationBase64']
        assert sha(witness)==item['observationSha256'];hashes.add(sha(witness))
        row=json.loads(witness)
        result=audit.audit_commit_tail_bytes(plan,witness,audit.PLAN_PIN,sha(witness))
        assert result==item['audit'] and result['observationAuditValid'] is True
        assert row['finalLeaseCheckServerNs']==item['commitClockReadSequenceNs'][1]
        assert item['receiptBody']==item['replayReceiptBody']
        assert item['invariantAudit']['valid'] is True
        assert item['invariantAudit']['hostTimingQualified'] is False
        database=base64.b64decode(item['databaseSnapshotBase64'],validate=True)
        assert base64.b64encode(database).decode()==item['databaseSnapshotBase64']
        assert sha(database)==item['databaseSnapshotSha256']
        db=sqlite3.connect(':memory:')
        try:
            db.deserialize(database)
            assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            entries=db.execute('SELECT status,lease_until_ns,receipt_body FROM negotiations').fetchall()
            assert len(entries)==1 and entries[0][0]=='CONFIRMED'
            assert entries[0][1]==row['leaseExpiryServerNs']
            assert json.loads(entries[0][2])==item['receiptBody']
            raw_events=db.execute('SELECT seq,at_ns,event,neg_id,details FROM audit ORDER BY seq').fetchall()
            events=[dict(seq=s,atServerNs=t,event=e,negotiationId=n,details=json.loads(d)) for s,t,e,n,d in raw_events]
            # Compare every raw audit field, not just count or event names.
            saved=item['reopenedAuditEvents']
            assert saved==events
            assert sum(entry['event']=='COMMIT_APPLIED' for entry in events)==item['commitEffectCount']==1
            rows=db.execute('SELECT neg_id,status,cpu,bw,reservation_id,fencing_token,reserved_epoch,lease_until_ns FROM negotiations ORDER BY neg_id').fetchall()
            meta=db.execute('SELECT physical_cpu,physical_bw,admission_cpu,admission_bw,epoch,next_token FROM metadata WHERE id=1').fetchone()
            used=db.execute("SELECT COALESCE(SUM(cpu),0),COALESCE(SUM(bw),0) FROM negotiations WHERE status IN ('RESERVED','CONFIRMED')").fetchone()
            snapshot=dict(physical=dict(cpuMilli=meta[0],bandwidthKbps=meta[1]),
                admission=dict(cpuMilli=meta[2],bandwidthKbps=meta[3]),resourceEpoch=meta[4],nextFencingToken=meta[5],
                used=dict(cpuMilli=used[0],bandwidthKbps=used[1]),negotiations=[dict(zip(
                    ('negotiationId','status','cpuMilli','bandwidthKbps','reservationId','fencingToken','reservedEpoch','leaseUntilServerNs'),r)) for r in rows])
            assert snapshot==item['reopenedLedgerSnapshot']
        finally:db.close()
        if not result['durableCommitCompletedStrictlyBeforeExpiry']:
            counterexamples+=1
            if result['stateWriteCompletedStrictlyBeforeExpiry']:durable_only+=1
            else:state_late+=1
            if result['observedDurableCommitStrictSlackNs']==0:strict_equal+=1
        assert all(result[field] is False for field in ('hostTimingQualified','resourceLeaseProven','executionAuthenticated',
            'qualifiedCommitTailBoundAvailable','fullProtocolQualified','parametersFrozen','formalHostRunAllowed'))
    assert (len(hashes),counterexamples,durable_only,state_late,strict_equal)==(5,4,2,2,2)
    tree=ast.parse((HERE/'test_commit_tail_v1.py').read_text(encoding='utf-8'))
    methods=[n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    assert len(methods)==7
    previous_path=ROOT/'outputs/rdinp-v3b0-v05-domain-compatibility-candidate-v1/validation-v1-20261008.json'
    previous=json.loads(previous_path.read_bytes());previous_number=pins_match(previous['artifactsAndIndexSha256'])
    assert previous_number==14
    manifest=json.loads((ROOT/'outputs/rdinp-v3b0-d7-local-regression-candidate-v1/source-manifest-v1-20261008.json').read_bytes())
    history=[]
    for entry in manifest['historyReports']:
        source=ROOT/entry['path'];assert sha(source.read_bytes())==entry['sha256']
        value=json.loads(source.read_bytes());pins=value.get('sha256',value.get('artifactsSha256'))
        count=pins_match(pins,source.parent);assert count==entry['sourcePinCount']
        history.append(dict(path=entry['path'],pins=count,unchanged=True))
    owner=json.loads((ROOT/'outputs/rdinp-v3b0-owner-decision-intake-v2-20260924.json').read_bytes())
    flags={f:owner[f] for f in ('approved','protocolDecisionFrozen','formalHostRunAllowed')}
    assert all(value is False for value in flags.values())
    links=[]
    index=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate/PROTOCOL-CONFORMANCE-INDEX-v23-20261008.md'
    for doc in (HERE/'README.md',index):
        for link in re.findall(r'\]\(([^)]+)\)',doc.read_text(encoding='utf-8')):
            path=(doc.parent/link).resolve();assert path.is_file(),link;links.append(path.relative_to(ROOT).as_posix())
    artifacts={path.relative_to(ROOT).as_posix():sha(path.read_bytes()) for path in HERE.rglob('*') if path.is_file() and path.name!='validation-v1-20261008.json'}
    artifacts[index.relative_to(ROOT).as_posix()]=sha(index.read_bytes())
    out=dict(recordVersion='RDINP-V05-COMMIT-TAIL-POSTSAVE-VALIDATION-V1',validatedAtUtc=datetime.now(timezone.utc).isoformat(),
        qualificationStatus=audit.Q,passed=True,errors=[],sourcePinsVerified=number,checkpointPinsVerifiedWithOriginalTestSnapshot=old_count,
        completeSqliteSnapshotsVerified=8,distinctTimingWitnesses=5,counterexamples=4,stateWriteBoundaryOrLate=2,durableOnlyBoundaryOrLate=2,
        exactExpiryCases=2,testAstMethods=7,previousDomainArtifactsVerified=previous_number,
        historicalPreservationChecks=history,markdownReferences=links,owner=flags,artifactsAndIndexSha256=artifacts,
        fullGoalComplete=False,resourceLeaseProven=False,hostTimingQualified=False,remoteOrEndpointRun=False)
    print(json.dumps(out,sort_keys=True,separators=(',',':')))


if __name__=='__main__':main()
