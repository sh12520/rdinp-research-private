'use strict';

// Independent supplied timeline/history composition. No Python process or clock attestation.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const ROOT=path.resolve(__dirname,'../..'),V05='outputs/6g-rdinp-v0.5-reliability-candidate/';
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const assert=(ok,reason)=>{if(!ok)throw new Error(reason);};
const LOSS_PATH='outputs/rdinp-v05-indexed-loss-node-candidate-v1/indexed_loss_node_v1.js';
const LOSS_PY_PIN='478b903b4f288b6a1ffaff1ac8a6130fa672ab562e4474e0e9fb1e654dc2c6d4';
const BASE_PINS={
  [LOSS_PATH]:'a0c84b54f81f390394ac3904888a3ed18230aa952020178f054b5ff8bbfd385b',
  'outputs/rdinp-v05-trace-event-time-candidate-v1/trace_event_time_v1.py':'47e2854fc16457148c013711904019298a3ad0ffee5cc9ca33c5f6f16cb986fb',
  [V05+'negotiation_semantics_node_v1.js']:'21cf36a8fe904fd03eb60d67e3bdb44bf65d43999dfa3d8b169f7119bbfcfec8',
};
function checkMap(pins){for(const [file,pin]of Object.entries(pins))assert(sha(fs.readFileSync(path.join(ROOT,file)))===pin,'preserved dependency pin drift: '+file);}
checkMap(BASE_PINS); // Before loading; reused loss module checks its complete closure before requires.
const lossAPI=require(path.join(ROOT,LOSS_PATH));
const PINS={...BASE_PINS,...lossAPI.PINS};
checkMap(PINS);
const {auditTrace}=require(path.join(ROOT,V05+'negotiation_semantics_node_v1.js'));
const {parseUniqueIntegerJson:parse}=require(path.join(ROOT,V05+'local_evidence_bundle_node_v1.js'));
const Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED';
const PLAN_PIN='c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb';
const FALSE=[...lossAPI.FALSE,'sharedClockProvenanceVerified','firstEligibleResponseSelectedVerified'];
function closed(value,keys){return value!==null&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(key=>Object.hasOwn(value,key));}
function exactB64(value,max){
  assert(typeof value==='string'&&value.length>0&&value.length<=4*Math.ceil(max/3),'bounded canonical base64 required');
  const raw=Buffer.from(value,'base64');assert(raw.length>0&&raw.length<=max&&raw.toString('base64')===value,'exact canonical bounded bytes required');return raw;
}
function integer(value,label){assert(Number.isSafeInteger(value)&&value>=0,label+' requires a nonnegative safe integer');return value;}
function times(value,size,label,nullable=false){
  assert(Array.isArray(value)&&value.length===size,'one '+label+' per supplied event required');
  value.forEach(item=>{if(item===null&&nullable)return;integer(item,label);});return value;
}
const chronological=values=>values.every((value,index)=>index===0||value>=values[index-1]);

