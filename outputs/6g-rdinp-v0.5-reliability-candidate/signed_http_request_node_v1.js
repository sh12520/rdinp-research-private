'use strict';

// Independent decoded-route request-only gate, not an HTTP endpoint/effect gate.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {canonicalize, parseUniqueIntegerJson} = require('./local_evidence_bundle_node_v1');
const {auditPlan} = require('./negotiation_semantics_node_v1');
const {auditMessageBytes} = require('./negotiation_message_schema_node_v1');
const {verifyEs256Jws} = require('./security/verify_jws_es256_node_v1');
const {verifyEs256Cose} = require('./security/verify_cose_es256_node_v1');
const MAX_BYTES = 2 * 1024 * 1024;
const PINS = Object.freeze({
  'negotiation-message.schema.json': 'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd',
  'negotiation-phase-plan.schema.json': '15b05275c93b1c7578aa0e1bfeee2cbac094914c2f2d8db78d7aa790b0effa67',
  'local_evidence_bundle_node_v1.js': '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f',
  'negotiation_semantics_node_v1.js': '21cf36a8fe904fd03eb60d67e3bdb44bf65d43999dfa3d8b169f7119bbfcfec8',
  'negotiation_message_schema_node_v1.js': 'd1079c4bcbb8d73f4fe911f42ef19a4d45f54505287da5148efcedf23547dba4',
  'security/verify_jws_es256_node_v1.js': '467b9c0ea942d9c0ec13d80d899acc20ee4f3c8405903e24d28a3718ca4bc0ae',
  'security/verify_cose_es256_node_v1.js': 'ecbb01a45d0306234f6c595af20b0ec641ce648a1673347116c42b43e5ddc1d6',
});
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const FAMILIES = new Map([
  ['intents', ['INTENT_INITIAL', 'INTENT_REPLAY', 'INTENT_REQUEST']],
  ['commits', ['COMMIT_INITIAL', 'COMMIT_REPLAY', 'COMMIT_REQUEST']],
]);

