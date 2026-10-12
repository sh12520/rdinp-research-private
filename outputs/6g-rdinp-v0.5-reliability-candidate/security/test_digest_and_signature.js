'use strict';

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const test = require('node:test');
const {
  COSE_FORMAT, JWS_FORMAT, jcsCanonicalize, signEnvelope, verifyEnvelope,
} = require('../../6g-rdinp-v0.4-draft/security/rdinp_crypto');
const {
  computeDecisionDigest, computeReceiptDigest, verifyDecisionDigest, verifyReceiptDigest,
} = require('./digest_contract');

const SCOPE = 'RDINP-COMPOSITION-V0.5-CANDIDATE';
const SHA = 'a'.repeat(64);
const KEYS = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });
const WRONG = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });

function base(type, phase, responseAttempt = 1) {
  return {
    protocol: '6G-RDINP', version: '0.5-candidate', messageType: type,
    messageId: '00000000-0000-4000-8000-000000000001',
    negotiationId: 'neg-1', intentId: 'intent-1',
    requestId: type.startsWith('INTENT') ? 'intent-request-1' : 'commit-request-1',
    operationId: type.startsWith('INTENT') ? 'intent-operation-1' : 'commit-operation-1',
    phaseId: phase, responseToAttempt: responseAttempt, requestPayloadSha256: SHA,
    sender: { agentId: 'agent-s', role: 'RESPONDER' },
    recipient: { agentId: 'agent-c', role: 'INITIATOR' },
    createdAt: '2026-09-24T00:00:00Z',
    compositionProfileDigest: SHA, phasePlanSha256: 'b'.repeat(64),
  };
}

function decision(phase = 'INTENT_INITIAL', attempt = 1) {
  const item = base('INTENT_DECISION', phase, attempt);
  item.body = {
    status: 'RESOURCE_OFFER', reason: 'RESOURCE_RESERVED', resourceEpoch: 2,
    decisionDigest: '0'.repeat(64), reservationId: 'reservation-1',
    fencingToken: 1, reservationExpiresAt: '2026-09-24T00:01:00Z',
  };
  item.body.decisionDigest = computeDecisionDigest(item);
  return item;
}

function receipt(phase = 'COMMIT_INITIAL', attempt = 1, binding = decision().body) {
  const item = base('COMMIT_RECEIPT', phase, attempt);
  item.body = {
    status: 'RESOURCE_COMMITTED', reason: 'COMMIT_APPLIED',
    reservationId: binding.reservationId, acceptedResourceEpoch: binding.resourceEpoch,
    currentResourceEpoch: binding.resourceEpoch, fencingToken: binding.fencingToken,
    decisionDigest: binding.decisionDigest, receiptDigest: '0'.repeat(64),
  };
  item.body.receiptDigest = computeReceiptDigest(item);
  return item;
}

function expiredReceipt(phase = 'COMMIT_INITIAL', attempt = 1, binding = decision().body) {
  const item = base('COMMIT_RECEIPT', phase, attempt);
  item.body = {
    status: 'COMMIT_NOT_APPLIED', reason: 'RESERVATION_EXPIRED',
    reservationId: binding.reservationId, resourceEpoch: binding.resourceEpoch,
    fencingToken: binding.fencingToken, decisionDigest: binding.decisionDigest,
    commitApplied: false, receiptDigest: '0'.repeat(64),
  };
  item.body.receiptDigest = computeReceiptDigest(item);
  return item;
}

function sign(item, format) {
  const metadata = {
    alg: 'ES256', format, kid: 'test-es256-key', scope: SCOPE,
    nonce: `nonce-${item.phaseId}-${item.responseToAttempt}-${format}`,
  };
  return { ...item, signature: signEnvelope(item, metadata, KEYS.privateKey) };
}

test('decision/receipt digest preimages are stable across attempts and distinct across operations', () => {
  const firstDecision = decision();
  const replayDecision = decision('INTENT_REPLAY', 9);
  assert.equal(firstDecision.body.decisionDigest, replayDecision.body.decisionDigest);
  assert.equal(verifyDecisionDigest(firstDecision), true);
  const firstReceipt = receipt();
  const replayReceipt = receipt('COMMIT_REPLAY', 9);
  assert.equal(firstReceipt.body.receiptDigest, replayReceipt.body.receiptDigest);
  assert.equal(verifyReceiptDigest(firstReceipt), true);
  assert.notEqual(firstDecision.body.decisionDigest, firstReceipt.body.receiptDigest);
});

