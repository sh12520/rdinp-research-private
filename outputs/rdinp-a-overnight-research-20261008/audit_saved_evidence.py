"""Offline archive review. Standard library only; never import/run protocol code.

Reads existing saved bytes, independently rebuilds event-index/time projections,
compares stored Python/Node results. Not a protocol implementation/test or clock
attestation. Exclusive new outputs; historical inputs are never written.
"""
import argparse
import base64
import collections
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NODE = 'outputs/rdinp-v05-trace-time-node-candidate-v1/'
PY = 'outputs/rdinp-v05-trace-event-time-candidate-v1/'
V05 = 'outputs/6g-rdinp-v0.5-reliability-candidate/'
Q = 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'
FALSE = ('parametersFrozen networkLossBoundQualified hostTimingQualified '
         'requestEgressVerified requestIngressVerified responseEgressVerified '
         'signatureVerified resourceEffectsVerified captureProvenanceVerified '
         'captureCompletenessVerified executionAuthenticated fullProtocolQualified '
         'formalHostRunAllowed terminalKnowledgeVerified resourceLedgerJoined '
         'responseFreshnessAcrossAllMessagesVerified deadlineVerified '
         'lossObservationProvenanceVerified futureLossBoundQualified '
         'sharedClockProvenanceVerified firstEligibleResponseSelectedVerified').split()

def sha(raw): return hashlib.sha256(raw).hexdigest()
def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj: raise ValueError('duplicate JSON key: ' + k)
        obj[k] = v
    return obj
def parse(raw):
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
def b64(value):
    if type(value) is not str: raise ValueError('base64 string required')
    raw = base64.b64decode(value, validate=True)
    if base64.b64encode(raw).decode('ascii') != value: raise ValueError('noncanonical base64')
    return raw
def canonical(value):
    # Only equality normalization of saved JSON, not a general RFC8785 signer.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
def need(value, reason):
    if not value: raise ValueError(reason)
def closed(obj, keys):
    need(type(obj) is dict and set(obj) == set(keys), 'closed shape')
def integer(x): need(type(x) is int and 0 <= x <= 9007199254740991, 'nonnegative safe integer')
def times(xs, n, nullable=False):
    need(type(xs) is list and len(xs) == n, 'timestamp cardinality')
    for x in xs:
        if x is None and nullable: continue
        integer(x)
    return xs

