'use strict';
// Independent JS finite timeout join. No Python, SQLite, clock or transport.
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const signed=require('./signed_client_exchanges_node_v1');
const semantics=require('./negotiation_semantics_node_v1');
const {parseUniqueIntegerJson:parse,canonicalize}=require('./local_evidence_bundle_node_v1');
const PINS=Object.freeze({...signed.PINS,
  'signed_client_exchanges_node_v1.js':'642401b17b1d7ae3a489575944c9fd9cc117266bf65135ff81c7b77b3eef7df8',
  'negotiation_semantics_node_v1.js':'21cf36a8fe904fd03eb60d67e3bdb44bf65d43999dfa3d8b169f7119bbfcfec8'});
const FALSE_GATES=Object.freeze(['trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
  'noncePersistenceVerified','captureProvenanceVerified','requestAttemptHistoryVerified','actualRequestEgressVerified',
  'responseArrivalVerified','actualHttpRouteVerified','planSourceAuthenticated','timingContractDigestVerified',
  'compositionProfileQualified','operationPrerequisitesVerified','resourceEffectsIndependentlyVerified',
  'deadlineIndependentlyVerified','futureLossBoundQualified','knownTerminalVerified','recoveryWindowVerified',
  'safeToApplyResourceEffect','publicationEligible','hostEvidenceQualified','fullProtocolQualified',
  'responseEgressVerified','lossObservationProvenanceVerified','snapshotSourceAuthenticated','serverClockQualified',
  'traceToServerTimeBridgeVerified','eventTimestampIsEffectLinearization','planTraceLedgerCryptographicallyAuthenticated',
  'archiveSourceAuthenticated']);
const assert=(ok,message)=>{if(!ok)throw new Error(message);};
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const seq=(value,max,label)=>{assert(Array.isArray(value)&&value.length<=max,label+' bounded native array required');return Array.from(value);};
const maxRun=bits=>{let run=0,max=0;for(const bit of bits){run=bit?run+1:0;max=Math.max(max,run);}return max;};

function image(plan,trace,pairs,histories,qDrops,arrivals,sDrops,bindings){
  let total=0;
  const bytes=(raw,cap)=>{assert(Buffer.isBuffer(raw)&&raw.length<=cap,'bounded raw Buffer required');
    total+=raw.length;assert(total<=84*1024*1024,'private byte image exceeds local tool cap');return Buffer.from(raw);};
  const selected=seq(pairs,2,'pairs').map(p=>{p=seq(p,2,'pair');assert(p.length===2,'two-item pair required');
    return [bytes(p[0],2*1024*1024),p[1]===null?null:bytes(p[1],2*1024*1024)];});
  const requests=seq(histories,2,'histories').map(h=>seq(h,289,'history').map(q=>bytes(q,2*1024*1024)));
  const mapped=seq(arrivals,2,'arrivals').map(h=>seq(h,289,'arrival history').map(e=>{
    e=seq(e,2,'arrival');assert(e.length===2,'two-item arrival required');const s=seq(e[1],1,'replies');
    assert(s.length===1,'exactly one reply per arrival required');return [bytes(e[0],2*1024*1024),[bytes(s[0],2*1024*1024)]];}));
  const labels=v=>seq(v,2,'loss lists').map(h=>seq(h,289,'loss labels'));
  return [bytes(plan,2*1024*1024),bytes(trace,2*1024*1024),selected,requests,labels(qDrops),mapped,labels(sDrops),bytes(bindings,128*1024)];
}

