'use strict';

const crypto = require('node:crypto');
const {
  COSE_FORMAT, JWS_FORMAT, signEnvelope, verifyEnvelope,
} = require('./rdinp_crypto');

const ACCEPT_SCOPE = 'RDINP-REPLICA-ACCEPT-V0.4-DRAFT';

function receiptNonce(receipt) {
  return [
    'accept', receipt.replicaSetDigest, receipt.replicaId,
    receipt.transactionId, String(receipt.ballot), receipt.certificateDigest,
  ].join(':');
}

function assertUnsignedReceipt(receipt) {
  if (!receipt || receipt.protocol !== '6G-RDINP' || receipt.version !== '0.4-draft') throw new Error('invalid protocol version');
  if (receipt.messageType !== 'ACCEPT_RECEIPT') throw new Error('invalid receipt message type');
  for (const field of ['transactionId', 'replicaId', 'replicaSetDigest', 'certificateDigest', 'acceptedAt']) {
    if (typeof receipt[field] !== 'string' || receipt[field].length === 0) throw new Error(`invalid ${field}`);
  }
  if (!Number.isSafeInteger(receipt.ballot) || receipt.ballot < 1) throw new Error('invalid ballot');
  if (!/^[0-9a-f]{64}$/.test(receipt.certificateDigest) || !/^[0-9a-f]{64}$/.test(receipt.replicaSetDigest)) throw new Error('invalid digest');
  if (Number.isNaN(Date.parse(receipt.acceptedAt))) throw new Error('invalid acceptedAt');
}

function signAcceptReceipt(unsignedReceipt, privateKey, kid, format = JWS_FORMAT) {
  const receipt = structuredClone(unsignedReceipt);
  delete receipt.signature;
  assertUnsignedReceipt(receipt);
  if (![JWS_FORMAT, COSE_FORMAT].includes(format)) throw new Error('unsupported ACCEPT_RECEIPT format');
  receipt.signature = signEnvelope(receipt, {
    alg: 'ES256', kid, scope: ACCEPT_SCOPE,
    nonce: receiptNonce(receipt), format,
  }, privateKey);
  return receipt;
}

function verifyAcceptReceipt(receipt, publicKey, expected = {}) {
  try {
    assertUnsignedReceipt(receipt);
    if (!receipt.signature || receipt.signature.kid !== expected.kid) return false;
    if (receipt.signature.nonce !== receiptNonce(receipt)) return false;
    for (const field of ['transactionId', 'ballot', 'certificateDigest', 'replicaId', 'replicaSetDigest']) {
      if (expected[field] !== undefined && receipt[field] !== expected[field]) return false;
    }
    return verifyEnvelope(receipt, receipt.signature, publicKey, ACCEPT_SCOPE);
  } catch (_) {
    return false;
  }
}

function generateAcceptReceiptKeyPair() {
  const pair = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });
  return {
    privateKeyPem: pair.privateKey.export({ type: 'pkcs8', format: 'pem' }),
    publicKeyPem: pair.publicKey.export({ type: 'spki', format: 'pem' }),
  };
}

module.exports = {
  ACCEPT_SCOPE, generateAcceptReceiptKeyPair, receiptNonce,
  signAcceptReceipt, verifyAcceptReceipt,
};