for (const format of [JWS_FORMAT, COSE_FORMAT]) {
  test(`${format}: signed resource decision and receipt reject payload, scope and key tampering`, () => {
    for (const unsigned of [decision(), receipt()]) {
      const signed = sign(unsigned, format);
      assert.equal(verifyEnvelope(signed, signed.signature, KEYS.publicKey, SCOPE), true);
      assert.equal(verifyEnvelope(signed, signed.signature, WRONG.publicKey, SCOPE), false);
      assert.equal(verifyEnvelope(signed, signed.signature, KEYS.publicKey, 'WRONG-SCOPE'), false);
      const attemptTamper = { ...signed, responseToAttempt: 2 };
      assert.equal(verifyEnvelope(attemptTamper, signed.signature, KEYS.publicKey, SCOPE), false);
      const hashTamper = { ...signed, requestPayloadSha256: 'c'.repeat(64) };
      assert.equal(verifyEnvelope(hashTamper, signed.signature, KEYS.publicKey, SCOPE), false);
      const resourceTamper = { ...signed, body: { ...signed.body, fencingToken: 7 } };
      assert.equal(verifyEnvelope(resourceTamper, signed.signature, KEYS.publicKey, SCOPE), false);
      assert.equal(unsigned.messageType === 'INTENT_DECISION'
        ? verifyDecisionDigest(resourceTamper) : verifyReceiptDigest(resourceTamper), false);
      const signedBytes = jcsCanonicalize(signed).length;
      assert.ok(signedBytes > 0);
    }
  });
}

test('signature changes across replay, while stable decision digest does not', () => {
  const first = sign(decision(), COSE_FORMAT);
  const replay = sign(decision('INTENT_REPLAY', 9), COSE_FORMAT);
  assert.equal(first.body.decisionDigest, replay.body.decisionDigest);
  assert.notDeepEqual(jcsCanonicalize(first), jcsCanonicalize(replay));
  assert.equal(verifyEnvelope(first, first.signature, KEYS.publicKey, SCOPE), true);
  assert.equal(verifyEnvelope(replay, replay.signature, KEYS.publicKey, SCOPE), true);
});

test('digest rejects numbers beyond I-JSON-safe integer precision', () => {
  const unsafe = decision();
  unsafe.body.resourceEpoch = Number.MAX_SAFE_INTEGER + 1;
  assert.throws(() => computeDecisionDigest(unsafe), /non-safe/);
});

test('digest binds responder identity and every stable resource field', () => {
  const original = decision();
  const redirected = { ...original, sender: { agentId: 'other-responder', role: 'RESPONDER' } };
  assert.equal(verifyDecisionDigest(redirected), false);
  const differentLease = { ...original, body: { ...original.body,
    reservationExpiresAt: '2026-09-24T00:01:01Z' } };
  assert.equal(verifyDecisionDigest(differentLease), false);
});

test('expired non-application digest is replay-stable and unlike applied receipt', () => {
  const first = expiredReceipt();
  const replay = expiredReceipt('COMMIT_REPLAY', 9);
  assert.equal(first.body.receiptDigest, replay.body.receiptDigest);
  assert.notEqual(first.body.receiptDigest, receipt().body.receiptDigest);
  assert.equal(verifyReceiptDigest(first), true);
  const falseSuccess = { ...first, body: { ...first.body, commitApplied: true } };
  assert.equal(verifyReceiptDigest(falseSuccess), false);
  for (const format of [JWS_FORMAT, COSE_FORMAT]) {
    const signed = sign(first, format);
    assert.equal(verifyEnvelope(signed, signed.signature, KEYS.publicKey, SCOPE), true);
    assert.equal(verifyEnvelope({ ...signed, body: { ...signed.body,
      reason: 'COMMIT_APPLIED' } }, signed.signature, KEYS.publicKey, SCOPE), false);
  }
});
