'use strict';
// Independent finite supplied evidence join; archive projection, not SQLite replay.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const signed=require('./signed_client_exchanges_node_v1');
const archive=require('./local_evidence_bundle_node_v4');
const semantics=require('./negotiation_semantics_node_v1');
const {parseUniqueIntegerJson:parse,canonicalize}=require('./local_evidence_bundle_node_v1');
const PINS=Object.freeze({...signed.PINS,
  'signed_client_exchanges_node_v1.js':'642401b17b1d7ae3a489575944c9fd9cc117266bf65135ff81c7b77b3eef7df8',
  'local_evidence_bundle_node_v4.js':'8a15e98369cfd473ad3ec5d3d14cfa994131fe5a0efa33c976dc752d5e753bce',
  'negotiation_semantics_node_v1.js':'21cf36a8fe904fd03eb60d67e3bdb44bf65d43999dfa3d8b169f7119bbfcfec8'});
const FALSE_GATES=['trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
  'noncePersistenceVerified','captureProvenanceVerified','requestAttemptHistoryVerified','actualRequestEgressVerified',
  'responseArrivalVerified','actualHttpRouteVerified','planSourceAuthenticated','timingContractDigestVerified',
  'compositionProfileQualified','operationPrerequisitesVerified','resourceEffectsIndependentlyVerified',
  'deadlineIndependentlyVerified','futureLossBoundQualified','knownTerminalVerified','recoveryWindowVerified',
  'safeToApplyResourceEffect','publicationEligible','hostEvidenceQualified','fullProtocolQualified',
  'responseEgressVerified','lossObservationProvenanceVerified','snapshotSourceAuthenticated','serverClockQualified',
  'traceToServerTimeBridgeVerified','eventTimestampIsEffectLinearization','planTraceLedgerCryptographicallyAuthenticated'];
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const assert=(ok,msg)=>{if(!ok)throw new Error(msg);};
const equal=(a,b)=>canonicalize(a).equals(canonicalize(b));
const seq=(v,max,label)=>{assert(Array.isArray(v)&&v.length<=max,label+' bounded array required');return Array.from(v);};
const maxRun=bits=>{let run=0,max=0;for(const bit of bits){assert(typeof bit==='boolean','strict boolean loss label required');
  run=bit?run+1:0;max=Math.max(max,run);}return max;};
const wireId=raw=>raw.toString('base64');
function freezeInputs(plan,trace,pairs,histories,qDrops,arrivals,sDrops,bindings,resource){
  let copied=0;
  const bytes=(raw,cap)=>{assert(Buffer.isBuffer(raw)&&raw.length<=cap,'bounded raw Buffer required');
    copied+=raw.length;assert(copied<=84*1024*1024,'private image exceeds local tool byte cap');return Buffer.from(raw);};
  const selected=seq(pairs,4,'selected pairs').map(p=>{p=seq(p,2,'selected pair');assert(p.length===2,'two-item selected pair required');
    return [bytes(p[0],2*1024*1024),p[1]===null?null:bytes(p[1],2*1024*1024)];});
  const requests=seq(histories,4,'histories').map(h=>seq(h,289,'history').map(q=>bytes(q,2*1024*1024)));
  const mapped=seq(arrivals,4,'arrivals').map(h=>seq(h,289,'arrival history').map(e=>{
    e=seq(e,2,'arrival');assert(e.length===2,'two-item arrival required');const s=seq(e[1],1,'replies');
    assert(s.length===1,'exactly one reply per arrival required');return [bytes(e[0],2*1024*1024),[bytes(s[0],2*1024*1024)]];}));
  const labels=v=>seq(v,4,'loss lists').map(h=>seq(h,289,'loss labels'));
  return [bytes(plan,2*1024*1024),bytes(trace,2*1024*1024),selected,requests,labels(qDrops),mapped,labels(sDrops),
    bytes(bindings,128*1024),resource===null?null:bytes(resource,16*1024*1024)];
}