function auditSignedIntentTimeoutEvidence(planRaw,traceRaw,pairs,histories,qDrops,arrivals,sDrops,bindingsRaw,
    expectedNegotiationId,expectedInitiator,expectedResponder){
  const result={valid:false,errors:[],signedExchangeAudit:null,traceAudit:null,phaseLossAudits:[],
    localSignedTimeoutEvidenceConsistent:false,allSuppliedMessageSignaturesVerified:false,
    suppliedTraceLossBindingVerified:false,suppliedTraceTimeArithmeticConsistent:false,
    requestLossBoundsHeldInGivenTrace:false,responseLossBoundsHeldInGivenTrace:false,
    localTraceTerminal:null,localPrefixCandidateTerminal:null,localCandidateTerminalDerived:false,
    localResourceCoRecordConsistent:false,atomicSnapshotBindingVerified:false,remoteResourceOutcome:'UNKNOWN',
    actualTimeoutCauseEstablished:false,nodeIndependentTimeoutJoinVerified:false,
    signatureScope:'SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY',
    acceptanceScope:'SIGNED_INTENT_TIMEOUT_NODE_V1_NO_DELIVERED_FINAL_RESPONSE_SUBSET',
    status:'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'};
  FALSE_GATES.forEach(n=>result[n]=false);
  try{
    for(const[name,digest]of Object.entries(PINS))assert(sha(fs.readFileSync(path.join(__dirname,name)))===digest,
      'unreviewed timeout dependency bytes: '+name);
    [planRaw,traceRaw,pairs,histories,qDrops,arrivals,sDrops,bindingsRaw]=
      image(planRaw,traceRaw,pairs,histories,qDrops,arrivals,sDrops,bindingsRaw);
    assert([1,2].includes(pairs.length)&&pairs.at(-1)[1]===null,'one or two INTENT phases with final pending request required');
    for(const[labels,occurrences]of [[qDrops,histories],[sDrops,arrivals]]){
      assert(labels.length===pairs.length&&occurrences.length===pairs.length,'one history/loss list per selected phase required');
      labels.forEach((h,i)=>assert(h.length===occurrences[i].length&&h.every(b=>typeof b==='boolean'),
        'exact strict boolean loss labels required'));
    }
    assert(sDrops.at(-1).every(d=>d),'delivered final replies need a versioned receipt-time contract');
    const checked=signed.auditSignedClientExchanges(planRaw,pairs,histories,arrivals,bindingsRaw,
      expectedNegotiationId,expectedInitiator,expectedResponder);
    result.signedExchangeAudit=checked;
    assert(checked.valid&&!checked.localCandidateTerminalDerived,'pending signed INTENT prefix rejected: '+checked.errors.join('; '));
    const plan=parse(planRaw),trace=parse(traceRaw);canonicalize(plan);canonicalize(trace);
    const timing=semantics.auditTrace(plan,trace,sha(planRaw));result.traceAudit=timing;
    assert(timing.valid,'timeout trace rejected: '+timing.errors.join('; '));
    assert(trace.terminal==='ASSUMPTION_BOUND_EXCEEDED'&&trace.phases.length===pairs.length,
      'trace must be the same incomplete INTENT timeout prefix');
    const phases=[];
    pairs.forEach(([q,s],i)=>{
      const request=parse(q),p=trace.phases[i],policy=plan.phases[i];
      assert(p.phaseId===request.phaseId&&p.requestAttemptsSent===histories[i].length,'trace identity/count differs');
      if(s===null)assert(histories[i].length&&histories[i].at(-1).equals(q)&&p.completedAtMs===null,
        'pending request must be final supplied send in incomplete phase');
      else{const response=parse(s),kind=response.body.status==='RESOURCE_OFFER'?'OFFER':'REJECT';
        assert(p.completedAtMs!==null&&p.responseToAttempt===request.messageAttempt&&
          p.responseDigest===response.body.decisionDigest&&p.resultKind===kind,'completed INTENT selected reply differs');}
      assert(histories[i].length<=policy.maxAttempts&&arrivals[i].length<=policy.maxAttempts,'finite actual-send count exceeds phase budget');
      const remaining=new Map(),wireId=raw=>raw.toString('base64');
      histories[i].forEach((raw,j)=>{if(!qDrops[i][j]){const id=wireId(raw);remaining.set(id,(remaining.get(id)||0)+1);}});
      arrivals[i].forEach(([raw])=>{const id=wireId(raw);assert((remaining.get(id)||0)>0,'arrivals differ from exact delivered request multiset');
        remaining.set(id,remaining.get(id)-1);});
      assert([...remaining.values()].every(n=>n===0),'arrivals differ from exact delivered request multiset');
      if(s!==null)assert(arrivals[i].some(([,replies],j)=>!sDrops[i][j]&&replies[0].equals(s)),
        'completed selected response is not reported delivered');
      const count=histories[i].length+arrivals[i].length;
      assert(count<=2*policy.maxAttempts,'finite phase datagram budget exceeded');
      phases.push({requestBoundHeldInGivenTrace:maxRun(qDrops[i])<=policy.requestLossBurstBound,
        responseBoundHeldInGivenTrace:maxRun(sDrops[i])<=policy.responseLossBurstBound,
        deliveredRequestCount:arrivals[i].length,generatedResponseCount:arrivals[i].length,
        observedLogicalDatagrams:count,withinRegistered2ABudget:true,
        requestArrivalResponseBindingVerified:true,responseWireSha256:arrivals[i].map(([,s])=>sha(s[0]))});
    });
    assert(phases.reduce((sum,p)=>sum+p.observedLogicalDatagrams,0)<=plan.rejectMaxWireDatagrams,'finite INTENT branch budget exceeded');
    const manifest={contract:'RDINP-SIGNED-INTENT-TIMEOUT-V1-CANDIDATE',planWireSha256:sha(planRaw),traceWireSha256:sha(traceRaw),
      callerBindingsWireSha256:sha(bindingsRaw),expectedNegotiationId,expectedInitiatorId:expectedInitiator,expectedResponderId:expectedResponder,
      phases:pairs.map(([q,s],i)=>({selectedRequestWireSha256:sha(q),selectedResponseWireSha256:s===null?null:sha(s),
        requestSends:histories[i].map((raw,j)=>({wireSha256:sha(raw),dropped:qDrops[i][j]})),
        arrivals:arrivals[i].map(([raw,s],j)=>({requestWireSha256:sha(raw),responseWireSha256:sha(s[0]),responseDropped:sDrops[i][j]}))}))};
    Object.assign(result,{valid:true,localSignedTimeoutEvidenceConsistent:true,allSuppliedMessageSignaturesVerified:true,
      suppliedTraceLossBindingVerified:true,suppliedTraceTimeArithmeticConsistent:true,phaseLossAudits:phases,
      requestLossBoundsHeldInGivenTrace:phases.every(p=>p.requestBoundHeldInGivenTrace),
      responseLossBoundsHeldInGivenTrace:phases.every(p=>p.responseBoundHeldInGivenTrace),
      localTraceTerminal:trace.terminal,manifest,manifestJcsSha256:sha(canonicalize(manifest))});
  }catch(error){result.errors.push(error.message);}
  return result;
}
module.exports={auditSignedIntentTimeoutEvidence,PINS,FALSE_GATES};
