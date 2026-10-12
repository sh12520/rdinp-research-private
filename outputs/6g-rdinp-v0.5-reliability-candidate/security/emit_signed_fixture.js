'use strict';

// Emits ephemeral, signed, ASCII-only synthetic traces to stdout; never writes
// a private key. Intended only for an independent Python verification test.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {
  COSE_FORMAT, JWS_FORMAT, jcsCanonicalize, signEnvelope, verifyEnvelope,
} = require('../../6g-rdinp-v0.4-draft/security/rdinp_crypto');
const { computeDecisionDigest, computeReceiptDigest } = require('./digest_contract');
const { FIELD_NAMES, encodeCompact } = require('./compact_cbor_binding');

const ROOT = path.dirname(__dirname);
const planRaw = fs.readFileSync(path.join(ROOT, 'examples', 'b2-four-phase-shared-clock-candidate.json'));
const planSha = crypto.createHash('sha256').update(planRaw).digest('hex');
const keys = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });
const scope = 'RDINP-COMPOSITION-V0.5-CANDIDATE';
const format = process.env.RDINP_FIXTURE_FORMAT === 'COSE' ? COSE_FORMAT : JWS_FORMAT;
const phases = ['INTENT_INITIAL', 'INTENT_REPLAY', 'COMMIT_INITIAL', 'COMMIT_REPLAY'];

