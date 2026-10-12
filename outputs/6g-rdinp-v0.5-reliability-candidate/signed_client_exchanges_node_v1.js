'use strict';
// Independent all-supplied arrival/response join, not transport/capture evidence.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const historyGate=require('./signed_client_history_node_v1'),pairGate=require('./signed_http_pair_node_v1');
const {parseUniqueIntegerJson,canonicalize}=require('./local_evidence_bundle_node_v1');
const PINS=Object.freeze({...historyGate.PINS,
  'signed_client_history_node_v1.js':'2e638d7bdede96f9d39025aa4fbc453156f0390ca25fac44edcc0f97fb9892b9'});
const MAX_EXCHANGE_BYTES=32*1024*1024;
const PHASES=['INTENT_INITIAL','INTENT_REPLAY','COMMIT_INITIAL','COMMIT_REPLAY'];
const FALSE_GATES=['trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
  'noncePersistenceVerified','captureProvenanceVerified','requestAttemptHistoryVerified','actualRequestEgressVerified',
  'responseArrivalVerified','actualHttpRouteVerified','planSourceAuthenticated','timingContractDigestVerified',
  'compositionProfileQualified','operationPrerequisitesVerified','resourceEffectsIndependentlyVerified','deadlineIndependentlyVerified',
  'futureLossBoundQualified','knownTerminalVerified','recoveryWindowVerified','safeToApplyResourceEffect',
  'publicationEligible','hostEvidenceQualified','fullProtocolQualified'];
const assert=(ok,msg)=>{if(!ok)throw new Error(msg);};
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
const keyId=m=>canonicalize([m.sender.agentId,m.sender.role,...['kid','alg','format'].map(n=>m.signature[n])]).toString('utf8');
const wireId=raw=>raw.toString('base64'); // exact bytes, not a hash collision assumption

