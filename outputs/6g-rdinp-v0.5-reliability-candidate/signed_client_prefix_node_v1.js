'use strict';
// Independent selected-prefix state fold. Does not send, time or apply effects.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const pairGate=require('./signed_http_pair_node_v1'),ingress=require('./signed_http_request_node_v1');
const {parseUniqueIntegerJson,canonicalize}=require('./local_evidence_bundle_node_v1');
const {auditPlan}=require('./negotiation_semantics_node_v1');
const PINS=Object.freeze({...pairGate.PINS,
  'signed_http_pair_node_v1.js':'626beff383166367a914cc3b538a84552b6b319514e08b87a37236ee97efa0b1',
  'local-message-key-bindings-v1.schema.json':'f08d025a86f897e755c37169c1f9683116de2f090e1426bec94c231e2e56475a'});
const PHASES=['INTENT_INITIAL','INTENT_REPLAY','COMMIT_INITIAL','COMMIT_REPLAY'];
const STABLE=['protocol','version','messageType','negotiationId','intentId','requestId','operationId',
  'compositionProfileDigest','phasePlanSha256','sender','recipient','body'];
const GLOBAL=['negotiationId','intentId','compositionProfileDigest','phasePlanSha256','sender','recipient'];
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const assert=(ok,msg)=>{if(!ok)throw new Error(msg);};
const equal=(a,b)=>canonicalize(a).equals(canonicalize(b));
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const closed=(v,fields)=>object(v)&&equal(Object.keys(v).sort(),[...fields].sort());
const text=(v,max=128)=>typeof v==='string'&&[...v].length>=1&&[...v].length<=max;
const keyId=item=>canonicalize(['agentId','role','kid','alg','format'].map(n=>item[n])).toString('utf8');
const project=(item,names)=>Object.fromEntries(names.map(n=>[n,item[n]]));

