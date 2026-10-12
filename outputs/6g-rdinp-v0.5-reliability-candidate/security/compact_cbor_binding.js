'use strict';

// Experimental, reversible CBOR transport for the *same* signed JSON logical
// message. This is not a frozen on-air format or a certified 6G bearer.
const {
  COSE_FORMAT, cborDecode, cborEncode, fromBase64url, base64url,
} = require('../../6g-rdinp-v0.4-draft/security/rdinp_crypto');

const FIELD_NAMES = [
  'protocol', 'version', 'messageType', 'messageId', 'negotiationId',
  'intentId', 'requestId', 'operationId', 'phaseId', 'messageAttempt',
  'responseToAttempt', 'requestPayloadSha256', 'sender', 'recipient',
  'createdAt', 'compositionProfileDigest', 'phasePlanSha256', 'body',
  'signature', 'agentId', 'role', 'alg', 'canonicalization', 'format',
  'kid', 'nonce', 'scope', 'value', 'requestedResources', 'cpuMilli',
  'bandwidthKbps', 'observedResourceEpoch', 'timingContractDigest',
  'status', 'reason', 'resourceEpoch', 'decisionDigest', 'reservationId',
  'fencingToken', 'reservationExpiresAt', 'acceptedResourceEpoch',
  'currentResourceEpoch', 'receiptDigest', 'commitApplied',
];
const FIELD_CODES = new Map(FIELD_NAMES.map((name, index) => [name, index]));
const HEX_DIGEST_FIELDS = new Set([
  'requestPayloadSha256', 'compositionProfileDigest', 'phasePlanSha256',
  'timingContractDigest', 'decisionDigest', 'receiptDigest',
]);

function compactValue(value, fieldName = null) {
  if (HEX_DIGEST_FIELDS.has(fieldName)) {
    if (typeof value !== 'string' || !/^[0-9a-f]{64}$/.test(value)) throw new Error(`invalid ${fieldName}`);
    return Buffer.from(value, 'hex');
  }
  if (fieldName === 'value') {
    if (typeof value !== 'string') throw new Error('signature value must be base64url text');
    return fromBase64url(value);
  }
  if (Array.isArray(value)) return value.map((item) => compactValue(item));
  if (value && typeof value === 'object' && !Buffer.isBuffer(value)) {
    const result = new Map();
    for (const [name, item] of Object.entries(value)) {
      if (!FIELD_CODES.has(name)) throw new Error(`unregistered compact field ${name}`);
      result.set(FIELD_CODES.get(name), compactValue(item, name));
    }
    return result;
  }
  if (typeof value === 'number' && !Number.isSafeInteger(value)) throw new Error('unsafe CBOR number');
  return value;
}

function expandValue(value, fieldName = null) {
  if (HEX_DIGEST_FIELDS.has(fieldName)) {
    if (!Buffer.isBuffer(value) || value.length !== 32) throw new Error(`invalid compact ${fieldName}`);
    return value.toString('hex');
  }
  if (fieldName === 'value') {
    if (!Buffer.isBuffer(value)) throw new Error('compact signature is not a byte string');
    return base64url(value);
  }
  if (Array.isArray(value)) return value.map((item) => expandValue(item));
  if (value instanceof Map) {
    const result = {};
    for (const [code, item] of value) {
      if (!Number.isInteger(code) || code < 0 || code >= FIELD_NAMES.length) {
        throw new Error(`unregistered compact field code ${code}`);
      }
      const name = FIELD_NAMES[code];
      if (Object.prototype.hasOwnProperty.call(result, name)) throw new Error(`duplicate field ${name}`);
      result[name] = expandValue(item, name);
    }
    return result;
  }
  if (Buffer.isBuffer(value)) throw new Error('unexpected CBOR byte string');
  if (typeof value === 'number' && !Number.isSafeInteger(value)) throw new Error('unsafe CBOR number');
  return value;
}

function encodeCompact(message) {
  if (!message || !message.signature || message.signature.format !== COSE_FORMAT) {
    throw new Error('compact binding requires a COSE-signed logical message');
  }
  return cborEncode(compactValue(message));
}

function encodeCompactWithin(message, maxDatagramBytes) {
  if (!Number.isSafeInteger(maxDatagramBytes) || maxDatagramBytes < 1) {
    throw new Error('maxDatagramBytes must be a positive safe integer');
  }
  const wire = encodeCompact(message);
  if (wire.length > maxDatagramBytes) {
    throw new Error(`signed compact message exceeds datagram bound: ${wire.length} > ${maxDatagramBytes}`);
  }
  return wire;
}

function decodeCompact(raw) {
  const decoded = cborDecode(raw);
  if (!(decoded instanceof Map)) throw new Error('compact root is not a CBOR map');
  if (!cborEncode(decoded).equals(Buffer.from(raw))) throw new Error('noncanonical compact CBOR bytes');
  const message = expandValue(decoded);
  if (!message.signature || message.signature.format !== COSE_FORMAT) {
    throw new Error('compact binding has no COSE signature');
  }
  return message;
}

module.exports = { FIELD_NAMES, decodeCompact, encodeCompact, encodeCompactWithin };
