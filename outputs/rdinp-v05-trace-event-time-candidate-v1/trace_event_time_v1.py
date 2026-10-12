"""Caller-provided shared-origin timeline joined to indexed flow/loss and trace.

Not a clock attestor, first-response latch, capture verifier, or resource ledger.
"""
import importlib
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LOSS_SOURCE=ROOT/'outputs/rdinp-v05-indexed-flow-loss-candidate-v1/indexed_flow_loss_v1.py'
LOSS_PIN='478b903b4f288b6a1ffaff1ac8a6130fa672ab562e4474e0e9fb1e654dc2c6d4'
sys.path.insert(0,str(LOSS_SOURCE.parent))
loss_api=importlib.import_module('indexed_flow_loss_v1')
if Path(loss_api.__file__).resolve()!=LOSS_SOURCE.resolve():raise ValueError('unexpected indexed-loss module origin')
sha,decode=loss_api.sha,loss_api.decode
Q,PLAN_PIN=loss_api.Q,loss_api.PLAN_PIN
FALSE=loss_api.FALSE+('sharedClockProvenanceVerified','firstEligibleResponseSelectedVerified')
MAX_SAFE=9007199254740991
TRACE_SOURCE=loss_api.V05/'negotiation_trace_transcript.py'
trace_api=importlib.import_module('negotiation_trace_transcript')
if Path(trace_api.__file__).resolve()!=TRACE_SOURCE.resolve():raise ValueError('unexpected trace auditor origin')


def check_dependencies():
    if sha(LOSS_SOURCE.read_bytes())!=LOSS_PIN:raise ValueError('indexed-loss dependency pin drift')
    loss_api.check_dependencies()


def integer(value,label):
    if type(value) is not int or not 0<=value<=MAX_SAFE:raise ValueError(label+' requires a nonnegative safe integer')
    return value


def times(value,size,label,nullable=False):
    if type(value) is not list or len(value)!=size:raise ValueError('one '+label+' per supplied event required')
    for item in value:
        if item is None and nullable:continue
        integer(item,label)
    return value