function auditSignedClientExchanges(planRaw,pairs,histories,arrivals,bindingsRaw,expectedNegotiationId,expectedInitiator,expectedResponder){
  const result={valid:false,errors:[],historyAudit:null,exchangeChecks:[],suppliedArrivalResponseMappingVerified:false,
    suppliedArrivalPairSignaturesVerified:false,suppliedResponseDecisionsConsistentWithinPhase:false,suppliedSelectedPairsLocated:false,
    localPrefixCandidateTerminal:null,localCandidateTerminalDerived:false,suppliedRequestOccurrences:0,suppliedArrivalOccurrences:0,
    suppliedResponseOccurrences:0,suppliedMessageOccurrences:0,distinctSignedResponseWiresChecked:0,
    remoteResourceOutcome:'UNKNOWN',responseEgressVerified:false,
    signatureScope:'SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY',
    acceptanceScope:'SIGNED_CLIENT_EXCHANGES_NODE_V1_REFERENCE_ONLY',status:'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'};
  FALSE_GATES.forEach(n=>result[n]=false);
  try{
    assert(Array.isArray(arrivals)&&arrivals.length<=4,'zero to four supplied arrival histories required');
    let totalBytes=0;
    for(const phase of arrivals){
      assert(Array.isArray(phase)&&phase.length<=289,'bounded supplied phase arrival list required');
      for(const entry of phase){
        assert(Array.isArray(entry)&&entry.length===2,'arrival entry must contain request bytes and response list');
        const[requestRaw,replies]=entry;
        assert(Array.isArray(replies)&&replies.length===1,'every supplied arrival requires exactly one response occurrence');
        for(const raw of [requestRaw,replies[0]]){assert(Buffer.isBuffer(raw)&&raw.length<=2*1024*1024,'bounded raw arrival request/response bytes required');
          totalBytes+=raw.length;assert(totalBytes<=MAX_EXCHANGE_BYTES,'supplied arrival pairs exceed local tool byte cap');}
      }
    }
    for(const[name,digest]of Object.entries(PINS))assert(sha(fs.readFileSync(path.join(__dirname,name)))===digest,
      'unreviewed signed client exchanges dependency bytes: '+name);
    const audited=historyGate.auditSignedClientHistory(planRaw,pairs,histories,bindingsRaw,expectedNegotiationId,expectedInitiator,expectedResponder);
    result.historyAudit=audited;assert(audited.valid,'selected history rejected: '+audited.errors.join('; '));
    assert(arrivals.length===pairs.length,'exactly one arrival list per selected phase required');
    const bindings=parseUniqueIntegerJson(bindingsRaw),keys=new Map(),ids=new Map(),nonces=new Map();
    for(const b of bindings.bindings)keys.set(canonicalize(['agentId','role','kid','alg','format'].map(n=>b[n])).toString('utf8'),b.publicKeySpkiPem);
    for(const history of histories)for(const raw of history){const m=parseUniqueIntegerJson(raw);ids.set(m.messageId,raw);nonces.set(m.signature.nonce,raw);}
    const uniqueResponses=new Set();
    for(let i=0;i<pairs.length;i++){
      const[selectedRaw,selectedResponse]=pairs[i],history=histories[i],phase=arrivals[i],available=new Map();
      for(const raw of history){const id=wireId(raw);available.set(id,(available.get(id)||0)+1);}
      let referenceBody=selectedResponse===null?null:canonicalize(parseUniqueIntegerJson(selectedResponse).body),selectedMatches=0;
      const checkedPairs=[];
      for(const[requestRaw,replies]of phase){
        const requestWire=wireId(requestRaw);assert((available.get(requestWire)||0)>0,'arrival has no remaining exact supplied request occurrence');
        available.set(requestWire,available.get(requestWire)-1);
        const responseRaw=replies[0],request=parseUniqueIntegerJson(requestRaw),response=parseUniqueIntegerJson(responseRaw),qkey=keyId(request),skey=keyId(response);
        assert(keys.has(qkey)&&keys.has(skey),'arrival pair lacks exact caller five-field public key binding');
        const checked=pairGate.auditSignedHttpPair(planRaw,requestRaw,responseRaw,i<2?'intents':'commits',expectedNegotiationId,PHASES[i],
          expectedInitiator,expectedResponder,request.signature.kid,keys.get(qkey),response.signature.kid,keys.get(skey));
        assert(checked.valid,'arrival response pair rejected: '+checked.errors.join('; '));
        const body=canonicalize(response.body);
        if(referenceBody===null)referenceBody=body;
        else assert(body.equals(referenceBody),"supplied response changes the phase's stable authoritative statement");
        for(const[value,seen]of [[response.messageId,ids],[response.signature.nonce,nonces]]){
          assert(!seen.has(value)||seen.get(value).equals(responseRaw),'response identity reused with different signed wire bytes or direction');
          seen.set(value,responseRaw);
        }
        uniqueResponses.add(wireId(responseRaw));
        const isSelected=requestRaw.equals(selectedRaw)&&selectedResponse!==null&&responseRaw.equals(selectedResponse);
        selectedMatches+=Number(isSelected);
        checkedPairs.push({requestWireSha256:checked.requestWireSha256,responseWireSha256:checked.responseWireSha256,
          messageAttempt:request.messageAttempt,selectedPairWireMatch:isSelected});
      }
      assert(selectedResponse===null||selectedMatches>0,'completed selected pair absent from exact supplied arrival/response mapping');
      result.exchangeChecks.push({phaseId:PHASES[i],suppliedRequestOccurrences:history.length,suppliedArrivalOccurrences:phase.length,
        suppliedResponseOccurrences:phase.length,unmappedSuppliedRequestOccurrences:[...available.values()].reduce((a,b)=>a+b,0),
        selectedPairOccurrenceMatches:selectedMatches,pairWireChecks:checkedPairs});
      result.suppliedRequestOccurrences+=history.length;result.suppliedArrivalOccurrences+=phase.length;result.suppliedResponseOccurrences+=phase.length;
    }
    Object.assign(result,{valid:true,suppliedArrivalResponseMappingVerified:true,suppliedArrivalPairSignaturesVerified:uniqueResponses.size>0,
      suppliedResponseDecisionsConsistentWithinPhase:true,suppliedSelectedPairsLocated:true,
      localPrefixCandidateTerminal:audited.localPrefixCandidateTerminal,localCandidateTerminalDerived:audited.localCandidateTerminalDerived,
      suppliedMessageOccurrences:result.suppliedRequestOccurrences+result.suppliedResponseOccurrences,distinctSignedResponseWiresChecked:uniqueResponses.size});
  }catch(error){result.errors.push(error.message);}
  return result;
}
module.exports={auditSignedClientExchanges,PINS,MAX_EXCHANGE_BYTES};