def rebuild_projection(raws):
    """Pure file-data arithmetic and identity projection, no original auditor."""
    plan, flow, loss, trace, timeline = map(parse, raws)
    closed(timeline, ['recordVersion','qualificationStatus','sourcePhasePlanSha256','negotiationFlowSha256',
                     'indexedLossRecordSha256','traceSha256','timingDomain','clockOriginId','phases'])
    need(timeline['qualificationStatus'] == Q and timeline['timingDomain'] == plan['timingDomain'] == 'SHARED_MONOTONIC_CANDIDATE', 'domain')
    need(type(timeline['clockOriginId']) is str and 1 <= len(timeline['clockOriginId']) <= 128, 'origin label')
    for field, raw in zip(['sourcePhasePlanSha256','negotiationFlowSha256','indexedLossRecordSha256','traceSha256'], raws):
        need(timeline[field] == sha(raw), 'timeline source binding')
    closed(trace, ['protocol','version','traceId','planId','sourcePlanSha256','traceStatus','terminal',
                   'terminalAtMs','phases','resourceEffects','hostEvidenceQualified','signatureEvidenceValidated'])
    need(trace['hostEvidenceQualified'] is False and trace['signatureEvidenceValidated'] is False, 'self-qualification')
    need(trace['sourcePlanSha256'] == sha(raws[0]), 'trace plan source')
    integer(trace['terminalAtMs'])
    terminalLimit=plan['rejectTerminalDeadlineMs'] if trace['terminal']=='RESOURCE_REJECTED' else plan['terminalDeadlineMs']
    need(trace['terminalAtMs']<terminalLimit,'strict overall deadline')
    expectedEffects=(dict(commitCount=0,disposition='REJECTED',rejectCount=1,releaseCount=0,reserveCount=0)
                    if trace['terminal']=='RESOURCE_REJECTED' else
                    dict(commitCount=1,disposition='CONFIRMED',rejectCount=0,releaseCount=0,reserveCount=1))
    need(trace['resourceEffects']==expectedEffects,'declared terminal resource effect arithmetic')
    need(len(timeline['phases']) == len(flow['phases']) == len(loss['phases']) == len(trace['phases']), 'phase cardinality')
    joins, ids, nonces = [], set(), set()
    for i, wrapper in enumerate(flow['phases']):
        phase = parse(b64(wrapper['flowBase64'])); tr = trace['phases'][i]; row = timeline['phases'][i]; pol = plan['phases'][i]
        closed(row, ['phaseId','requestSendAtMs','arrivalAtMs','responseSendAtMs','responseReceiveAtMs'])
        closed(tr, ['phaseId','startMs','completedAtMs','requestAttemptsSent','responseToAttempt','resultKind','responseDigest','boundDecisionDigest'])
        need(row['phaseId'] == tr['phaseId'] == wrapper['phaseId'], 'phase order')
        for k in ['startMs','completedAtMs','requestAttemptsSent','responseToAttempt']: integer(tr[k])
        qs, arrivals, sends, receives = (times(row['requestSendAtMs'],len(phase['initiatorEgress'])),
             times(row['arrivalAtMs'],len(phase['arrivalResponseMappings'])),
             times(row['responseSendAtMs'],len(phase['responderEgress'])),
             times(row['responseReceiveAtMs'],len(phase['responderEgress']),True))
        need(qs == sorted(qs) and sends == sorted(sends), 'send index chronology')
        need(all(tr['startMs'] <= x <= tr['completedAtMs'] for x in qs), 'active send window')
        need(tr['requestAttemptsSent'] == len(qs), 'request count')
        qdrops = loss['phases'][i]['requestDropped']; rdrops = loss['phases'][i]['responseDropped']
        need(len(qdrops)==len(qs) and len(rdrops)==len(sends), 'loss cardinality')
        need(all(type(x) is bool for x in qdrops+rdrops), 'loss bit type')
        byrequest=[[] for _ in qs]
        for ai, mapping in enumerate(phase['arrivalResponseMappings']):
            qi=mapping['sourceEgressIndex']; byrequest[qi].append(ai)
            need(b64(mapping['requestBase64']) == b64(phase['initiatorEgress'][qi]), 'arrival request bytes')
        need(all(len(byrequest[q]) == (0 if dropped else 1) for q,dropped in enumerate(qdrops)), 'no-dup delivery profile')
        requestrows=[dict(requestEgressIndex=q,requestWireSha256=sha(b64(raw)),dropped=qdrops[q],arrivalIndices=byrequest[q],sendAtMs=qs[q]) for q,raw in enumerate(phase['initiatorEgress'])]
        responseRows=[]; selectedCandidates=[]
        for ri, send in enumerate(phase['responderEgress']):
            ai=send['sourceArrivalIndex']; mapping=phase['arrivalResponseMappings'][ai]; qi=mapping['sourceEgressIndex']
            need(b64(send['responseBase64'])==b64(mapping['responseBase64']), 'response source bytes')
            need(qs[qi] <= arrivals[ai] <= sends[ri], 'send arrival causality')
            rec=receives[ri]; elapsed=None
            if rdrops[ri]: need(rec is None, 'dropped response receive')
            else:
                need(rec is not None and rec >= sends[ri], 'delivered response causal receive')
                elapsed=rec-qs[qi]
            responseRows.append(dict(responseEgressIndex=ri,sourceArrivalIndex=ai,sourceRequestEgressIndex=qi,
                 responseWireSha256=sha(b64(send['responseBase64'])),dropped=rdrops[ri],requestSendAtMs=qs[qi],
                 arrivalAtMs=arrivals[ai],sendAtMs=sends[ri],receiveAtMs=rec,deliveredExchangeElapsedMs=elapsed,
                 candidateCleanExchangeBoundHeld=None if elapsed is None else elapsed<=pol['cleanExchangeBudgetMs']))
            if ai==wrapper['selectedArrivalIndex']: selectedCandidates.append(ri)
        need(len(selectedCandidates)==1, 'unique selected response index')
        selected=selectedCandidates[0]; need(not rdrops[selected], 'selected response delivered')
        need(receives[selected]==tr['completedAtMs'], 'selected receive completion join')
        deadline=tr['startMs']+pol['phaseDeadlineMs']; integer(deadline)
        need(tr['startMs']<=receives[selected]<deadline, 'strict phase deadline')
        mapping=phase['arrivalResponseMappings'][wrapper['selectedArrivalIndex']]
        req=parse(b64(mapping['requestBase64'])); res=parse(b64(mapping['responseBase64']))
        need(tr['responseToAttempt']==req['messageAttempt'], 'selected attempt')
        kind={'RESOURCE_OFFER':'OFFER','RESOURCE_REJECTED':'REJECT'}.get(res['body']['status'],'COMMIT_RECEIPT')
        need(tr['resultKind']==kind and tr['responseDigest']==res['body']['decisionDigest' if i<2 else 'receiptDigest'], 'selected business binding')
        if i>=2: need(tr['boundDecisionDigest']==req['body']['decisionDigest'],'commit binding')
        uniqueRequests={}
        for raw in phase['initiatorEgress']:
            message=parse(b64(raw)); uniqueRequests[message['messageAttempt']]=message
        for message in list(uniqueRequests.values())+[res]:
            need(message['messageId'] not in ids and message['signature']['nonce'] not in nonces, 'global identity reuse')
            ids.add(message['messageId']);nonces.add(message['signature']['nonce'])
        earlier=[j for j,x in enumerate(receives) if x is not None and x<receives[selected]]
        joins.append(dict(phaseIndex=i,phaseId=row['phaseId'],selectedArrivalIndex=wrapper['selectedArrivalIndex'],
            selectedResponseEgressIndex=selected,selectedReceiveAtMs=receives[selected],phaseStartAtMs=tr['startMs'],
            strictPhaseDeadlineAtMs=deadline,requestEventTimeRows=requestrows,responseEventTimeRows=responseRows,
            candidateRequestRetryCadenceMatchesProvidedSequence=all(x==tr['startMs']+j*pol['retryIntervalMs'] for j,x in enumerate(qs)),
            candidateCleanExchangeBoundHeldForDeliveredResponses=all(x['candidateCleanExchangeBoundHeld'] is not False for x in responseRows),
            deliveredResponseCount=sum(x is not None for x in receives),earlierDeliveredResponseEgressIndices=earlier,
            noEarlierDeliveredResponseInProvidedTimeline=not earlier,suppliedArrivalRowsChronological=arrivals==sorted(arrivals)))
    return joins

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--output',required=True); args=parser.parse_args()
    output=Path(args.output).resolve(); need(output.parent==HERE,'output confined to isolated directory'); need(not output.exists(),'exclusive output')
    loaded={}; protected={}; issues=[]; checks=collections.Counter(); pinEntries=[]; resolvedGenerations=[]
    def read(rel):
        path=(ROOT/rel).resolve(); need(path.is_relative_to(ROOT) and path!=output, 'workspace input path')
        raw=path.read_bytes(); protected[rel]=sha(raw); return raw
    def check(ok,label):
        checks['checks']+=1
        if not ok: issues.append(label)
    runRaw=read(NODE+'local-run-v1-20261008.json'); run=parse(runRaw)
    check(sha(runRaw)=='874f6b761a19aa615ae47f43628d5203bf51a28efbd9a07ffa6b6682e0a83616','expected historical run SHA')
    check((run['testsRun'],run['failures'],run['errors'],run['skipped'],run['exitCode'])==(7,0,0,0,0),'test summary')
    names=re.findall(r'^(test_\w+).*\.\.\. ok$',run['terminalText'],re.M)
    runner=read(NODE+'run_local_trace_time_node_v1.py').decode('utf-8')
    definitions=re.findall(r'^    def (test_\w+)\(',runner,re.M)
    check(len(names)==7 and set(names)==set(definitions),'seven terminal test names and runner definitions')
    # Runtime metadata and wall duration remain self-reported, not recreated.
    pins=run['sourceSha256Before']; check(pins==run['sourceSha256After'] and run['sourceHashesUnchanged'] is True,'saved before/after')
    def checkpins(mapping,owner):
        for rel, expected in mapping.items():
            try: actual=sha(read(rel)); status='MATCH' if actual==expected else 'HASH_MISMATCH'
            except (OSError,ValueError): actual=None;status='MISSING'
            pinEntries.append(dict(owner=owner,path=rel,expectedSha256=expected,observedSha256=actual,status=status))
            check(status=='MATCH','pin '+owner+' '+rel)
    checkpins(pins,'node-run-source-pins')
    for rel in [PY+'local-run-v1-20261008.json',PY+'validation-v1-20261008.json',
                'outputs/rdinp-v05-indexed-loss-node-candidate-v1/validation-v1-20261008.json']:
        data=parse(read(rel)); loaded[rel]=data
        if 'artifactsAndIndexSha256' in data: checkpins(data['artifactsAndIndexSha256'],rel)
        if 'sourceSha256Before' in data: checkpins(data['sourceSha256Before'],rel)
    journals=run['actualNodeProcessCalls']; comparisons=run['runtimeComparisons']
    check(len(journals)==106 and [x['ordinal'] for x in journals]==list(range(1,107)), 'journal ordinal sequence')
    decoded={}; categories=collections.Counter()
    for call in journals:
        blobs={k:b64(call[k+'Base64']) for k in ('stdin','stdout','stderr')}
        for key,raw in blobs.items(): check(sha(raw)==call[key+'Sha256'],f"journal {call['ordinal']} {key} SHA")
        label=call['label']; category='comparison'
        if label.startswith('cli-negative-'): category='CLI-negative'
        elif label.startswith('direct-api-negative-'): category='API-negative'
        elif label.startswith('controlled-read-drift-'): category='pin-negative'
        categories[category]+=1
        check(bool(call['command']) and len(call['command'])==3 if '-e' in call['command'] else len(call['command'])==2, f"journal {call['ordinal']} command shape")
        if category=='CLI-negative': check(call['exitCode']==2 and blobs['stdout']==b'' and bool(blobs['stderr']),label+' rejection framing')
        else:
            check(call['exitCode']==0 and blobs['stderr']==b'',label+' zero exit/empty stderr')
            node=parse(blobs['stdout']); check(all(node.get(k) is False for k in FALSE),label+' false gates')
            if category in ('API-negative','pin-negative'): check(node['traceEventTimeAuditValid'] is False and bool(node['errors']),label+' refusal')
            if category=='pin-negative': check(node['errors']==['preserved dependency pin drift: '+label.removeprefix('controlled-read-drift-')],label+' precise saved diagnostic')
            decoded[call['ordinal']]=(call,blobs,node)
    check(dict(categories)=={'pin-negative':22,'CLI-negative':10,'API-negative':8,'comparison':66},'call partition')
    preserved={x['label']:x for x in loaded[PY+'local-run-v1-20261008.json']['suppliedTimelineRecords'] if 'controlledReadPath' not in x['extra']}
    summary=[]; accepts=0;rejects=0;projections=0;negativeWitnesses=0
    for row in comparisons:
        call,blobs,node=decoded[row['processOrdinal']]; py=row['pythonResult']
        check(call['label']==row['label'] and canonical(node)==canonical(row['nodeResult']),row['label']+' stdout JSON binding')
        for k in ('recordVersion','qualificationStatus','traceEventTimeAuditValid','selectedEventTimeJoined'):
            check(node[k]==py[k],row['label']+' common field '+k)
        accepted=node['traceEventTimeAuditValid']; accepts+=accepted; rejects+=not accepted
        check(row['completeCanonicalSuccessfulOutputCompared'] is accepted and row['diagnosticWordingCompared'] is False,row['label']+' comparison policy')
        if accepted: check(canonical(node)==canonical(py),row['label']+' complete saved successful output equality')
        else: check(type(node['errors']) is list and bool(node['errors']) and bool(py['errors']),row['label']+' rejected decisions')
        env=parse(blobs['stdin']); rawkeys=['planBase64','flowBase64','lossBase64','traceBase64','timelineBase64']
        digestkeys=['expectedPlanSha256','expectedFlowSha256','expectedLossSha256','expectedTraceSha256','expectedTimelineSha256']
        raws=[b64(env[k]) for k in rawkeys]; digests=[env[k] for k in digestkeys]
        externalMatches=[sha(x)==h for x,h in zip(raws,digests)]
        if accepted: check(all(externalMatches),row['label']+' external digest bindings')
        if row['label'].startswith('preserved-'):
            prior=preserved.get(row['label'][10:]); check(prior is not None,row['label']+' historical Python row exists')
            if prior:
                check(raws==[b64(x) for x in prior['supplied']] and digests==prior['externalSha256'] and canonical(py)==canonical(prior['result']),row['label']+' exact prior input/result equality')
        projection='NOT_RECOMPUTED'; witness=None
        try:
            if not all(externalMatches): raise ValueError('external source digest mismatch')
            joins=rebuild_projection(raws)
            if accepted:
                check(canonical(joins)==canonical(node['phaseEventTimeJoins']),row['label']+' independent event-time reconstruction')
                projections+=1;projection='MATCH'
            else: projection='OUTSIDE_SUBSET_NO_INDEPENDENT_REFUSAL_WITNESS'
        except (ValueError,KeyError,TypeError,IndexError,UnicodeError) as ex:
            witness=str(ex)
            if accepted: issues.append(row['label']+' projection failed '+witness)
            else: negativeWitnesses+=1;projection='INDEPENDENT_INPUT_VIOLATION'
        summary.append(dict(label=row['label'],processOrdinal=row['processOrdinal'],accepted=accepted,
            inputDigestsMatch=externalMatches,independentProjection=projection,negativeWitness=witness,
            savedPythonResultSha256=sha(canonical(py)),savedNodeResultSha256=sha(canonical(node))))
    check(len(comparisons)==66 and accepts==19 and rejects==47,'comparison cardinalities')
    check(sum(x['label'].startswith('preserved-') for x in comparisons)==48,'48 historical ordinary rows')
    # AST-free recursive search finds source/hash maps in the loaded validation chain;
    # it reads referenced JSON but never imports, executes, or trusts their `valid` flag.
    pending=list(protected); seen=set()
    while pending:
        rel=pending.pop()
        if rel in seen or not rel.endswith('.json'): continue
        seen.add(rel)
        try: data=parse(read(rel))
        except (ValueError,UnicodeError): continue
        def walk(obj):
            if type(obj) is dict:
                for key,value in obj.items():
                    if type(value) is str and re.fullmatch('[0-9a-f]{64}',value) and key.startswith('outputs/'):
                        if key not in protected:
                            checkpins({key:value},'recursive '+rel);pending.append(key)
                        elif protected[key]!=value:
                            # Never replace old-run source with current bytes. Locate
                            # an existing hash-matched archived source in its own directory.
                            candidates=(ROOT/key).parent.joinpath('source-snapshots')
                            matches=[]
                            if candidates.is_dir():
                                for candidate in candidates.rglob('*'):
                                    if candidate.is_file():
                                        candidateRel=candidate.relative_to(ROOT).as_posix()
                                        if sha(read(candidateRel))==value: matches.append(candidateRel)
                            check(bool(matches),'unresolved historical generation '+rel+' '+key)
                            resolvedGenerations.append(dict(runPath=rel,logicalPath=key,
                                historicalSha256=value,currentSha256=protected[key],matchingHistoricalSnapshots=matches))
                    elif isinstance(value,(dict,list)): walk(value)
            elif type(obj) is list:
                for value in obj: walk(value)
        walk(data)
    for rel, expected in list(protected.items()): check(sha((ROOT/rel).read_bytes())==expected,'unchanged input '+rel)
    result=dict(recordVersion='RDINP-A-OFFLINE-SAVED-EVIDENCE-REVIEW-V1',recordedAtUtc=datetime.now(timezone.utc).isoformat(),
        status='PASS_WITH_EXPLICIT_SCOPE_LIMITS' if not issues else 'FAILED',issues=issues,checks=checks['checks'],
        validatorSourceSha256=sha(Path(__file__).read_bytes()),resolvedHistoricalGenerations=resolvedGenerations,
        originalProgramsExecuted=0,originalTestsExecuted=0,experimentsExecuted=0,childProcessesStartedByValidator=0,
        gitHead=None,qualificationStatus=Q,protocolComplete=False,domainQualified=False,
        originalRunSha256=sha(runRaw),testsRecorded=7,terminalNamedTests=names,comparisonCount=len(comparisons),
        successfulSavedOutputsCompared=accepts,rejectedSavedDecisionsCompared=rejects,processJournalCount=len(journals),
        journalCategories=dict(categories),independentlyRebuiltAcceptedEventProjections=projections,
        independentNegativeInputWitnesses=negativeWitnesses,negativeRowsOutsideIndependentSubset=rejects-negativeWitnesses,
        historicalNodeSourcePinCount=len(pins),allInputsSha256=protected,pinEntries=pinEntries,comparisonReviews=summary,
        limits=['Saved Python results have no fresh Python invocation/attestation; compare only saved bytes.',
                'Top-level test exit and duration are runner records, not an independently authenticated parent-process exit.',
                'Node executable binary/runtime build and actual process execution are not cryptographically attested.',
                'Rebuilt projection is event-index/temporal arithmetic, not full business semantics, cryptographic signature, latch, or SQLite verification.',
                'Negative diagnostic text is not required equal across runtimes. Rows outside independently checked subset remain limited.',
                'No new protocol vectors, runtime execution, simulation, or network observation.'])
    with output.open('xb') as stream: stream.write(canonical(result)+b'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('allInputsSha256','pinEntries','comparisonReviews','limits','terminalNamedTests','resolvedHistoricalGenerations')},indent=2))
    return 0 if not issues else 1

if __name__=='__main__': raise SystemExit(main())
