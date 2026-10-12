#!/usr/bin/env node
'use strict';
// Independent raw-input-bound seven-field aggregation. Never trust an opaque block.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const BASE=path.resolve(__dirname,'../rdinp-v3b0-d7-identity-node-candidate-v1');
const U=require(path.join(BASE,'strict_json_schema_v1.js'));
const blockBuilder=require(path.join(BASE,'build_identity_block_node_v1.js'));
const {assert,sha,object,parse,encode,canonical,schemaCheck,validate}=U;
const Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED';
const ID=['claimId','operationClassId','stratumId','runtimeStratumId','faultStratumId','claimMetric','independentBlockId'];
const FALSE=[...blockBuilder.FALSE,'statisticalConclusionComputed'];
const MAX=16*1024*1024;
const PINS={
'../rdinp-v3b0-d7-identity-node-candidate-v1/strict_json_schema_v1.js':'90294044cd8602b9104c8afac6ec88cc36eeef1e8c3ab9946b328bc5d98bc00b',
'../rdinp-v3b0-d7-identity-node-candidate-v1/build_identity_block_node_v1.js':'803ccecb46d8e67b35fde1c2ab8f975dcb52f89eaf686922377b3bdbf5e10bdd',
'../rdinp-v3b0-d7-registry-v3-candidate/verify_identity_chain_v3_node.js':'467547df580707ee394a109754e52c001e97d97603d4ca3389066fb751f2a172',
'raw-input-bundles-v1-candidate.schema.json':'fb6e51347fbd2fb72b1b26263ed6ad3d55a4b8ffe4dc5a490a7f6f88e553b313',
'raw-bound-evaluation-v1-candidate.schema.json':'ee7054b2e7fa90e2fa38cca690e2f69e1234b2d3f3602ae419300123b1029e4f',
'../rdinp-v3b0-clock-qualification-v3-preregistration-draft.md':'1d5700354dcd5090fd12ac94fda93492589f87815a35be87946320b7ec00af89'
};
function snapshot(){
 const out=Object.create(null);
 for(const [rel,h] of Object.entries(PINS)){const b=fs.readFileSync(path.resolve(__dirname,rel));assert(sha(b)===h,'aggregate dependency pin drift: '+rel);out[rel]=b;}
 for(const [rel,h] of Object.entries(blockBuilder.PINS))assert(sha(fs.readFileSync(path.resolve(BASE,rel)))===h,'block dependency pin drift: '+rel);
 return out;
}
function decode(v,label,empty=false){
 assert(typeof v==='string' && v.length<=Math.ceil(MAX/3)*4,'bounded base64: '+label);
 const b=Buffer.from(v,'base64');assert(b.toString('base64')===v && b.length<=MAX && (empty||b.length>0),'exact base64: '+label);return b;
}
function guard(v){
 const names=new Set([...FALSE,'qualified','approved','formalHostRunAllowed','freezeReady','hostQualified']);
 if(Array.isArray(v))v.forEach(guard);
 else if(object(v))for(const [k,x] of Object.entries(v)){if(names.has(k))assert(x===false,'qualification promotion '+k);guard(x);}
}
const identity=k=>canonical(ID.map(f=>k[f]));
function compare(a,b){for(const f of ID){if(a[f]<b[f])return -1;if(a[f]>b[f])return 1;}return 0;}
function context(payload,raw,plan){
 const missing={evaluationVersion:'rdinp-v3b0-d7-fault-identity-evaluation-v3-candidate',evaluationStatus:'SYNTHETIC_ONLY',
 sourcePlanSha256:sha(raw.plan),qualified:false,entries:plan.keys.map(k=>({...k,result:'MISSING_EVIDENCE'}))};
 const p={scheduleBase64:payload.scheduleBase64,registryBase64:payload.registryBase64,planBase64:payload.planBase64,
 evaluationBase64:encode(missing).toString('base64'),sourceInputsBase64:payload.sourceInputsBase64,preregistrationBase64:payload.preregistrationBase64};
 const c=cp.spawnSync(process.execPath,[path.resolve(__dirname,'../rdinp-v3b0-d7-registry-v3-candidate/verify_identity_chain_v3_node.js')],
 {input:encode(p),timeout:30000,maxBuffer:MAX,windowsHide:true});
 assert(!c.error && c.status===0 && c.signal===null,'aggregate Node identity context rejected');
 const a=parse(c.stdout,'context diagnostic');guard(a);
 assert(a.identityCompatible===true && a.allPinnedSchemasValidated===true && a.sourceInputBytesVerified===true &&
 a.preregistrationBytesVerified===true && a.expectedKeys===plan.keys.length && a.plannedKeys===plan.keys.length &&
 a.observedKeys===plan.keys.length && a.freezeReady===false && a.hostQualified===false && a.qualificationStatus===Q,'context gates');
}
function entry(key){
 return {plannedKey:key,result:'MISSING_EVIDENCE',evidenceState:'ABSENT_BUNDLE',canonicalInputBundleSha256:null,
 clientLedgerSha256:null,serverLedgerSha256:null,recomputedBlockSha256:null,recordedBlockSha256:null,
 recordedBlockCompared:false,blockSourceBindings:null,missingEvidenceCause:null};
}
function build(payload){
 const pinned=snapshot(),names=['schedule','registry','plan','inputBundles','preregistration'];
 const fields=[...names.map(n=>n+'Base64'),'expectedRegistrySha256','expectedPlanSha256','expectedInputBundlesSha256','sourceInputsBase64'];
 assert(object(payload) && Object.keys(payload).length===fields.length && fields.every(k=>Object.hasOwn(payload,k)),'closed nine-field aggregate transport');
 const raw=Object.fromEntries(names.map(n=>[n,decode(payload[n+'Base64'],n)]));
 for(const n of ['registry','plan','inputBundles']){
 const h=payload['expected'+n[0].toUpperCase()+n.slice(1)+'Sha256'];
 assert(typeof h==='string' && /^[0-9a-f]{64}$/.test(h) && sha(raw[n])===h,'external digest drift '+n);}
 assert(sha(raw.preregistration)===PINS['../rdinp-v3b0-clock-qualification-v3-preregistration-draft.md'],'actual pinned preregistration');
 assert(object(payload.sourceInputsBase64) && Object.keys(payload.sourceInputsBase64).length===3,'three supplied source bytes');
 for(const [p,v] of Object.entries(payload.sourceInputsBase64))decode(v,p,true);
 const schedule=parse(raw.schedule,'schedule'),registry=parse(raw.registry,'registry'),plan=parse(raw.plan,'plan');
 [schedule,registry,plan].forEach(guard);
 assert(Array.isArray(plan.keys) && plan.keys.length>0 && plan.keys.length<=4096,'bounded nonempty plan');
 context(payload,raw,plan);
 const bundleSchema=parse(pinned['raw-input-bundles-v1-candidate.schema.json'],'bundle Schema'),
 evalSchema=parse(pinned['raw-bound-evaluation-v1-candidate.schema.json'],'evaluation Schema');
 schemaCheck(bundleSchema);schemaCheck(evalSchema);
 const bundles=parse(raw.inputBundles,'input bundles');validate(bundles,bundleSchema);
 const keys=new Map(plan.keys.map(k=>[identity(k),k]));assert(keys.size===plan.keys.length,'duplicate plan key');
 const submitted=new Map();
 for(const bundle of bundles){
  const id=identity(bundle.plannedKey);assert(keys.has(id) && !submitted.has(id),'unplanned/duplicate submitted key');
  const key=keys.get(id),slot=entry(key),client=decode(bundle.clientLedgerBase64,'client ledger'),server=decode(bundle.serverLedgerBase64,'server ledger');
  assert(sha(client)===bundle.expectedClientSha256 && sha(server)===bundle.expectedServerSha256,'external raw ledger digests');
  let recorded=null;
  if(bundle.recordedBlockBase64!==null){recorded=decode(bundle.recordedBlockBase64,'recorded block');assert(sha(recorded)===bundle.recordedBlockSha256,'recorded exact block digest');}
  const childPayload={scheduleBase64:payload.scheduleBase64,registryBase64:payload.registryBase64,planBase64:payload.planBase64,
  identityBase64:encode(key).toString('base64'),clientBase64:bundle.clientLedgerBase64,serverBase64:bundle.serverLedgerBase64,
  preregistrationBase64:payload.preregistrationBase64,sourceInputsBase64:payload.sourceInputsBase64,
  expectedRegistrySha256:payload.expectedRegistrySha256,expectedPlanSha256:payload.expectedPlanSha256,
  expectedClientSha256:bundle.expectedClientSha256,expectedServerSha256:bundle.expectedServerSha256,logicalOperationId:bundle.logicalOperationId};
  const child=blockBuilder.run(childPayload);
  assert(object(child) && child.qualificationStatus===Q && typeof child.valid==='boolean' &&
   typeof child.missingEvidence==='boolean' && blockBuilder.FALSE.every(f=>child[f]===false),'block child gates');guard(child);
  slot.canonicalInputBundleSha256=sha(encode(bundle));slot.clientLedgerSha256=sha(client);slot.serverLedgerSha256=sha(server);
  if(child.valid){
   assert(child.errors.length===0 && child.missingEvidence===false && child.legacyProjectionUsed===false &&
    child.oldProfileSchemaCompatible===false && child.profileConsumptionSchemaValidated===true &&
    child.fullIdentityAndRawEventBindingsCompared===true && child.localTimingRecomputed===true &&
    child.endpointPayloadRecordsPaired===true && canonical(child.block.plannedKey)===canonical(key),'complete child contract');
   const computed=decode(child.blockRawBase64,'computed block');
   assert(sha(computed)===child.blockSha256 && computed.equals(encode(child.block)),'complete block bytes/digest');
   if(recorded!==null)assert(recorded.equals(computed),'recorded block differs from new raw recomputation');
   slot.result=child.block.result;slot.evidenceState='RECOMPUTED_BLOCK';slot.recomputedBlockSha256=child.blockSha256;
   slot.recordedBlockCompared=recorded!==null;slot.recordedBlockSha256=recorded===null?null:sha(recorded);
   slot.blockSourceBindings=child.block.sourceBindings;
  }else{
   assert(child.missingEvidence===true && recorded===null &&
    !Object.hasOwn(child,'block') && !Object.hasOwn(child,'blockRawBase64') && !Object.hasOwn(child,'blockSha256'),
    'invalid bundle is not an allowed typed missing observation');
   slot.evidenceState='INCOMPLETE_ENDPOINT_RECORDS';slot.missingEvidenceCause='UNMATCHED_ENDPOINT_RECORDS_CAUSE_UNKNOWN';
  }
  submitted.set(id,slot);
 }
 const entries=[...plan.keys].sort(compare).map(k=>submitted.get(identity(k))||entry(k));
 const counts={SYNTHETIC_PASS:0,SYNTHETIC_FAIL:0,MISSING_EVIDENCE:0};entries.forEach(e=>counts[e.result]++);
 assert(Object.values(counts).reduce((a,b)=>a+b,0)===plan.keys.length,'denominator mismatch');
 const evaluation={recordVersion:'RDINP-D7-RAW-BOUND-EVALUATION-V1-CANDIDATE',qualificationStatus:Q,
 identityBindingKind:'REGISTERED_DECLARATION_NOT_ATTESTATION',qualified:false,plannedDenominator:plan.keys.length,
 submittedBundleCount:bundles.length,resultCounts:counts,
 sourceBindings:{sourceScheduleSha256:sha(raw.schedule),sourceRegistrySha256:sha(raw.registry),sourcePlanSha256:sha(raw.plan),
 inputBundlesSha256:sha(raw.inputBundles),preregistrationSha256:sha(raw.preregistration),
 inputBundleSchemaSha256:sha(pinned['raw-input-bundles-v1-candidate.schema.json']),
 evaluationSchemaSha256:sha(pinned['raw-bound-evaluation-v1-candidate.schema.json'])},
 entries,...Object.fromEntries(FALSE.map(f=>[f,false]))};
 validate(evaluation,evalSchema);const evalRaw=encode(evaluation);
 return {...Object.fromEntries(FALSE.map(f=>[f,false])),valid:true,errors:[],qualificationStatus:Q,evaluation,
 evaluationRawBase64:evalRaw.toString('base64'),evaluationSha256:sha(evalRaw),
 allSubmittedBundlesAudited:true,completeBlockCount:counts.SYNTHETIC_PASS+counts.SYNTHETIC_FAIL,
 allSubmittedBundlesRecomputed:bundles.length===counts.SYNTHETIC_PASS+counts.SYNTHETIC_FAIL,
 identityCoverageCompared:true,legacyRawBlockProjectionUsed:false,pythonChildUsed:false};
}
function run(payload){try{return build(payload);}catch(e){return {...Object.fromEntries(FALSE.map(f=>[f,false])),
 valid:false,errors:[e.name+': '+e.message],qualificationStatus:Q,pythonChildUsed:false};}}
module.exports={run,PINS,FALSE};
if(require.main===module){
 let chunks=[],n=0,large=false;process.stdin.on('data',c=>{n+=c.length;if(n>256*1024*1024){large=true;chunks=[];}else if(!large)chunks.push(c);});
 process.stdin.on('end',()=>{let out;try{assert(!large,'aggregate transport capacity');out=run(parse(Buffer.concat(chunks),'transport',256*1024*1024));}
 catch(e){out={...Object.fromEntries(FALSE.map(f=>[f,false])),valid:false,errors:[e.name+': '+e.message],qualificationStatus:Q,pythonChildUsed:false};}
 process.stdout.write(encode(out).toString('utf8')+'\n');process.exitCode=out.valid?0:1;});
}