// Whole flow independently proves selected complete business semantics; this independently binds trace and all request history identities.
function traceHistory(plan,trace,phases,flow,planSha){
  const checked=auditTrace(plan,trace,planSha);assert(checked.valid,'trace semantics rejected: '+checked.errors.join('; '));
  assert(trace.terminal===flow.structuralTranscriptTerminal&&trace.phases.length===phases.length,'trace terminal/cardinality differs from complete flow');
  const ids=new Set(),nonces=new Set();
  phases.forEach((phase,index)=>{
    const selected=flow.selectedPairWireRows[index].selectedArrivalIndex,mapping=phase.arrivalResponseMappings[selected];
    const req=parse(exactB64(mapping.requestBase64,131072)),res=parse(exactB64(mapping.responseBase64,131072)),row=trace.phases[index];
    const kind=res.body.status==='RESOURCE_OFFER'?'OFFER':res.body.status==='RESOURCE_REJECTED'?'REJECT':'COMMIT_RECEIPT';
    assert(row.phaseId===req.phaseId&&row.responseToAttempt===req.messageAttempt&&row.responseDigest===res.body[index<2?'decisionDigest':'receiptDigest']&&row.resultKind===kind,'trace phase not bound to selected message pair');
    if(index>=2)assert(row.boundDecisionDigest===req.body.decisionDigest,'trace COMMIT binding differs from selected request');
    assert(row.requestAttemptsSent===phase.initiatorEgress.length,'request datagram count differs from trace');
    const unique=new Map();
    for(const raw of phase.initiatorEgress){const request=parse(exactB64(raw,131072));unique.set(request.messageAttempt,request);}
    for(const message of [...unique.values(),res]){
      assert(!ids.has(message.messageId)&&!nonces.has(message.signature.nonce),'request histories reuse a cross-phase messageId or nonce');
      ids.add(message.messageId);nonces.add(message.signature.nonce);
    }
  });
  // Common Python-shaped contract generated here, not by invoking the original Python helper.
  return {valid:true,errors:[],terminal:trace.terminal,traceMessageBindingVerified:true,attemptHistoryBindingVerified:true,
    captureProvenanceVerified:false,signatureVerified:false,deadlineIndependentlyVerified:false,resourceEffectsIndependentlyVerified:false,fullProtocolQualified:false};
}
function auditTraceEventTimeBytes(planRaw,flowRaw,lossRaw,traceRaw,timelineRaw,expectedPlanSha256,expectedFlowSha256,expectedLossSha256,expectedTraceSha256,expectedTimelineSha256){
  const out=Object.fromEntries(FALSE.map(key=>[key,false]));
  Object.assign(out,{recordVersion:'RDINP-V05-TRACE-EVENT-TIME-AUDIT-V1-CANDIDATE',qualificationStatus:Q,traceEventTimeAuditValid:false,selectedEventTimeJoined:false,errors:[]});
  try{
    checkMap(PINS);
    const raws=[planRaw,flowRaw,lossRaw,traceRaw,timelineRaw],digests=[expectedPlanSha256,expectedFlowSha256,expectedLossSha256,expectedTraceSha256,expectedTimelineSha256],limits=[16777216,67108864,1048576,16777216,1048576];
    raws.forEach((raw,index)=>{assert(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=limits[index],'bounded exact source bytes required');assert(typeof digests[index]==='string'&&sha(raw)===digests[index],'external source digest mismatch');});
    assert(expectedPlanSha256===PLAN_PIN,'unreviewed phase-plan generation');
    const plan=parse(planRaw),timeline=parse(timelineRaw);
    assert(closed(timeline,['recordVersion','qualificationStatus','sourcePhasePlanSha256','negotiationFlowSha256','indexedLossRecordSha256','traceSha256','timingDomain','clockOriginId','phases']),'exact closed event timeline fields required');
    assert(timeline.recordVersion==='RDINP-V05-TRACE-EVENT-TIME-V1-CANDIDATE'&&timeline.qualificationStatus===Q&&timeline.timingDomain==='SHARED_MONOTONIC_CANDIDATE'&&plan.timingDomain===timeline.timingDomain,'fixed synthetic shared-origin timeline context required');
    ['sourcePhasePlanSha256','negotiationFlowSha256','indexedLossRecordSha256','traceSha256'].forEach((key,index)=>assert(timeline[key]===digests[index],'timeline source digest differs from exact external bytes'));
    assert(typeof timeline.clockOriginId==='string'&&Array.from(timeline.clockOriginId).length>=1&&Array.from(timeline.clockOriginId).length<=128,'bounded caller-declared clockOriginId required');
    const loss=lossAPI.auditIndexedFlowLossBytes(planRaw,flowRaw,lossRaw,...digests.slice(0,3));assert(loss.indexedFlowLossAuditValid,'indexed loss join rejected: '+loss.errors.join('; '));
    const flow=parse(flowRaw),trace=parse(traceRaw),phases=flow.phases.map(row=>parse(exactB64(row.flowBase64,16777216)));
    const bound=traceHistory(plan,trace,phases,loss.originalNegotiationFlowAudit,PLAN_PIN);
    assert(Array.isArray(timeline.phases)&&timeline.phases.length===phases.length,'one timeline row per provided complete phase required');
    const joins=[];
    phases.forEach((phase,ordinal)=>{
      const row=timeline.phases[ordinal],traced=trace.phases[ordinal],eventJoin=loss.phaseEventJoins[ordinal],policy=plan.phases[ordinal],start=traced.startMs,completed=traced.completedAtMs;
      assert(closed(row,['phaseId','requestSendAtMs','arrivalAtMs','responseSendAtMs','responseReceiveAtMs']),'exact closed phase timeline fields required');
      assert(row.phaseId===traced.phaseId,'timeline phase order differs from trace');
      const qs=times(row.requestSendAtMs,phase.initiatorEgress.length,'requestSendAtMs'),arrivals=times(row.arrivalAtMs,phase.arrivalResponseMappings.length,'arrivalAtMs');
      const sends=times(row.responseSendAtMs,phase.responderEgress.length,'responseSendAtMs'),receives=times(row.responseReceiveAtMs,phase.responderEgress.length,'responseReceiveAtMs',true);
      assert(chronological(qs)&&chronological(sends),'provided request/response send indices are not chronological');
      assert(qs.every(time=>start<=time&&time<=completed),'request send outside traced active phase');
      const requestRows=eventJoin.requestEventRows.map((item,index)=>({...item,sendAtMs:qs[index]})),responseRows=[],durations=[];
      for(const item of eventJoin.responseEventRows){
        const index=item.responseEgressIndex,at=arrivals[item.sourceArrivalIndex],sent=sends[index],received=receives[index],qtime=qs[item.sourceRequestEgressIndex];
        assert(qtime<=at&&at<=sent,'request-send/arrival/response-send causality violated');
        let elapsed=null;
        if(item.dropped)assert(received===null,'response reported dropped cannot have a receive timestamp');
        else{assert(received!==null&&received>=sent,'delivered response requires a causal receive timestamp');elapsed=received-qtime;durations.push(elapsed);}
        responseRows.push({...item,requestSendAtMs:qtime,arrivalAtMs:at,sendAtMs:sent,receiveAtMs:received,deliveredExchangeElapsedMs:elapsed,candidateCleanExchangeBoundHeld:elapsed===null?null:elapsed<=policy.cleanExchangeBudgetMs});
      }
      const selected=eventJoin.selectedResponseEgressIndex;assert(receives[selected]===completed,'selected response receive timestamp differs from traced completion');
      const end=BigInt(start)+BigInt(policy.phaseDeadlineMs);assert(end<=BigInt(Number.MAX_SAFE_INTEGER),'derived phase deadline requires a nonnegative safe integer');
      const deadline=Number(end);assert(start<=receives[selected]&&receives[selected]<deadline,'selected response is not strictly before phase deadline');
      const cadence=qs.every((time,index)=>BigInt(time)===BigInt(start)+BigInt(index)*BigInt(policy.retryIntervalMs));
      const earlier=receives.map((time,index)=>time!==null&&time<receives[selected]?index:null).filter(index=>index!==null);
      joins.push({phaseIndex:ordinal,phaseId:row.phaseId,selectedArrivalIndex:eventJoin.selectedArrivalIndex,selectedResponseEgressIndex:selected,
        selectedReceiveAtMs:receives[selected],phaseStartAtMs:start,strictPhaseDeadlineAtMs:deadline,requestEventTimeRows:requestRows,responseEventTimeRows:responseRows,
        candidateRequestRetryCadenceMatchesProvidedSequence:cadence,candidateCleanExchangeBoundHeldForDeliveredResponses:durations.every(duration=>duration<=policy.cleanExchangeBudgetMs),
        deliveredResponseCount:durations.length,earlierDeliveredResponseEgressIndices:earlier,noEarlierDeliveredResponseInProvidedTimeline:earlier.length===0,suppliedArrivalRowsChronological:chronological(arrivals)});
    });
    Object.assign(out,{traceEventTimeAuditValid:true,selectedEventTimeJoined:true,structuralTranscriptTerminal:trace.terminal,callerDeclaredClockOriginId:timeline.clockOriginId,phaseEventTimeJoins:joins,
      candidateRequestRetryCadenceHeldInGivenTimeline:joins.every(row=>row.candidateRequestRetryCadenceMatchesProvidedSequence),
      candidateCleanExchangeBoundsHeldForDeliveredResponsesInGivenTimeline:joins.every(row=>row.candidateCleanExchangeBoundHeldForDeliveredResponses),
      requestLossBoundsHeldInGivenTrace:loss.requestLossBoundsHeldInGivenTrace,responseLossBoundsHeldInGivenTrace:loss.responseLossBoundsHeldInGivenTrace,
      originalIndexedFlowLossAudit:loss,originalTraceHistoryAudit:bound,callerDeclaredResourceEffectsOnly:trace.resourceEffects,
      sourceBindings:{phasePlanSha256:digests[0],negotiationFlowSha256:digests[1],indexedLossRecordSha256:digests[2],traceSha256:digests[3],timelineSha256:digests[4],
        indexedLossAuditorSha256:LOSS_PY_PIN,originalTraceAuditorSha256:loss.sourceBindings.originalLossDependencySha256['negotiation_trace_transcript.py']},finiteCallerObservationOnly:true});
  }catch(error){out.errors=[String(error.message)];}
  return out;
}
function cliBytes(raw){
  assert(Buffer.isBuffer(raw)&&raw.length<=201326592,'bounded CLI bytes required');const input=parse(raw);
  const keys=['planBase64','flowBase64','lossBase64','traceBase64','timelineBase64','expectedPlanSha256','expectedFlowSha256','expectedLossSha256','expectedTraceSha256','expectedTimelineSha256'];
  assert(closed(input,keys),'closed ten-field CLI input required');const limits=[16777216,67108864,1048576,16777216,1048576];
  return auditTraceEventTimeBytes(...keys.slice(0,5).map((key,index)=>exactB64(input[key],limits[index])),...keys.slice(5).map(key=>input[key]));
}
module.exports={auditTraceEventTimeBytes,cliBytes,FALSE,PINS};
if(require.main===module){try{process.stdout.write(JSON.stringify(cliBytes(fs.readFileSync(0)))+'\n');}catch(error){process.stderr.write(String(error.message)+'\n');process.exitCode=2;}}