function auditSignedTraceResourceEvidence(planRaw,traceRaw,pairs,histories,qDrops,arrivals,sDrops,bindingsRaw,
    expectedNegotiationId,expectedInitiator,expectedResponder,resourceBundleRaw){
  const result={valid:false,errors:[],signedExchangeAudit:null,traceLossAudit:null,resourceEvidenceAudit:null,
    localSignedEvidenceChainConsistent:false,allSuppliedMessageSignaturesVerified:false,suppliedTraceLossBindingVerified:false,
    suppliedTraceTimeArithmeticConsistent:false,localResourceCoRecordConsistent:false,atomicSnapshotBindingVerified:false,
    nodeResourceProjectionBindingVerified:false,nodeResourceSnapshotReplayEquivalent:false,
    requestLossBoundsHeldInGivenTrace:false,responseLossBoundsHeldInGivenTrace:false,localTraceTerminal:null,
    localPrefixCandidateTerminal:null,localCandidateTerminalDerived:false,remoteResourceOutcome:'UNKNOWN',
    signatureScope:'SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY',
    acceptanceScope:'SIGNED_TRACE_RESOURCE_NODE_V1_LOCAL_PROJECTION_ONLY',status:'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'};
  FALSE_GATES.forEach(n=>result[n]=false);
  try{
    for(const[name,digest]of Object.entries(PINS))assert(sha(fs.readFileSync(path.join(__dirname,name)))===digest,
      'unreviewed signed trace/resource dependency bytes: '+name);
    [planRaw,traceRaw,pairs,histories,qDrops,arrivals,sDrops,bindingsRaw,resourceBundleRaw]=
      freezeInputs(planRaw,traceRaw,pairs,histories,qDrops,arrivals,sDrops,bindingsRaw,resourceBundleRaw);
    for(const[labels,occurrences]of [[qDrops,histories],[sDrops,arrivals]]){
      assert(labels.length===pairs.length&&occurrences.length===pairs.length,'one loss/history list per selected phase required');
      labels.forEach((h,i)=>assert(h.length===occurrences[i].length&&h.every(b=>typeof b==='boolean'),
        'one strict boolean loss label per occurrence required'));
    }
    const checked=signed.auditSignedClientExchanges(planRaw,pairs,histories,arrivals,bindingsRaw,
      expectedNegotiationId,expectedInitiator,expectedResponder);
    result.signedExchangeAudit=checked;assert(checked.valid,'signed exchange rejected: '+checked.errors.join('; '));
    const plan=parse(planRaw),trace=parse(traceRaw);canonicalize(trace);
    assert(['RESOURCE_COMMITTED','RESOURCE_REJECTED','RECOVERY_REQUIRED'].includes(trace.terminal),'unsupported joined trace terminal');
    const known=trace.terminal!=='RECOVERY_REQUIRED';
    assert(known||resourceBundleRaw===null,'recovery requires null resource archive; no snapshot promotion');
    const timing=semantics.auditTrace(plan,trace,sha(planRaw));assert(timing.valid,'trace: '+timing.errors.join('; '));
    assert(trace.phases.length===pairs.length,'trace phase count differs from selected prefix');
    if(known)assert(checked.localCandidateTerminalDerived&&checked.localPrefixCandidateTerminal===trace.terminal,
      'known trace differs from signed-prefix candidate');
    else{
      assert(!checked.localCandidateTerminalDerived,'recovery contradicts known signed-prefix candidate');
      assert((pairs.length===2&&pairs.every(p=>p[1]!==null)&&checked.localPrefixCandidateTerminal==='RECOVERY_REQUIRED')||
        ([3,4].includes(pairs.length)&&pairs.at(-1)[1]===null),
        'only existing intent-conflict or pending-COMMIT recovery trace joins supported');
      if(pairs.length===4)assert(parse(pairs[2][1]).body.status==='RESOURCE_COMMITTED',
        'post-lease nonapplication is not a timely initial-COMMIT pair');
    }
    const phaseResults=[];
    pairs.forEach(([q,s],i)=>{
      const request=parse(q),p=trace.phases[i],policy=plan.phases[i];
      assert(p.phaseId===request.phaseId&&p.requestAttemptsSent===histories[i].length,'trace egress count/phase differs');
      if(s===null)assert(p.completedAtMs===null&&p.responseToAttempt===null&&p.responseDigest===null&&p.resultKind===null&&
        p.boundDecisionDigest===request.body.decisionDigest,'trace outstanding COMMIT differs');
      else{const response=parse(s),field=i<2?'decisionDigest':'receiptDigest';
        const kind=response.body.status==='RESOURCE_OFFER'?'OFFER':response.body.status==='RESOURCE_REJECTED'?'REJECT':'COMMIT_RECEIPT';
        assert(p.completedAtMs!==null&&p.responseToAttempt===request.messageAttempt&&p.responseDigest===response.body[field]&&
          p.resultKind===kind,'trace selected response/digest/result differs');}
      if(i>=2)assert(p.boundDecisionDigest===request.body.decisionDigest,'trace COMMIT binding differs');
      const available=new Map();
      histories[i].forEach((raw,j)=>{if(!qDrops[i][j]){const id=wireId(raw);available.set(id,(available.get(id)||0)+1);}});
      arrivals[i].forEach(([raw])=>{const id=wireId(raw);assert((available.get(id)||0)>0,'arrivals differ from exact delivered request multiset');
        available.set(id,available.get(id)-1);});
      assert([...available.values()].every(n=>n===0),'arrivals differ from exact delivered request multiset');
      if(s!==null)assert(arrivals[i].some(([,replies],j)=>!sDrops[i][j]&&replies[0].equals(s)),
        'selected response is not a delivered response send');
      assert(arrivals[i].length<=policy.maxAttempts,'response actual-send budget exceeded');
      phaseResults.push({phaseId:p.phaseId,requestBoundHeldInGivenTrace:maxRun(qDrops[i])<=policy.requestLossBurstBound,
        responseBoundHeldInGivenTrace:maxRun(sDrops[i])<=policy.responseLossBurstBound,
        observedLogicalDatagrams:histories[i].length+arrivals[i].length,
        withinRegistered2ABudget:histories[i].length+arrivals[i].length<=2*policy.maxAttempts});
    });
    const loss={valid:true,errors:[],phaseResults,requestLossBoundsHeldInGivenTrace:phaseResults.every(p=>p.requestBoundHeldInGivenTrace),
      responseLossBoundsHeldInGivenTrace:phaseResults.every(p=>p.responseBoundHeldInGivenTrace)};
    result.traceLossAudit=loss;
    const manifest={contract:'RDINP-SIGNED-TRACE-RESOURCE-JOIN-V1-CANDIDATE',planWireSha256:sha(planRaw),traceWireSha256:sha(traceRaw),
      callerBindingsWireSha256:sha(bindingsRaw),expectedNegotiationId,expectedInitiatorId:expectedInitiator,
      expectedResponderId:expectedResponder,suppliedTraceTerminal:trace.terminal,resourceSnapshotManifestJcsSha256:null,
      phases:pairs.map(([q,s],i)=>({phaseId:parse(q).phaseId,selectedRequestWireSha256:sha(q),selectedResponseWireSha256:s===null?null:sha(s),
        requestSends:histories[i].map((raw,j)=>({wireSha256:sha(raw),dropped:qDrops[i][j]})),
        arrivals:arrivals[i].map(([raw,replies],j)=>({requestWireSha256:sha(raw),responseWireSha256:sha(replies[0]),responseDropped:sDrops[i][j]}))}))};
    if(known){
      assert(resourceBundleRaw!==null,'known trace requires exact immutable resource archive');
      const bundle=parse(resourceBundleRaw),replayed=archive.auditBundle(resourceBundleRaw);
      result.resourceEvidenceAudit=replayed;assert(replayed.valid,'resource projection rejected: '+replayed.errors.join('; '));
      assert(bundle.planWireSha256===sha(planRaw)&&bundle.traceWireSha256===sha(traceRaw),'resource archive plan/trace wire differs');
      const phases=manifest.phases.map(({phaseId,...p})=>p);
      assert(equal(phases,bundle.phases),'resource archive messages/loss labels differ from supplied inputs');
      // No matching by digest alone: compare every exact referenced message/plan/trace byte.
      const rawWires=[planRaw,traceRaw,...pairs.flat(),...histories.flat(),...arrivals.flat().flatMap(([q,s])=>[q,...s])];
      for(const raw of rawWires)assert(Buffer.from(bundle.wires[sha(raw)],'base64').equals(raw),'resource archive raw wire differs');
      manifest.resourceSnapshotManifestJcsSha256=replayed.manifestJcsSha256;
    }
    Object.assign(result,{valid:true,localSignedEvidenceChainConsistent:true,allSuppliedMessageSignaturesVerified:true,
      suppliedTraceLossBindingVerified:true,suppliedTraceTimeArithmeticConsistent:true,localResourceCoRecordConsistent:known,
      nodeResourceProjectionBindingVerified:known,requestLossBoundsHeldInGivenTrace:loss.requestLossBoundsHeldInGivenTrace,
      responseLossBoundsHeldInGivenTrace:loss.responseLossBoundsHeldInGivenTrace,localTraceTerminal:trace.terminal,
      localPrefixCandidateTerminal:checked.localPrefixCandidateTerminal,localCandidateTerminalDerived:checked.localCandidateTerminalDerived,
      manifest,manifestJcsSha256:sha(canonicalize(manifest))});
  }catch(error){result.errors.push(error.message);}
  return result;
}
module.exports={auditSignedTraceResourceEvidence,PINS,FALSE_GATES};