def audit_trace_event_time_bytes(plan_raw,flow_raw,loss_raw,trace_raw,timeline_raw,
        expected_plan_sha256,expected_flow_sha256,expected_loss_sha256,expected_trace_sha256,expected_timeline_sha256):
    """Ten mandatory raw/digest inputs. Consistency and observed assumptions remain separate."""
    out=dict({key:False for key in FALSE},recordVersion='RDINP-V05-TRACE-EVENT-TIME-AUDIT-V1-CANDIDATE',
        qualificationStatus=Q,traceEventTimeAuditValid=False,selectedEventTimeJoined=False,errors=[])
    try:
        check_dependencies()
        raws=(plan_raw,flow_raw,loss_raw,trace_raw,timeline_raw)
        digests=(expected_plan_sha256,expected_flow_sha256,expected_loss_sha256,expected_trace_sha256,expected_timeline_sha256)
        for raw,digest,limit in zip(raws,digests,(16777216,67108864,1048576,16777216,1048576)):
            if type(raw) is not bytes or not 0<len(raw)<=limit:raise ValueError('bounded exact source bytes required')
            if type(digest) is not str or sha(raw)!=digest:raise ValueError('external source digest mismatch')
        if expected_plan_sha256!=PLAN_PIN:raise ValueError('unreviewed phase-plan generation')
        plan,timeline=decode(plan_raw),decode(timeline_raw)
        fields={'recordVersion','qualificationStatus','sourcePhasePlanSha256','negotiationFlowSha256',
            'indexedLossRecordSha256','traceSha256','timingDomain','clockOriginId','phases'}
        if type(timeline) is not dict or set(timeline)!=fields:raise ValueError('exact closed event timeline fields required')
        if (timeline['recordVersion']!='RDINP-V05-TRACE-EVENT-TIME-V1-CANDIDATE' or timeline['qualificationStatus']!=Q or
                timeline['timingDomain']!='SHARED_MONOTONIC_CANDIDATE' or plan['timingDomain']!=timeline['timingDomain']):
            raise ValueError('fixed synthetic shared-origin timeline context required')
        for field,digest in zip(('sourcePhasePlanSha256','negotiationFlowSha256','indexedLossRecordSha256','traceSha256'),digests[:4]):
            if timeline[field]!=digest:raise ValueError('timeline source digest differs from exact external bytes')
        if type(timeline['clockOriginId']) is not str or not 1<=len(timeline['clockOriginId'])<=128:
            raise ValueError('bounded caller-declared clockOriginId required')
        loss=loss_api.audit_indexed_flow_loss_bytes(plan_raw,flow_raw,loss_raw,*digests[:3])
        if not loss['indexedFlowLossAuditValid']:raise ValueError('indexed loss join rejected: '+'; '.join(loss['errors']))
        flow=decode(flow_raw);trace=decode(trace_raw);pairs=[];histories=[];phases=[]
        for row in flow['phases']:
            phase=decode(loss_api.flow_api.flow_bytes(row['flowBase64']));phases.append(phase)
            mapping=phase['arrivalResponseMappings'][row['selectedArrivalIndex']]
            exact=loss_api.flow_api.phase_link.exact_b64
            pairs.append((exact(mapping['requestBase64']),exact(mapping['responseBase64'])))
            histories.append([exact(value) for value in phase['initiatorEgress']])
        bound=trace_api.audit_trace_transcript_attempt_histories_bytes(plan_raw,trace_raw,pairs,histories)
        if not bound['valid']:raise ValueError('original trace/history join rejected: '+'; '.join(bound['errors']))
        if type(timeline['phases']) is not list or len(timeline['phases'])!=len(phases):
            raise ValueError('one timeline row per provided complete phase required')
        joins=[]
        for ordinal,(row,phase,traced,event_join) in enumerate(zip(timeline['phases'],phases,trace['phases'],loss['phaseEventJoins'])):
            keys={'phaseId','requestSendAtMs','arrivalAtMs','responseSendAtMs','responseReceiveAtMs'}
            if type(row) is not dict or set(row)!=keys:raise ValueError('exact closed phase timeline fields required')
            if row['phaseId']!=traced['phaseId']:raise ValueError('timeline phase order differs from trace')
            policy=plan['phases'][ordinal];start=traced['startMs'];completed=traced['completedAtMs']
            qs=times(row['requestSendAtMs'],len(phase['initiatorEgress']),'requestSendAtMs')
            arrivals=times(row['arrivalAtMs'],len(phase['arrivalResponseMappings']),'arrivalAtMs')
            sends=times(row['responseSendAtMs'],len(phase['responderEgress']),'responseSendAtMs')
            receives=times(row['responseReceiveAtMs'],len(phase['responderEgress']),'responseReceiveAtMs',True)
            if qs!=sorted(qs) or sends!=sorted(sends):raise ValueError('provided request/response send indices are not chronological')
            if any(not start<=time<=completed for time in qs):raise ValueError('request send outside traced active phase')
            request_rows=[]
            for item,time in zip(event_join['requestEventRows'],qs):
                request_rows.append(dict(item,sendAtMs=time))
            response_rows=[];durations=[]
            for item in event_join['responseEventRows']:
                index=item['responseEgressIndex'];arrival_index=item['sourceArrivalIndex'];source=item['sourceRequestEgressIndex']
                at=arrivals[arrival_index];sent=sends[index];received=receives[index]
                if not qs[source]<=at<=sent:raise ValueError('request-send/arrival/response-send causality violated')
                if item['dropped']:
                    if received is not None:raise ValueError('response reported dropped cannot have a receive timestamp')
                    elapsed=None
                else:
                    if received is None or received<sent:raise ValueError('delivered response requires a causal receive timestamp')
                    elapsed=received-qs[source];durations.append(elapsed)
                response_rows.append(dict(item,requestSendAtMs=qs[source],arrivalAtMs=at,sendAtMs=sent,
                    receiveAtMs=received,deliveredExchangeElapsedMs=elapsed,
                    candidateCleanExchangeBoundHeld=None if elapsed is None else elapsed<=policy['cleanExchangeBudgetMs']))
            selected=event_join['selectedResponseEgressIndex']
            if receives[selected]!=completed:raise ValueError('selected response receive timestamp differs from traced completion')
            # Already checked by old trace, also explicit at the selected indexed event.
            deadline=integer(start+policy['phaseDeadlineMs'],'derived phase deadline')
            if not start<=receives[selected]<deadline:raise ValueError('selected response is not strictly before phase deadline')
            cadence=all(time==start+index*policy['retryIntervalMs'] for index,time in enumerate(qs))
            earlier=[index for index,time in enumerate(receives) if time is not None and time<receives[selected]]
            joins.append(dict(phaseIndex=ordinal,phaseId=row['phaseId'],selectedArrivalIndex=event_join['selectedArrivalIndex'],
                selectedResponseEgressIndex=selected,selectedReceiveAtMs=receives[selected],phaseStartAtMs=start,
                strictPhaseDeadlineAtMs=deadline,requestEventTimeRows=request_rows,responseEventTimeRows=response_rows,
                candidateRequestRetryCadenceMatchesProvidedSequence=cadence,
                candidateCleanExchangeBoundHeldForDeliveredResponses=all(duration<=policy['cleanExchangeBudgetMs'] for duration in durations),
                deliveredResponseCount=len(durations),earlierDeliveredResponseEgressIndices=earlier,
                noEarlierDeliveredResponseInProvidedTimeline=not earlier,suppliedArrivalRowsChronological=arrivals==sorted(arrivals)))
        out.update(traceEventTimeAuditValid=True,selectedEventTimeJoined=True,structuralTranscriptTerminal=trace['terminal'],
            callerDeclaredClockOriginId=timeline['clockOriginId'],phaseEventTimeJoins=joins,
            candidateRequestRetryCadenceHeldInGivenTimeline=all(row['candidateRequestRetryCadenceMatchesProvidedSequence'] for row in joins),
            candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline=all(row['candidateCleanExchangeBoundHeldForDeliveredResponses'] for row in joins),
            requestLossBoundsHeldInGivenTrace=loss['requestLossBoundsHeldInGivenTrace'],responseLossBoundsHeldInGivenTrace=loss['responseLossBoundsHeldInGivenTrace'],
            originalIndexedFlowLossAudit=loss,originalTraceHistoryAudit=bound,callerDeclaredResourceEffectsOnly=trace['resourceEffects'],
            sourceBindings=dict(phasePlanSha256=digests[0],negotiationFlowSha256=digests[1],indexedLossRecordSha256=digests[2],
                traceSha256=digests[3],timelineSha256=digests[4],indexedLossAuditorSha256=LOSS_PIN,
                originalTraceAuditorSha256=loss_api.LOSS_PINS['negotiation_trace_transcript.py']),finiteCallerObservationOnly=True)
    except (ValueError,TypeError,KeyError,UnicodeError,IndexError,StopIteration,RecursionError,OSError) as exc:
        out['errors']=[str(exc)]
    return out
