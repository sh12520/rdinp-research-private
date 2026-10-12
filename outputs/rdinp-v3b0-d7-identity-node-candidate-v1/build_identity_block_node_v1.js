#!/usr/bin/env node
'use strict';
// Independent new-raw-to-block implementation. No Python child, old-ledger DTO,
// field stripping, manifest inference, execution authentication or host qualification.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const U=require('./strict_json_schema_v1.js');
const {assert,sha,object,parse,encode,canonical,schemaCheck,validate}=U;
const MAX=16*1024*1024,MAX_TRANSPORT=256*1024*1024;
const Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',BINDING='REGISTERED_DECLARATION_NOT_ATTESTATION';
const ID=['claimId','operationClassId','stratumId','runtimeStratumId','faultStratumId','claimMetric','independentBlockId'];
const FALSE=['hostEvidenceQualified','faultStratumSemanticsVerified','sourceStratumExecutionVerified',
'blockIndependenceVerified','statisticalClaimQualified','approvalVerified','productionMigrationComplete',
'd11LatchPolicyQualified','executionAuthenticated','rawLedgerSnapshotAtomic','timestampSamplingPlacementVerified',
'lossAttributionVerified','manifestBoundToRawLedger'];
const PINS={
'strict_json_schema_v1.js':'90294044cd8602b9104c8afac6ec88cc36eeef1e8c3ab9946b328bc5d98bc00b',
'../rdinp-v3b0-d7-registry-v3-candidate/verify_identity_chain_v3_node.js':'467547df580707ee394a109754e52c001e97d97603d4ca3389066fb751f2a172',
'../rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json':'24a2485d2382fd917faa6af068d29a5f741e36a90b661d49a55f3911679909ff',
'../rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json':'bed0dc1ae8d279a55132336b6c2b97c2d3fca8112f0e85037b0ce9152f8ff32e',
'../rdinp-v3b0-d7-identity-block-candidate-v1/semantic-profile-consumption-v1-candidate.schema.json':'1ce4ab7ecf324aa2be2e57231f1816fd8b55a36788a82f5e79e472087e66901d',
'../rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json':'e33db0b4a39909300ac5e7fe64053bd19285029b69959585fe8f532e6f675af2',
'../rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json':'f7e3dbe618323a94b1672d6ea61f24118268b51311c492e852ee04aa8f72beef',
'../rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json':'c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a',
'../rdinp-v3b0-clock-qualification-v3-preregistration-draft.md':'1d5700354dcd5090fd12ac94fda93492589f87815a35be87946320b7ec00af89'
};
const FILE={
event:'../rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json',
block:'../rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json',
semantic:'../rdinp-v3b0-d7-identity-block-candidate-v1/semantic-profile-consumption-v1-candidate.schema.json',
profile:'../rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json',
oldSchema:'../rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json',
inventory:'../rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json'
};
function snapshot() {
 const out=Object.create(null);
 for(const [p,h] of Object.entries(PINS)) {
   const raw=fs.readFileSync(path.resolve(__dirname,p));
   assert(sha(raw)===h,'dependency byte pin drift: '+p);out[p]=raw;
 }
 return out;
}
function base64(v,label,empty=false) {
 assert(typeof v==='string' && v.length<=Math.ceil(MAX/3)*4,label+' bounded base64');
 const raw=Buffer.from(v,'base64');assert(raw.toString('base64')===v,label+' canonical base64');
 assert(raw.length<=MAX && (empty || raw.length>0),label+' bounded bytes');return raw;
}
function guard(v) {
 const names=new Set([...FALSE,'qualified','approved','formalHostRunAllowed','fullProtocolQualified',
 'fullInputFormalEquivalenceProof','sourcePackageBindingIndependentlyResolved','registeredClaimBoundToPreregistration',
 'freezeReady','hostQualified']);
 if(Array.isArray(v))v.forEach(guard);
 else if(object(v))for(const [k,x] of Object.entries(v)){if(names.has(k))assert(x===false,'qualification promotion: '+k);guard(x);}
}
const eventId=r=>r.recordIndex+':'+r.recordSha256;
class MissingEndpointEvidence extends Error {}
function localTimes(r) {
 const t=f=>BigInt(r[f]),now=t('eventMonoNs');
 if(r.eventType==='DATAGRAM_SEND_SUCCEEDED')assert(t('sendtoCallStartMonoNs')<=t('sendtoReturnMonoNs') && now===t('sendtoReturnMonoNs'),'send local timestamp order');
 if(r.eventType==='DATAGRAM_SEND_FAILED')assert(t('sendtoCallStartMonoNs')<=now,'failed send time');
 if(r.eventType==='DATAGRAM_RECEIVE_PROCESSED')assert(t('recvfromReturnMonoNs')<=t('semanticDecisionMonoNs') && t('semanticDecisionMonoNs')<=now,'receive local timestamp order');
 if(r.eventType==='RTO_EXPIRED')assert(t('timeoutDeadlineMonoNs')<=t('timeoutCallbackMonoNs') && now===t('timeoutCallbackMonoNs'),'RTO local timestamp order');
 return now;
}
function ledger(raw,role,key,source,schema) {
 assert(!raw.includes(13) && !raw.subarray(0,3).equals(Buffer.from([239,187,191])) && raw.at(-1)===10,'canonical LF ledger no BOM/CR');
 const lines=raw.subarray(0,raw.length-1).toString('utf8').split('\n');
 // Parse from exact original line bytes; invalid UTF-8 round trips are rejected below.
 assert(lines.length>0 && lines.length<=4096 && lines.every(x=>x.length>0),'ledger row capacity');
 assert(Buffer.from(lines.join('\n')+'\n','utf8').equals(raw),'ledger invalid UTF-8');
 let previous='0'.repeat(64),now=null,context=null;const rows=[];
 for(let i=0;i<lines.length;i++) {
  const rawLine=Buffer.from(lines[i],'utf8'),r=parse(rawLine,'ledger row');validate(r,schema);
  assert(encode(r).equals(rawLine),'noncanonical row bytes');
  assert(r.recordIndex===i && r.previousRecordSha256===previous,'ledger index/hash link');
  const pre={...r};delete pre.recordSha256;assert(sha(encode(pre))===r.recordSha256,'row hash');
  assert(ID.every(k=>r[k]===key[k]),'seven-field identity drift');
  assert(Object.entries(source).every(([k,x])=>r[k]===x),'row source binding drift');
  assert(r.endpointRole===role,'endpoint role');
  const c=canonical(['studyRunId','attemptOrdinal','logicalOperationId','initiator','localClockDomainId'].map(k=>r[k]));
  if(context===null)context=c;else assert(c===context,'local context drift');
  const next=localTimes(r);assert(now===null || next>=now,'local clock decreases');now=next;
  previous=r.recordSha256;rows.push(r);
 }
 return rows;
}
function bucket(rows,key) {
 const out=new Map();for(const r of rows){const k=canonical(key(r));assert(!out.has(k),'ambiguous duplicate endpoint identity');out.set(k,r);}return out;
}
function pair(a,b,key) {
 const left=bucket(a,key),right=bucket(b,key);
 if(left.size!==right.size || [...left.keys()].some(k=>!right.has(k)))throw new MissingEndpointEvidence('unmatched endpoint records: cause unknown');
 return new Map([...left].map(([k,r])=>[eventId(r),right.get(k)]));
}
function terminal(rows) {
 const terms=rows.filter(r=>r.eventType==='OPERATION_TERMINAL');
 assert(terms.length===1 && terms[0].recordIndex===rows.at(-1).recordIndex,'one last terminal required');
 const r=terms[0];return {state:r.terminalState,semantic:r.terminalSemantic,eventId:eventId(r),eventMonoNs:r.eventMonoNs};
}
function reduce(ini,peer,claim,family,profile) {
 const term=terminal(ini),peerTerm=terminal(peer);
 const reqS=[],reqR=[],respS=[],respR=[];
 for(const [rows,initiator] of [[ini,true],[peer,false]])for(const r of rows){
  const event=r.eventType;if(event==='OPERATION_TERMINAL')continue;
  if(event==='RTO_EXPIRED'){assert(initiator && r.messageType===family.requestType,'unsupported peer/family RTO');continue;}
  assert(event!=='DATAGRAM_SEND_FAILED','unsupported send failure');
  const send=event==='DATAGRAM_SEND_SUCCEEDED',receive=event==='DATAGRAM_RECEIVE_PROCESSED';
  if(r.messageType===family.requestType){
    assert(r.responseToAttempt===null && r.requestPayloadSha256===r.payloadSha256,'request digest/attempt');
    if(initiator && send)reqS.push(r);else if(!initiator && receive)reqR.push(r);else throw new Error('request direction');
  }else if(r.messageType===family.responseType){
    assert(Number.isInteger(r.responseToAttempt),'response request reference');
    if(!initiator && send)respS.push(r);else if(initiator && receive)respR.push(r);else throw new Error('response direction');
  }else throw new Error('message absent from inventory family');
 }
 const reqPair=pair(reqS,reqR,r=>[r.messageAttempt,r.payloadSha256,r.payloadBytes]);
 const respPair=pair(respR,respS,r=>[r.messageAttempt,r.responseToAttempt,r.requestPayloadSha256,r.payloadSha256,r.payloadBytes]);
 const sends=bucket(reqS,r=>r.messageAttempt);
 for(const r of [...respS,...respR]){
  const s=sends.get(canonical(r.responseToAttempt));
  assert(s && r.requestPayloadSha256===s.payloadSha256,'response references unsent/wrong digest');
 }
 for(const r of respR){
  const s=sends.get(canonical(r.responseToAttempt)),p=reqPair.get(eventId(s)),q=respPair.get(eventId(r));
  assert(r.recordIndex>s.recordIndex && q.recordIndex>p.recordIndex,'response precedes matched local request');
 }
 const ns=f=>BigInt(f),numbers=[...sends.values()].map(r=>r.messageAttempt).sort((a,b)=>a-b);
 assert(numbers.length>0 && numbers.length<=profile.maxAttempts && numbers.every((x,i)=>x===i+1),'contiguous attempts 1..A');
 const rto=ns(profile.rtoNs),dcap=ns(profile.maxRetryDispatchLagNs),rcap=ns(profile.maxSuccessfulResponseLatencyNs);
 const rtos=bucket(ini.filter(r=>r.eventType==='RTO_EXPIRED'),r=>r.messageAttempt);
 for(const r of rtos.values()){
  const sent=sends.get(canonical(r.messageAttempt));
  assert(sent && ns(r.timeoutDeadlineMonoNs)===ns(sent.sendtoReturnMonoNs)+rto && r.recordIndex>sent.recordIndex,'RTO deadline/order');
 }
 const start=ns(sends.get('1').sendtoReturnMonoNs),deadline=start+BigInt(profile.maxAttempts)*rto;
 const violations=new Set(),attempts=[],lags=[];
 for(const a of numbers){
  const r=sends.get(canonical(a)),returned=ns(r.sendtoReturnMonoNs);let lag=null,rtoId=null;
  if(a>1){
   const prior=sends.get(canonical(a-1)),timeout=rtos.get(canonical(a-1));
   assert(timeout && prior.recordIndex<timeout.recordIndex && timeout.recordIndex<r.recordIndex &&
     ns(r.sendtoCallStartMonoNs)>=ns(timeout.timeoutCallbackMonoNs) && returned>ns(prior.sendtoReturnMonoNs),'retry lacks prior RTO/callback');
   lag=returned-ns(timeout.timeoutDeadlineMonoNs);assert(lag>=0n,'negative retry lag');
   lags.push(lag);rtoId=eventId(timeout);if(lag>dcap)violations.add('D_CAP');
  }
  if(returned>=deadline)violations.add('ATTEMPT_SEND_CUTOFF');
  attempts.push({messageAttempt:a,initiatorEventId:eventId(r),peerRequestEventId:eventId(reqPair.get(eventId(r))),
   sendtoReturnMonoNs:String(returned),requestPayloadSha256:r.requestPayloadSha256,rtoEventId:rtoId,retryDispatchLagNs:lag===null?null:String(lag)});
 }
 if(lags.length<claim.minimumRetryTransitions)violations.add('MIN_RETRY_TRANSITIONS');
 const acceptedRows=respR.filter(r=>r.accepted===true);assert(acceptedRows.length<=1,'multiple accepted responses');
 let accepted=null,latency=null;
 if(acceptedRows.length){
  const r=acceptedRows[0],s=sends.get(canonical(r.responseToAttempt)),sent=ns(s.sendtoReturnMonoNs),semantic=ns(r.semanticDecisionMonoNs);
  assert(r.recordIndex>Math.max(...reqS.map(x=>x.recordIndex)),'accepted response before all sends');
  latency=semantic-sent;assert(latency>=0n,'negative latency');
  if(latency>rcap)violations.add('RMAX_CAP');
  if(semantic>=(sent+rto<deadline?sent+rto:deadline))violations.add('RESPONSE_SEMANTIC_CUTOFF');
  accepted={responseToAttempt:r.responseToAttempt,initiatorEventId:eventId(r),peerResponseEventId:eventId(respPair.get(eventId(r))),
   receiveMonoNs:r.recvfromReturnMonoNs,semanticDecisionMonoNs:r.semanticDecisionMonoNs,requestPayloadSha256:r.requestPayloadSha256,responsePayloadSha256:r.payloadSha256};
 }
 if(term.state==='COMPLETED'){assert(accepted!==null,'completed without accepted response');if(!claim.allowedTerminalSemantics.includes(term.semantic))violations.add('TERMINAL_SEMANTIC');}
 else {assert(accepted===null,'failed with accepted response');violations.add('TERMINAL_FAILED');}
 if(claim.claimMetric==='RETRY_DISPATCH_LAG' && !lags.length)violations.add('RETRY_NOT_OBSERVED');
 if(claim.claimMetric==='SUCCESSFUL_RESPONSE_LATENCY' && latency===null)violations.add('LATENCY_NOT_OBSERVED');
 return {operationStartMonoNs:String(start),operationDeadlineMonoNs:String(deadline),sendAttempts:attempts,
 acceptedResponse:accepted,terminal:term,peerTerminal:peerTerm,
 metrics:{attemptCount:numbers.length,observedRetryDispatchLagNs:lags.length?String(lags.reduce((a,b)=>a>b?a:b)):null,
 observedSuccessfulResponseLatencyNs:latency===null?null:String(latency)},
 violations:[...violations].sort(),result:violations.size?'SYNTHETIC_FAIL':'SYNTHETIC_PASS'};
}
function build(payload) {
 const pinned=snapshot();
 const names=['schedule','registry','plan','identity','client','server','preregistration'];
 const required=[...names.map(n=>n+'Base64'),'sourceInputsBase64','expectedRegistrySha256','expectedPlanSha256',
 'expectedClientSha256','expectedServerSha256','logicalOperationId'];
 const optional=['expectedBlockBase64','expectedBlockSha256'];
 assert(object(payload) && required.every(k=>Object.hasOwn(payload,k)) &&
 Object.keys(payload).every(k=>required.includes(k)||optional.includes(k)),'closed mandatory transport fields');
 assert(Object.hasOwn(payload,optional[0])===Object.hasOwn(payload,optional[1]),'candidate block bytes/digest pair required');
 const raw=Object.fromEntries(names.map(n=>[n,base64(payload[n+'Base64'],n)]));
 for(const n of ['registry','plan','client','server']){
  const key='expected'+n[0].toUpperCase()+n.slice(1)+'Sha256';
  assert(typeof payload[key]==='string' && /^[0-9a-f]{64}$/.test(payload[key]) && sha(raw[n])===payload[key],'external exact digest mismatch: '+n);
 }
 assert(sha(raw.preregistration)===PINS['../rdinp-v3b0-clock-qualification-v3-preregistration-draft.md'],'actual preregistration pin');
 assert(object(payload.sourceInputsBase64) && Object.keys(payload.sourceInputsBase64).length===3,'three source bytes required');
 for(const [p,v] of Object.entries(payload.sourceInputsBase64))base64(v,'source '+p,true);
 const schedule=parse(raw.schedule,'schedule'),registry=parse(raw.registry,'registry'),plan=parse(raw.plan,'plan'),key=parse(raw.identity,'identity');
 for(const doc of [schedule,registry,plan])guard(doc);
 assert(Array.isArray(plan.keys) && plan.keys.length<=4096,'plan row capacity');
 const schemas={};for(const n of ['event','block','semantic','oldSchema']){schemas[n]=parse(pinned[FILE[n]],n+' Schema');schemaCheck(schemas[n]);}
 validate(key,schemas.block.properties.plannedKey,schemas.block,'selected identity');
 assert(plan.keys.some(k=>canonical(k)===canonical(key)),'selected full key absent from plan');
 // The preserved Node identity verifier checks exact schemas and complete registry->plan
 // expansion. Generated MISSING entries are only context validation, never block samples.
 const missing={evaluationVersion:'rdinp-v3b0-d7-fault-identity-evaluation-v3-candidate',evaluationStatus:'SYNTHETIC_ONLY',
 sourcePlanSha256:sha(raw.plan),qualified:false,entries:plan.keys.map(k=>({...k,result:'MISSING_EVIDENCE'}))};
 const childPayload={scheduleBase64:payload.scheduleBase64,registryBase64:payload.registryBase64,planBase64:payload.planBase64,
 evaluationBase64:encode(missing).toString('base64'),sourceInputsBase64:payload.sourceInputsBase64,preregistrationBase64:payload.preregistrationBase64};
 const child=cp.spawnSync(process.execPath,[path.resolve(__dirname,'../rdinp-v3b0-d7-registry-v3-candidate/verify_identity_chain_v3_node.js')],
 {input:encode(childPayload),timeout:30000,maxBuffer:MAX,windowsHide:true});
 assert(!child.error && child.status===0 && child.signal===null,'Node identity context rejected');
 const audit=parse(child.stdout,'Node context audit');guard(audit);
 assert(audit.identityCompatible===true && audit.allPinnedSchemasValidated===true &&
 audit.sourceInputBytesVerified===true && audit.preregistrationBytesVerified===true &&
 audit.freezeReady===false && audit.hostQualified===false && audit.qualificationStatus===Q &&
 audit.expectedKeys===plan.keys.length && audit.plannedKeys===plan.keys.length && audit.observedKeys===plan.keys.length,'Node context gates');
 const claims=registry.claims.filter(c=>c.claimId===key.claimId);assert(claims.length===1,'unique full claim');const claim=claims[0];
 const source={sourceScheduleSha256:sha(raw.schedule),sourceRegistrySha256:sha(raw.registry),sourcePlanSha256:sha(raw.plan),claimInputSha256:sha(encode(claim))};
 const client=ledger(raw.client,'CLIENT',key,source,schemas.event),server=ledger(raw.server,'SERVER',key,source,schemas.event);
 for(const f of ['studyRunId','attemptOrdinal','logicalOperationId','initiator'])assert(client[0][f]===server[0][f],'cross-endpoint context: '+f);
 assert(typeof payload.logicalOperationId==='string' && client[0].logicalOperationId===payload.logicalOperationId,'explicit logical operation');
 assert(client[0].initiator===claim.initiator,'registered initiator');
 const profile=parse(pinned[FILE.profile],'Profile'),inventory=parse(pinned[FILE.inventory],'inventory');
 validate(profile,schemas.semantic);
 let oldCompatible=true;try{validate(profile,schemas.oldSchema);}catch(_){oldCompatible=false;}
 assert(oldCompatible===false,'preserved old Profile conflict unexpectedly changed');
 assert(profile.maxAttempts===9,'fixed synthetic A');
 for(const f of ['rtoNs','maxRetryDispatchLagNs','maxSuccessfulResponseLatencyNs'])assert(claim[f]===profile[f],'registered cap differs: '+f);
 const margin=BigInt(profile.rtoNs)-8n*BigInt(profile.maxRetryDispatchLagNs)-BigInt(profile.maxSuccessfulResponseLatencyNs);
 assert(margin>0n && BigInt(claim.strictA9MarginNs)===margin,'strict synthetic margin');
 const families=inventory.operationFamilies.filter(f=>f.operationClassId===key.operationClassId);assert(families.length===1,'unique inventory family');
 const family=families[0],role=family.initiator==='client_to_server'?'CLIENT':'SERVER';
 assert(claim.initiator===role,'inventory initiator');
 assert(client[0].localClockDomainId!==server[0].localClockDomainId,'distinct endpoint clock labels');
 const reduced=reduce(role==='CLIENT'?client:server,role==='CLIENT'?server:client,claim,family,profile);
 const falseFlags=Object.fromEntries(FALSE.map(f=>[f,false]));
 const block={...falseFlags,...reduced,recordVersion:'RDINP-D7-IDENTITY-BLOCK-V1-CANDIDATE',qualificationStatus:Q,
 identityBindingKind:BINDING,rawLedgerBindingMode:'EXPLICIT_CALLER_DIGESTS_NOT_MANIFEST_ATTESTATION',plannedKey:key,
 sourceBindings:{...source,clientLedgerSha256:sha(raw.client),serverLedgerSha256:sha(raw.server),
 timingProfileSha256:sha(pinned[FILE.profile]),timingProfileSourceSchemaSha256:sha(pinned[FILE.oldSchema]),
 profileConsumptionSchemaSha256:sha(pinned[FILE.semantic]),operationInventorySha256:sha(pinned[FILE.inventory]),preregistrationSha256:sha(raw.preregistration)},
 operationContext:{studyRunId:client[0].studyRunId,attemptOrdinal:client[0].attemptOrdinal,logicalOperationId:payload.logicalOperationId,
 initiator:role,clientClockDomainId:client[0].localClockDomainId,serverClockDomainId:server[0].localClockDomainId},
 sourceEventIds:{CLIENT:client.map(eventId),SERVER:server.map(eventId)}};
 validate(block,schemas.block);const blockRaw=encode(block);let compared=false;
 if(Object.hasOwn(payload,'expectedBlockBase64')){
  const expected=base64(payload.expectedBlockBase64,'expected block');
  assert(sha(expected)===payload.expectedBlockSha256,'expected block exact digest');
  validate(parse(expected,'expected block'),schemas.block);
  assert(expected.equals(blockRaw),'independent byte-recomputed block mismatch');compared=true;
 }
 return {...falseFlags,valid:true,errors:[],missingEvidence:false,qualificationStatus:Q,block,blockRawBase64:blockRaw.toString('base64'),
 blockSha256:sha(blockRaw),independentBlockBytesCompared:compared,fullIdentityAndRawEventBindingsCompared:true,
 localTimingRecomputed:true,endpointPayloadRecordsPaired:true,legacyProjectionUsed:false,
 oldProfileSchemaCompatible:false,profileConsumptionSchemaValidated:true,pythonChildUsed:false};
}
function run(payload) {
 try{return build(payload);}catch(e){return {...Object.fromEntries(FALSE.map(f=>[f,false])),valid:false,errors:[e.name+': '+e.message],
 missingEvidence:e instanceof MissingEndpointEvidence,qualificationStatus:Q,pythonChildUsed:false};}
}
module.exports={run,PINS,FALSE};
if(require.main===module){
 let size=0,chunks=[],excess=false;
 process.stdin.on('data',c=>{size+=c.length;if(size>MAX_TRANSPORT){excess=true;chunks=[];}else if(!excess)chunks.push(c);});
 process.stdin.on('end',()=>{
  let out;try{assert(!excess,'transport byte capacity exceeded');out=run(parse(Buffer.concat(chunks),'transport',MAX_TRANSPORT));}
  catch(e){out={...Object.fromEntries(FALSE.map(f=>[f,false])),valid:false,errors:[e.name+': '+e.message],
   missingEvidence:false,qualificationStatus:Q,pythonChildUsed:false};}
  process.stdout.write(encode(out).toString('utf8')+'\n');process.exitCode=out.valid?0:1;
 });
}