function auditSignedHttpRequest(planRaw, requestRaw, routeFamily, routeNegotiationId, routePhaseId,
    expectedPrincipal, expectedRecipient, expectedKid, publicKeyPem) {
  const result = {valid: false, errors: [], routeBindingVerified: false,
    wireMessageSchemaValidated: false, planArithmeticValidated: false, planByteBindingVerified: false,
    callerIdentityMatched: false, callerKeyBindingMatched: false, signatureVerified: false,
    signatureScope: 'SINGLE_REQUEST_UNSIGNED_LOGICAL_MESSAGE_AND_PROTECTED_HEADERS_ONLY',
    acceptanceScope: 'HTTP_DECODED_ROUTE_IDENTITY_ES256_BOTH_FORMATS_NODE_LOCAL_V1_CANDIDATE',
    status: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',
    trustRootQualified: false, senderKeyOwnershipAuthenticated: false,
    keyValidityAndRevocationVerified: false, noncePersistenceVerified: false,
    planSourceAuthenticated: false, timingContractDigestVerified: false, compositionProfileQualified: false,
    responseBindingVerified: false, resourceEffectsIndependentlyVerified: false,
    operationPrerequisitesVerified: false,
    requestAttemptHistoryVerified: false,
    deadlineIndependentlyVerified: false, futureLossBoundQualified: false, safeToApplyResourceEffect: false,
    hostEvidenceQualified: false, fullProtocolQualified: false};
  try {
    assert(Buffer.isBuffer(planRaw) && Buffer.isBuffer(requestRaw) && planRaw.length <= MAX_BYTES &&
      requestRaw.length <= MAX_BYTES, 'bounded local plan/request bytes required');
    let messageSchemaRaw;
    for (const [name, digest] of Object.entries(PINS)) {
      const checked = fs.readFileSync(path.join(__dirname, name));
      assert(sha(checked) === digest, 'unreviewed ingress dependency bytes: ' + name);
      if (name === 'negotiation-message.schema.json') messageSchemaRaw = checked;
    }
    const plan = parseUniqueIntegerJson(planRaw), request = parseUniqueIntegerJson(requestRaw);
    canonicalize(plan); canonicalize(request);
    const checked = auditMessageBytes(requestRaw, messageSchemaRaw);
    assert(checked.valid, 'request Schema rejected: ' + checked.errors.join('; '));
    result.wireMessageSchemaValidated = true;
    const arithmetic = auditPlan(plan);
    assert(arithmetic.valid, 'plan arithmetic rejected: ' + arithmetic.errors.join('; '));
    result.planArithmeticValidated = true;
    assert(request.messageType === 'INTENT_REQUEST' || request.messageType === 'COMMIT_REQUEST', 'request direction required');
    const allowed = typeof routeFamily === 'string' ? FAMILIES.get(routeFamily) : null;
    assert(allowed && typeof routePhaseId === 'string' && allowed.slice(0, 2).includes(routePhaseId) &&
      request.messageType === allowed[2], 'decoded route family/phase differs from request family');
    assert(typeof routeNegotiationId === 'string' && routeNegotiationId === request.negotiationId &&
      routePhaseId === request.phaseId, 'decoded route identity differs from signed request');
    const policy = plan.phases.find(p => p.phaseId === request.phaseId);
    assert(policy && request.messageType === policy.requestType && request.messageAttempt <= policy.maxAttempts,
      'request type or attempt exceeds exact bound phase plan');
    const planSha = sha(planRaw);
    assert(request.phasePlanSha256 === planSha, 'request does not bind exact plan bytes');
    assert(request.sender.agentId !== request.recipient.agentId, 'one agent cannot occupy both roles');
    result.routeBindingVerified = true; result.planByteBindingVerified = true;
    assert(typeof expectedPrincipal === 'string' && typeof expectedRecipient === 'string' &&
      expectedPrincipal === request.sender.agentId && expectedRecipient === request.recipient.agentId,
      'request identities differ from caller assertions');
    result.callerIdentityMatched = true;
    const envelope = request.signature;
    assert(typeof expectedKid === 'string' && envelope.kid === expectedKid && typeof publicKeyPem === 'string',
      'request key identity differs from caller assertion');
    assert(/^[\x00-\x7f]*$/.test(publicKeyPem) && publicKeyPem.trimStart().startsWith('-----BEGIN PUBLIC KEY-----'),
      'public SPKI PEM required, not private key material');
    const key = crypto.createPublicKey(publicKeyPem);
    assert(key.asymmetricKeyType === 'ec' && key.asymmetricKeyDetails.namedCurve === 'prime256v1', 'ES256 P-256 public key required');
    result.callerKeyBindingMatched = true;
    const verified = envelope.format === 'JWS-COMPACT-DETACHED' ? verifyEs256Jws(requestRaw, publicKeyPem, expectedKid) :
      verifyEs256Cose(requestRaw, publicKeyPem, expectedKid);
    assert(verified, 'ES256 message signature verification failed');
    Object.assign(result, {valid: true, signatureVerified: true, signatureFormat: envelope.format,
      planWireSha256: planSha, requestWireSha256: sha(requestRaw), requestJcsSha256: sha(canonicalize(request)),
      requestBinding: {negotiationId: request.negotiationId, phaseId: request.phaseId, requestId: request.requestId,
        operationId: request.operationId, messageAttempt: request.messageAttempt, senderAgentId: expectedPrincipal,
        recipientAgentId: expectedRecipient, kid: expectedKid, alg: 'ES256', format: envelope.format,
        publicKeySpkiDerSha256: sha(key.export({format: 'der', type: 'spki'}))}});
  } catch (error) { result.errors.push(error.message); }
  return result;
}
module.exports = {auditSignedHttpRequest, PINS};
