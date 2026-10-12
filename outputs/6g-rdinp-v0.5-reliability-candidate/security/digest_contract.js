'use strict';

// Versioned hash preimages for stable, attempt-independent resource decisions.
// This module validates neither signatures nor real resource state.
const crypto = require('node:crypto');
const { jcsCanonicalize } = require('../../6g-rdinp-v0.4-draft/security/rdinp_crypto');

const DECISION_DOMAIN = 'RDINP-DECISION-V0.5-CANDIDATE';
const RECEIPT_DOMAIN = 'RDINP-RECEIPT-V0.5-CANDIDATE';

function requireSafeJsonIntegers(value) {
  if (typeof value === 'number' && !Number.isSafeInteger(value)) {
    throw new Error('digest preimage contains a non-safe or non-integral JSON number');
  }
  if (Array.isArray(value)) value.forEach(requireSafeJsonIntegers);
  else if (value && typeof value === 'object') Object.values(value).forEach(requireSafeJsonIntegers);
}

function requireField(object, key) {
  if (!Object.prototype.hasOwnProperty.call(object, key)) throw new Error(`missing ${key}`);
  return object[key];
}

function stablePreimage(message, excludedDigest) {
  const body = { ...requireField(message, 'body') };
  requireField(body, excludedDigest);
  delete body[excludedDigest];
  return {
    protocol: requireField(message, 'protocol'),
    version: requireField(message, 'version'),
    messageType: requireField(message, 'messageType'),
    negotiationId: requireField(message, 'negotiationId'),
    intentId: requireField(message, 'intentId'),
    requestId: requireField(message, 'requestId'),
    operationId: requireField(message, 'operationId'),
    compositionProfileDigest: requireField(message, 'compositionProfileDigest'),
    phasePlanSha256: requireField(message, 'phasePlanSha256'),
    sender: requireField(message, 'sender'),
    recipient: requireField(message, 'recipient'),
    body,
  };
}

function digest(domain, preimage) {
  requireSafeJsonIntegers(preimage);
  const prefix = Buffer.from(`${domain}\0`, 'ascii');
  return crypto.createHash('sha256').update(prefix).update(jcsCanonicalize(preimage)).digest('hex');
}

function computeDecisionDigest(message) {
  if (message.messageType !== 'INTENT_DECISION') throw new Error('not INTENT_DECISION');
  return digest(DECISION_DOMAIN, stablePreimage(message, 'decisionDigest'));
}

function computeReceiptDigest(message) {
  if (message.messageType !== 'COMMIT_RECEIPT') throw new Error('not COMMIT_RECEIPT');
  return digest(RECEIPT_DOMAIN, stablePreimage(message, 'receiptDigest'));
}

function verifyDecisionDigest(message) {
  return message.body.decisionDigest === computeDecisionDigest(message);
}

function verifyReceiptDigest(message) {
  return message.body.receiptDigest === computeReceiptDigest(message);
}

module.exports = {
  DECISION_DOMAIN, RECEIPT_DOMAIN, computeDecisionDigest, computeReceiptDigest,
  verifyDecisionDigest, verifyReceiptDigest,
};