function auditSignedClientPrefix(planRaw,pairs,bindingsRaw,expectedNegotiationId,expectedInitiator,expectedResponder){
  const result={valid:false,errors:[],state:'AWAIT_INTENT_INITIAL_DECISION',candidateTerminal:null,
    expectedNextPhase:PHASES[0],pairedPhases:0,pendingRequests:0,transitionLog:[],selectedMessageChecks:[],
    callerBindingsValidated:false,suppliedMessageIdsAndNoncesUnique:false,signedSelectedMessagesVerified:false,
    localIntentReplayConfirmed:false,localCommitReplayConfirmed:false,commitBoundToConfirmedOffer:false,
    localCandidateTerminalDerived:false,remoteResourceOutcome:'UNKNOWN',signatureScope:'SUPPLIED_SELECTED_PREFIX_MESSAGES_ONLY',
    acceptanceScope:'SIGNED_CLIENT_PREFIX_NODE_V1_REFERENCE_ONLY',status:'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'};
  for(const n of ['trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified','noncePersistenceVerified',
    'captureProvenanceVerified','requestAttemptHistoryVerified','actualRequestEgressVerified','responseArrivalVerified','actualHttpRouteVerified',
    'planSourceAuthenticated','timingContractDigestVerified','compositionProfileQualified','operationPrerequisitesVerified',
    'resourceEffectsIndependentlyVerified','deadlineIndependentlyVerified','futureLossBoundQualified','knownTerminalVerified',
    'recoveryWindowVerified','safeToApplyResourceEffect','publicationEligible','hostEvidenceQualified','fullProtocolQualified'])result[n]=false;
  try{
    assert(Buffer.isBuffer(planRaw)&&planRaw.length<=2*1024*1024&&Buffer.isBuffer(bindingsRaw)&&bindingsRaw.length<=128*1024,
      'bounded plan/canonical caller-binding bytes required');
    assert(Array.isArray(pairs)&&pairs.length<=4,'zero to four selected phase entries required');
    pairs.forEach((p,i)=>{
      assert(Array.isArray(p)&&p.length===2&&Buffer.isBuffer(p[0])&&p[0].length<=2*1024*1024,'bounded request/response entry required');
      assert(p[1]===null?i===pairs.length-1:Buffer.isBuffer(p[1])&&p[1].length<=2*1024*1024,'only last response may be absent');
    });
    for(const id of [expectedNegotiationId,expectedInitiator,expectedResponder]){assert(text(id),'bounded caller identity required');canonicalize(id);}
    assert(expectedInitiator!==expectedResponder,'distinct caller participants required');
    for(const [name,digest]of Object.entries(PINS))assert(sha(fs.readFileSync(path.join(__dirname,name)))===digest,
      'unreviewed signed client prefix dependency bytes: '+name);
    const plan=parseUniqueIntegerJson(planRaw),bindings=parseUniqueIntegerJson(bindingsRaw);canonicalize(plan);canonicalize(bindings);
    const checkedPlan=auditPlan(plan);assert(checkedPlan.valid,'plan rejected: '+checkedPlan.errors.join('; '));
    // Fixed closed template for this exact pinned bindings Schema, not generic Schema validation.
    assert(closed(bindings,['contract','status','bindings'])&&bindings.contract==='RDINP-LOCAL-MESSAGE-KEY-BINDINGS-V1-CANDIDATE'&&
      bindings.status==='UNTRUSTED_CALLER_INPUT'&&Array.isArray(bindings.bindings)&&bindings.bindings.length>=1&&bindings.bindings.length<=16,
      'caller roster closed shape/constants');
    assert(canonicalize(bindings).equals(bindingsRaw),'caller roster must be canonical integer-profile JCS bytes');
    const keys=new Map();
    for(const entry of bindings.bindings){
      assert(closed(entry,['agentId','role','kid','alg','format','publicKeySpkiPem'])&&text(entry.agentId)&&text(entry.kid)&&
        ['INITIATOR','RESPONDER'].includes(entry.role)&&entry.alg==='ES256'&&['JWS-COMPACT-DETACHED','COSE-SIGN1-DETACHED'].includes(entry.format)&&
        text(entry.publicKeySpkiPem,4096),'caller binding closed fields');
      const id=keyId(entry);assert(!keys.has(id),'duplicate caller five-field key identity');
      assert(/^[\x00-\x7f]*$/.test(entry.publicKeySpkiPem)&&entry.publicKeySpkiPem.trimStart().startsWith('-----BEGIN PUBLIC KEY-----'),
        'caller public SPKI PEM required');
      const key=crypto.createPublicKey(entry.publicKeySpkiPem);assert(key.asymmetricKeyType==='ec'&&key.asymmetricKeyDetails.namedCurve==='prime256v1',
        'caller ES256 P-256 key required');keys.set(id,entry.publicKeySpkiPem);
    }
    Object.assign(result,{callerBindingsValidated:true,planWireSha256:sha(planRaw),bindingsWireSha256:sha(bindingsRaw)});
    const lookup=m=>{const id=keyId({...m.sender,...project(m.signature,['kid','alg','format'])});
      assert(keys.has(id),'selected message has no exact caller five-field key binding');return keys.get(id);};
    const messages=[],ids=new Set(),nonces=new Set();
    for(let i=0;i<pairs.length;i++){
      assert(result.candidateTerminal===null,'selected entry after local candidate stop');
      const [requestRaw,responseRaw]=pairs[i],request=parseUniqueIntegerJson(requestRaw),family=i<2?'intents':'commits',qkey=lookup(request);
      const response=responseRaw===null?null:parseUniqueIntegerJson(responseRaw);
      const checked=response===null?ingress.auditSignedHttpRequest(planRaw,requestRaw,family,expectedNegotiationId,PHASES[i],
        expectedInitiator,expectedResponder,request.signature.kid,qkey):pairGate.auditSignedHttpPair(planRaw,requestRaw,responseRaw,
        family,expectedNegotiationId,PHASES[i],expectedInitiator,expectedResponder,request.signature.kid,qkey,response.signature.kid,lookup(response));
      assert(checked.valid,'selected phase rejected: '+checked.errors.join('; '));
      assert(!messages.length||GLOBAL.every(n=>equal(request[n],messages[0][0][n])),'cross-phase negotiation/intent/profile/participants changed');
      if(i===1||i===3)assert(equal(project(request,STABLE),project(messages[i-1][0],STABLE)),'replay request changed stable logical operation');
      if(i===2){const[first,offer]=messages[0];
        assert(request.requestId!==first.requestId&&request.operationId!==first.operationId,'COMMIT reuses INTENT identity');
        assert(['reservationId','resourceEpoch','fencingToken','decisionDigest'].every(n=>request.body[n]===offer.body[n]),
          'COMMIT not bound to replay-confirmed OFFER');
      }
      const current=response===null?[request]:[request,response];
      assert(current.every(m=>!ids.has(m.messageId)&&!nonces.has(m.signature.nonce)),'cross-phase selected messageId/nonce reused');
      current.forEach(m=>{ids.add(m.messageId);nonces.add(m.signature.nonce);});
      if(i>=2)result.commitBoundToConfirmedOffer=true;
      result.selectedMessageChecks.push({phaseId:PHASES[i],requestWireSha256:checked.requestWireSha256,
        responseWireSha256:response===null?null:checked.responseWireSha256});
      if(response===null){Object.assign(result,{pendingRequests:1,state:'AWAIT_'+PHASES[i]+(i<2?'_DECISION':'_RECEIPT'),expectedNextPhase:PHASES[i]});
        result.transitionLog.push({phaseId:PHASES[i],state:result.state,candidateTerminal:null});break;}
      messages.push([request,response]);++result.pairedPhases;
      if(i===0)result.state='AWAIT_INTENT_REPLAY_DECISION';
      else if(i===1){
        if(!equal(messages[0][1].body,response.body))Object.assign(result,{state:'LOCAL_RECOVERY_REQUIRED',candidateTerminal:'RECOVERY_REQUIRED'});
        else{result.localIntentReplayConfirmed=true;
          if(response.body.status==='RESOURCE_REJECTED')Object.assign(result,{state:'LOCAL_CANDIDATE_REJECTED',candidateTerminal:'RESOURCE_REJECTED',localCandidateTerminalDerived:true});
          else result.state='AWAIT_COMMIT_INITIAL_RECEIPT';}
      }else if(i===2){
        if(response.body.status==='COMMIT_NOT_APPLIED')Object.assign(result,{state:'LOCAL_RECOVERY_REQUIRED',candidateTerminal:'RECOVERY_REQUIRED'});
        else result.state='AWAIT_COMMIT_REPLAY_RECEIPT';
      }else if(response.body.status!=='RESOURCE_COMMITTED'||!equal(messages[2][1].body,response.body))
        Object.assign(result,{state:'LOCAL_RECOVERY_REQUIRED',candidateTerminal:'RECOVERY_REQUIRED'});
      else Object.assign(result,{state:'LOCAL_CANDIDATE_COMMITTED',candidateTerminal:'RESOURCE_COMMITTED',localCommitReplayConfirmed:true,localCandidateTerminalDerived:true});
      result.expectedNextPhase=result.candidateTerminal===null?PHASES[i+1]:null;
      result.transitionLog.push({phaseId:PHASES[i],state:result.state,candidateTerminal:result.candidateTerminal});
    }
    Object.assign(result,{valid:true,suppliedMessageIdsAndNoncesUnique:true,signedSelectedMessagesVerified:pairs.length>0});
  }catch(error){result.errors.push(error.message);}
  return result;
}
module.exports={auditSignedClientPrefix,PINS};
