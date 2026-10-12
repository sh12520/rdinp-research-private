"""Arithmetic classification of synthetic single-server commit observations, not WCET."""
import hashlib
import json

MAX=9007199254740991
PLAN_PIN='c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb'
Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'
TIMES=('leaseExpiryServerNs','finalLeaseCheckServerNs','stateWriteEnteredServerNs',
       'stateWriteReturnedServerNs','durableCommitEnteredServerNs','durableCommitReturnedServerNs')
FIELDS=set(TIMES)|{'recordVersion','timingDomain','qualificationStatus','receiptStatus','sourcePhasePlanSha256'}


def sha(raw):return hashlib.sha256(raw).hexdigest()


def parse(raw):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,
        parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))


def audit_commit_tail_bytes(phase_plan_raw,observation_raw,expected_phase_plan_sha256,expected_observation_sha256):
    out=dict(recordVersion='RDINP-V05-COMMIT-TAIL-AUDIT-V1-CANDIDATE',qualificationStatus=Q,
        observationAuditValid=False,errors=[],hostTimingQualified=False,resourceLeaseProven=False,
        executionAuthenticated=False,qualifiedCommitTailBoundAvailable=False,fullProtocolQualified=False,
        parametersFrozen=False,formalHostRunAllowed=False)
    try:
        for raw,digest in ((phase_plan_raw,expected_phase_plan_sha256),(observation_raw,expected_observation_sha256)):
            if type(raw) is not bytes or not 0<len(raw)<=2097152:raise ValueError('bounded exact bytes required')
            if type(digest) is not str or digest!=sha(raw):raise ValueError('external byte digest mismatch')
        if expected_phase_plan_sha256!=PLAN_PIN:raise ValueError('unreviewed phase-plan generation')
        plan=parse(phase_plan_raw);row=parse(observation_raw)
        if type(row) is not dict or set(row)!=FIELDS:raise ValueError('exact closed observation fields required')
        constants={'recordVersion':'RDINP-V05-COMMIT-TAIL-OBSERVATION-V1-CANDIDATE',
            'timingDomain':'SYNTHETIC_SERVER_LOCAL_MONOTONIC_NS','qualificationStatus':Q,
            'receiptStatus':'RESOURCE_COMMITTED','sourcePhasePlanSha256':PLAN_PIN}
        if any(row[key]!=value for key,value in constants.items()):raise ValueError('fixed synthetic observation context required')
        if any(type(row[f]) is not int or not 0<=row[f]<=MAX for f in TIMES):raise ValueError('safe nonnegative integer timestamps required')
        events=[row[f] for f in TIMES[1:]]
        if events!=sorted(events):raise ValueError('single-server observed event order violated')
        expiry=row[TIMES[0]];check=events[0];state=events[2];durable=events[-1]
        if check>=expiry:raise ValueError('committed observation must bind a passing final lease check')
        out.update(observationAuditValid=True,sourceBindings={'phasePlanSha256':sha(phase_plan_raw),'observationSha256':sha(observation_raw)},
            observedReadMarginNs=expiry-check,observedCheckToStateWriteReturnNs=state-check,
            observedCheckToDurableCommitReturnNs=durable-check,
            stateWriteCompletedStrictlyBeforeExpiry=state<expiry,
            durableCommitCompletedStrictlyBeforeExpiry=durable<expiry,
            observedStateWriteStrictSlackNs=expiry-state,observedDurableCommitStrictSlackNs=expiry-durable,
            classification=('OBSERVED_COMMIT_RETURNS_BEFORE_EXPIRY' if durable<expiry else
                'COUNTEREXAMPLE_FINAL_CHECK_DOES_NOT_ENSURE_DURABLE_COMPLETION'),
            observedTailIsNotQualifiedWcet=True,clientTerminalClockComparisonPerformed=False,
            sourceLeaseMs=plan['resourceLeaseMs'],sourceLeaseProofStatus=plan['resourceLeaseProofStatus'])
    except (ValueError,KeyError,UnicodeError,TypeError) as exc:out['errors']=[str(exc)]
    return out