function sha(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function b64(bytes) { return Buffer.from(bytes).toString('base64'); }
function identifier(index) { return `00000000-0000-4000-8000-${String(index).padStart(12, '0')}`; }

function envelope(runName, index, type, phase, attempt, request) {
  const isRequest = type.endsWith('REQUEST');
  const isIntent = type.startsWith('INTENT');
  const message = {
    protocol: '6G-RDINP', version: '0.5-candidate', messageType: type,
    messageId: identifier((runName === 'committed' ? 0 : 100) + 2 * index + (isRequest ? 1 : 2)),
    negotiationId: `neg-${runName}`, intentId: `intent-${runName}`,
    requestId: isIntent ? `intent-request-${runName}` : `commit-request-${runName}`,
    operationId: isIntent ? `intent-operation-${runName}` : `commit-operation-${runName}`,
    phaseId: phase,
    sender: { agentId: isRequest ? 'agent-c' : 'agent-s', role: isRequest ? 'INITIATOR' : 'RESPONDER' },
    recipient: { agentId: isRequest ? 'agent-s' : 'agent-c', role: isRequest ? 'RESPONDER' : 'INITIATOR' },
    createdAt: '2026-09-24T00:00:00Z',
    compositionProfileDigest: 'a'.repeat(64), phasePlanSha256: planSha,
  };
  if (isRequest) message.messageAttempt = attempt;
  else {
    message.responseToAttempt = attempt;
    message.requestPayloadSha256 = sha(request);
  }
  return message;
}

function signAndEncode(message, runName, index, side) {
  const metadata = {
    alg: 'ES256', format, kid: 'ephemeral-test-es256', scope,
    nonce: `${runName}-${index}-${side}`,
  };
  const signed = { ...message, signature: signEnvelope(message, metadata, keys.privateKey) };
  if (!verifyEnvelope(signed, signed.signature, keys.publicKey, scope)) throw new Error('local signature check failed');
  return jcsCanonicalize(signed);
}

function build(runName, reject) {
  const pairs = [];
  let decisionBody;
  let receiptBody;
  for (let index = 0; index < (reject ? 2 : 4); index += 1) {
    const phase = phases[index];
    const isIntent = index < 2;
    const requestType = isIntent ? 'INTENT_REQUEST' : 'COMMIT_REQUEST';
    const responseType = isIntent ? 'INTENT_DECISION' : 'COMMIT_RECEIPT';
    const attempt = index % 2 === 0 ? 1 : 9;
    const request = envelope(runName, index, requestType, phase, attempt);
    request.body = isIntent ? {
      requestedResources: { cpuMilli: 500, bandwidthKbps: 1000 },
      observedResourceEpoch: 1, timingContractDigest: 'c'.repeat(64),
    } : {
      reservationId: decisionBody.reservationId, resourceEpoch: decisionBody.resourceEpoch,
      fencingToken: decisionBody.fencingToken, decisionDigest: decisionBody.decisionDigest,
    };
    const requestBytes = signAndEncode(request, runName, index, 'request');
    const response = envelope(runName, index, responseType, phase, attempt, requestBytes);
    if (isIntent) {
      response.body = reject ? {
        status: 'RESOURCE_REJECTED', reason: 'RESOURCE_INFEASIBLE',
        resourceEpoch: 2, decisionDigest: '0'.repeat(64),
      } : {
        status: 'RESOURCE_OFFER', reason: 'RESOURCE_RESERVED',
        resourceEpoch: 2, decisionDigest: '0'.repeat(64),
        reservationId: `reservation-${runName}`, fencingToken: 1,
        reservationExpiresAt: '2026-09-24T00:01:00Z',
      };
      response.body.decisionDigest = computeDecisionDigest(response);
      if (decisionBody && JSON.stringify(response.body) !== JSON.stringify(decisionBody)) {
        throw new Error('decision digest/body changed across replay');
      }
      decisionBody = response.body;
    } else {
      response.body = {
        status: 'RESOURCE_COMMITTED', reason: 'COMMIT_APPLIED',
        reservationId: decisionBody.reservationId,
        acceptedResourceEpoch: decisionBody.resourceEpoch,
        currentResourceEpoch: decisionBody.resourceEpoch,
        fencingToken: decisionBody.fencingToken,
        decisionDigest: decisionBody.decisionDigest, receiptDigest: '0'.repeat(64),
      };
      response.body.receiptDigest = computeReceiptDigest(response);
      if (receiptBody && JSON.stringify(response.body) !== JSON.stringify(receiptBody)) {
        throw new Error('receipt digest/body changed across replay');
      }
      receiptBody = response.body;
    }
    const responseBytes = signAndEncode(response, runName, index, 'response');
    const entry = { requestB64: b64(requestBytes), responseB64: b64(responseBytes) };
    if (format === COSE_FORMAT) {
      entry.requestCompactB64 = b64(encodeCompact(JSON.parse(requestBytes.toString('utf8'))));
      entry.responseCompactB64 = b64(encodeCompact(JSON.parse(responseBytes.toString('utf8'))));
    }
    pairs.push(entry);
  }
  return pairs;
}

const committed = build('committed', false);
const rejected = build('rejected', true);
const expiredRequestBytes = Buffer.from(committed[2].requestB64, 'base64');
const appliedResponse = JSON.parse(Buffer.from(committed[2].responseB64, 'base64').toString('utf8'));
const { signature: _discardedSignature, ...expiredResponse } = appliedResponse;
expiredResponse.body = {
  status: 'COMMIT_NOT_APPLIED', reason: 'RESERVATION_EXPIRED',
  reservationId: appliedResponse.body.reservationId,
  resourceEpoch: appliedResponse.body.acceptedResourceEpoch,
  fencingToken: appliedResponse.body.fencingToken,
  decisionDigest: appliedResponse.body.decisionDigest,
  commitApplied: false, receiptDigest: '0'.repeat(64),
};
expiredResponse.body.receiptDigest = computeReceiptDigest(expiredResponse);
const expiredResponseBytes = signAndEncode(expiredResponse, 'expired', 2, 'response');
const expired = {
  requestB64: b64(expiredRequestBytes), responseB64: b64(expiredResponseBytes),
};
if (format === COSE_FORMAT) {
  expired.requestCompactB64 = b64(encodeCompact(JSON.parse(expiredRequestBytes.toString('utf8'))));
  expired.responseCompactB64 = b64(encodeCompact(JSON.parse(expiredResponseBytes.toString('utf8'))));
}

process.stdout.write(JSON.stringify({
  status: 'EPHEMERAL_SYNTHETIC_ONLY',
  format,
  compactFieldNames: format === COSE_FORMAT ? FIELD_NAMES : null,
  planRawB64: b64(planRaw),
  publicKeySpkiPem: keys.publicKey.export({ type: 'spki', format: 'pem' }),
  committed, rejected, expired,
}));
