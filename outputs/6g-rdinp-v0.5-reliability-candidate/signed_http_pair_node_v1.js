'use strict';
// One supplied signed pair, independent semantic digest; no transport/transaction.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const ingress = require('./signed_http_request_node_v1');
const {parseUniqueIntegerJson, canonicalize} = require('./local_evidence_bundle_node_v1');
const {auditMessageBytes} = require('./negotiation_message_schema_node_v1');
const {verifyEs256Jws} = require('./security/verify_jws_es256_node_v1');
const {verifyEs256Cose} = require('./security/verify_cose_es256_node_v1');
const PINS = Object.freeze({...ingress.PINS,
  'signed_http_request_node_v1.js': '8a4476f35e05a3c6857923957ab2ff8bc9771109657121c4524f11bacade523d'});
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const equal = (a,b) => canonicalize(a).equals(canonicalize(b));
const assert = (ok,msg) => { if (!ok) throw new Error(msg); };
const IDENTITY = ['protocol','version','negotiationId','intentId','requestId','operationId','compositionProfileDigest','phasePlanSha256'];
const STABLE = ['protocol','version','messageType','negotiationId','intentId','requestId','operationId',
  'compositionProfileDigest','phasePlanSha256','sender','recipient','body'];
function auditSignedHttpPair(planRaw, requestRaw, responseRaw, routeFamily, routeNegotiationId, routePhaseId,
    expectedInitiator, expectedResponder, requestKid, requestPublicKeyPem, responseKid, responsePublicKeyPem) {
  const result = {valid:false,errors:[],requestAudit:null,responseSchemaValidated:false,
    responseSignatureVerified:false,responseCallerKeyBindingMatched:false,signatureVerified:false,
    responseBindingVerified:false,responseDigestVerified:false,commitReceiptRequestFieldsMatched:false,isRecoveryReceipt:false,
    signatureScope:'ONE_SUPPLIED_REQUEST_RESPONSE_PAIR_ONLY',
    acceptanceScope:'SIGNED_DECODED_ROUTE_REQUEST_RESPONSE_PAIR_NODE_V1_CANDIDATE',
    status:'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'};
  for (const name of ['trustRootQualified','senderKeyOwnershipAuthenticated','keyValidityAndRevocationVerified',
    'noncePersistenceVerified','planSourceAuthenticated','timingContractDigestVerified','compositionProfileQualified',
    'operationPrerequisitesVerified','requestAttemptHistoryVerified','resourceEffectsIndependentlyVerified',
    'deadlineIndependentlyVerified','futureLossBoundQualified','safeToApplyResourceEffect','hostEvidenceQualified',
    'fullProtocolQualified','knownTerminalVerified','recoveryWindowVerified','responseArrivalVerified']) result[name]=false;
  try {
    assert([planRaw,requestRaw,responseRaw].every(raw=>Buffer.isBuffer(raw)&&raw.length<=2*1024*1024),
      'bounded local plan/request/response bytes required');
    let schemaRaw;
    for (const [name,digest] of Object.entries(PINS)) {
      const checked=fs.readFileSync(path.join(__dirname,name));
      assert(sha(checked)===digest,'unreviewed signed pair dependency bytes: '+name);
      if(name==='negotiation-message.schema.json') schemaRaw=checked;
    }
    const r=ingress.auditSignedHttpRequest(planRaw,requestRaw,routeFamily,routeNegotiationId,routePhaseId,
      expectedInitiator,expectedResponder,requestKid,requestPublicKeyPem);
    result.requestAudit=r; assert(r.valid,'request ingress rejected: '+r.errors.join('; '));
    const request=parseUniqueIntegerJson(requestRaw),response=parseUniqueIntegerJson(responseRaw),responseJcs=canonicalize(response);
    const schema=auditMessageBytes(responseRaw,schemaRaw); assert(schema.valid,'response Schema rejected: '+schema.errors.join('; '));
    result.responseSchemaValidated=true;
    const kind=request.messageType==='INTENT_REQUEST'?'INTENT_DECISION':'COMMIT_RECEIPT';
    assert(response.messageType===kind&&response.phaseId===request.phaseId,'response family/phase differs');
    assert(IDENTITY.every(name=>equal(request[name],response[name])),'response negotiation/operation/profile/plan identity differs');
    assert(equal(request.sender,response.recipient)&&equal(request.recipient,response.sender),'response participants not reversed');
    assert(response.responseToAttempt===request.messageAttempt&&response.requestPayloadSha256===r.requestJcsSha256,
      'response does not bind exact attempt and complete signed request JCS');
    assert(request.messageId!==response.messageId&&request.signature.nonce!==response.signature.nonce,'pair reuses messageId/nonce');
    const body=response.body,field=kind==='INTENT_DECISION'?'decisionDigest':'receiptDigest';
    const preimage=Object.fromEntries(STABLE.map(name=>[name,response[name]])); preimage.body={...body};delete preimage.body[field];
    const domain=kind==='INTENT_DECISION'?'RDINP-DECISION-V0.5-CANDIDATE\0':'RDINP-RECEIPT-V0.5-CANDIDATE\0';
    const stableDigest=sha(Buffer.concat([Buffer.from(domain,'ascii'),canonicalize(preimage)]));
    assert(body[field]===stableDigest,'response stable domain-separated digest differs');result.responseDigestVerified=true;
    if(kind==='COMMIT_RECEIPT') {
      for(const name of ['reservationId','fencingToken','decisionDigest'])
        assert(request.body[name]===body[name],'COMMIT receipt request field differs: '+name);
      const epochField=body.status==='RESOURCE_COMMITTED'?'acceptedResourceEpoch':'resourceEpoch';
      assert(body[epochField]===request.body.resourceEpoch,'COMMIT receipt accepted/reserved epoch differs');
      result.commitReceiptRequestFieldsMatched=true;
    }
    const envelope=response.signature;
    assert(typeof responseKid==='string'&&envelope.kid===responseKid&&typeof responsePublicKeyPem==='string',
      'response key differs from caller assertion');
    assert(/^[\x00-\x7f]*$/.test(responsePublicKeyPem)&&responsePublicKeyPem.trimStart().startsWith('-----BEGIN PUBLIC KEY-----'),
      'response public SPKI PEM required, not private material');
    const key=crypto.createPublicKey(responsePublicKeyPem);
    assert(key.asymmetricKeyType==='ec'&&key.asymmetricKeyDetails.namedCurve==='prime256v1','response ES256 P-256 key required');
    result.responseCallerKeyBindingMatched=true;
    const verified=envelope.format==='JWS-COMPACT-DETACHED'?verifyEs256Jws(responseRaw,responsePublicKeyPem,responseKid):
      verifyEs256Cose(responseRaw,responsePublicKeyPem,responseKid);
    assert(verified,'response ES256 signature rejected');
    Object.assign(result,{valid:true,signatureVerified:true,responseSignatureVerified:true,responseBindingVerified:true,
      isRecoveryReceipt:body.status==='COMMIT_NOT_APPLIED',planWireSha256:r.planWireSha256,
      requestWireSha256:r.requestWireSha256,requestJcsSha256:r.requestJcsSha256,requestBinding:r.requestBinding,
      responseWireSha256:sha(responseRaw),responseJcsSha256:sha(responseJcs),responseSemanticDigest:stableDigest,
      responseBinding:{messageType:kind,phaseId:response.phaseId,responseToAttempt:response.responseToAttempt,
        requestPayloadSha256:response.requestPayloadSha256,senderAgentId:expectedResponder,recipientAgentId:expectedInitiator,
        kid:responseKid,alg:'ES256',format:envelope.format,publicKeySpkiDerSha256:sha(key.export({format:'der',type:'spki'}))}});
  } catch(error) {result.errors.push(error.message);}
  return result;
}
module.exports={auditSignedHttpPair,PINS};
