'use strict';
// Independent supplied-history join. No actual egress/capture/timing/effect claim.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const prefixGate=require('./signed_client_prefix_node_v1'),ingress=require('./signed_http_request_node_v1');
const {parseUniqueIntegerJson,canonicalize}=require('./local_evidence_bundle_node_v1');
const PINS=Object.freeze({...prefixGate.PINS,
  'signed_client_prefix_node_v1.js':'4c09b673565c1a909780aae8ba4d7c7a94d9592a78af5aa941f82e8ad97d2aa2'});
const MAX_HISTORY_BYTES=16*1024*1024;
const PHASES=['INTENT_INITIAL','INTENT_REPLAY','COMMIT_INITIAL','COMMIT_REPLAY'];
const STABLE=['protocol','version','messageType','negotiationId','intentId','requestId','operationId',
  'compositionProfileDigest','phasePlanSha256','sender','recipient','body'];
const FALSE_GATES=['trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
  'noncePersistenceVerified','captureProvenanceVerified','requestAttemptHistoryVerified','actualRequestEgressVerified',
  'responseArrivalVerified','actualHttpRouteVerified','planSourceAuthenticated','timingContractDigestVerified',
  'compositionProfileQualified','operationPrerequisitesVerified','resourceEffectsIndependentlyVerified','deadlineIndependentlyVerified',
  'futureLossBoundQualified','knownTerminalVerified','recoveryWindowVerified','safeToApplyResourceEffect',
  'publicationEligible','hostEvidenceQualified','fullProtocolQualified'];
const assert=(ok,msg)=>{if(!ok)throw new Error(msg);};
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const keyId=m=>canonicalize([m.sender.agentId,m.sender.role,...['kid','alg','format'].map(n=>m.signature[n])]).toString('utf8');
const stable=m=>canonicalize(Object.fromEntries(STABLE.map(n=>[n,m[n]])));

function auditSignedClientHistory(planRaw,pairs,histories,bindingsRaw,expectedNegotiationId,expectedInitiator,expectedResponder){
  const result={valid:false,errors:[],prefixAudit:null,historyChecks:[],suppliedHistoryBindingVerified:false,
    suppliedHistoryRequestsSignatureVerified:false,suppliedHistoryMessageIdsAndNoncesUnique:false,
    localPrefixCandidateTerminal:null,localCandidateTerminalDerived:false,suppliedRequestOccurrences:0,
    distinctSignedRequestsChecked:0,remoteResourceOutcome:'UNKNOWN',
    signatureScope:'SELECTED_PREFIX_AND_SUPPLIED_REQUEST_HISTORY_ONLY',acceptanceScope:'SIGNED_CLIENT_HISTORY_NODE_V1_REFERENCE_ONLY',
    status:'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'};
  FALSE_GATES.forEach(n=>result[n]=false);
  try{
    assert(Array.isArray(histories)&&histories.length<=4,'zero to four supplied phase histories required');
    let totalBytes=0;
    for(const history of histories){
      assert(Array.isArray(history)&&history.length>=1&&history.length<=289,'nonempty bounded supplied request sequence required');
      for(const raw of history){assert(Buffer.isBuffer(raw)&&raw.length<=2*1024*1024,'bounded raw history request bytes required');
        totalBytes+=raw.length;assert(totalBytes<=MAX_HISTORY_BYTES,'supplied histories exceed local tool byte cap');}
    }
    for(const[name,digest]of Object.entries(PINS))assert(sha(fs.readFileSync(path.join(__dirname,name)))===digest,
      'unreviewed signed client history dependency bytes: '+name);
    const audited=prefixGate.auditSignedClientPrefix(planRaw,pairs,bindingsRaw,expectedNegotiationId,expectedInitiator,expectedResponder);
    result.prefixAudit=audited;assert(audited.valid,'selected prefix rejected: '+audited.errors.join('; '));
    assert(histories.length===pairs.length,'exactly one supplied history per selected phase required');
    const plan=parseUniqueIntegerJson(planRaw),bindings=parseUniqueIntegerJson(bindingsRaw),keys=new Map();
    for(const b of bindings.bindings)keys.set(canonicalize(['agentId','role','kid','alg','format'].map(n=>b[n])).toString('utf8'),b.publicKeySpkiPem);
    const ids=new Set(),nonces=new Set();
    for(let i=0;i<pairs.length;i++){
      const[selectedRaw,responseRaw]=pairs[i],history=histories[i],policy=plan.phases[i];
      assert(history.length<=policy.maxAttempts,'supplied raw occurrences exceed exact phase attempt budget');
      assert(history.some(raw=>raw.equals(selectedRaw)),'supplied history omits exact selected request wire bytes');
      assert(responseRaw!==null||history.at(-1).equals(selectedRaw),'outstanding selected request is not final supplied occurrence');
      const selected=parseUniqueIntegerJson(selectedRaw),selectedStable=stable(selected),attempts=new Map(),signatures=new Set();
      let previous=0;
      for(const raw of history){
        const request=parseUniqueIntegerJson(raw),id=keyId(request);
        assert(keys.has(id),'history request has no exact caller five-field key binding');
        const checked=ingress.auditSignedHttpRequest(planRaw,raw,i<2?'intents':'commits',expectedNegotiationId,PHASES[i],
          expectedInitiator,expectedResponder,request.signature.kid,keys.get(id));
        assert(checked.valid,'history request rejected: '+checked.errors.join('; '));
        assert(stable(request).equals(selectedStable),'history request changes selected stable logical operation');
        const attempt=request.messageAttempt;assert(attempt>=previous,'supplied attempt occurrence order regressed');previous=attempt;
        if(attempts.has(attempt)){assert(raw.equals(attempts.get(attempt)),'one supplied attempt changed raw signed wire bytes');continue;}
        assert(attempt===attempts.size+1,'supplied distinct attempts must start at one without gaps');
        assert(!ids.has(request.messageId)&&!nonces.has(request.signature.nonce),'distinct supplied request reuses messageId or nonce');
        assert(!signatures.has(request.signature.value),'new attempt reuses signature value');
        ids.add(request.messageId);nonces.add(request.signature.nonce);signatures.add(request.signature.value);attempts.set(attempt,raw);
      }
      if(responseRaw!==null){const response=parseUniqueIntegerJson(responseRaw);
        assert(!ids.has(response.messageId)&&!nonces.has(response.signature.nonce),'selected response reuses a supplied request/response identity');
        ids.add(response.messageId);nonces.add(response.signature.nonce);}
      result.historyChecks.push({phaseId:PHASES[i],suppliedRawOccurrences:history.length,distinctAttempts:attempts.size,
        byteIdenticalRepeatOccurrences:history.length-attempts.size,selectedAttempt:selected.messageAttempt,
        selectedRequestWireSha256:sha(selectedRaw),attemptWireSha256:Object.fromEntries([...attempts].map(([n,raw])=>[String(n),sha(raw)])),
        suppliedOccurrenceWireSha256:history.map(sha)});
      result.suppliedRequestOccurrences+=history.length;result.distinctSignedRequestsChecked+=attempts.size;
    }
    Object.assign(result,{valid:true,suppliedHistoryBindingVerified:true,suppliedHistoryRequestsSignatureVerified:histories.length>0,
      suppliedHistoryMessageIdsAndNoncesUnique:true,localPrefixCandidateTerminal:audited.candidateTerminal,
      localCandidateTerminalDerived:audited.localCandidateTerminalDerived});
  }catch(error){result.errors.push(error.message);}
  return result;
}
module.exports={auditSignedClientHistory,PINS,MAX_HISTORY_BYTES};
