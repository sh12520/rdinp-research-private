'use strict';

const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const crypto = require('node:crypto');
const path = require('node:path');
const test = require('node:test');
const {
  jcsCanonicalize, verifyEnvelope,
} = require('../../6g-rdinp-v0.4-draft/security/rdinp_crypto');
const { FIELD_NAMES, decodeCompact, encodeCompact, encodeCompactWithin } = require('./compact_cbor_binding');

const source = JSON.parse(execFileSync(process.execPath,
  [path.join(__dirname, 'emit_signed_fixture.js')],
  { env: { ...process.env, RDINP_FIXTURE_FORMAT: 'COSE' }, encoding: 'utf8' }));
const publicKey = crypto.createPublicKey(source.publicKeySpkiPem);
const SCOPE = 'RDINP-COMPOSITION-V0.5-CANDIDATE';
const MAX_BYTES = 1400; // comparison against historical constrained-UDP Profile

function messages() {
  return [...source.committed, ...source.rejected].flatMap((pair) =>
    [pair.requestB64, pair.responseB64].map((value) => JSON.parse(Buffer.from(value, 'base64').toString('utf8'))));
}

test('numeric field table is injective and fixed for the candidate binding', () => {
  assert.equal(FIELD_NAMES.length, new Set(FIELD_NAMES).size);
  assert.equal(FIELD_NAMES.length, 44);
});

test('all synthetic signed messages round trip and verify through compact transport', () => {
  const sizes = [];
  for (const message of messages()) {
    const wire = encodeCompactWithin(message, MAX_BYTES);
    const reconstructed = decodeCompact(wire);
    assert.deepEqual(jcsCanonicalize(reconstructed), jcsCanonicalize(message));
    assert.equal(verifyEnvelope(reconstructed, reconstructed.signature, publicKey, SCOPE), true);
    sizes.push({ type: message.messageType, phase: message.phaseId, bytes: wire.length });
    assert.ok(wire.length <= MAX_BYTES,
      `${message.messageType}/${message.phaseId} requires ${wire.length}, exceeds ${MAX_BYTES}`);
  }
  assert.equal(sizes.length, 12);
  console.log(JSON.stringify({ profileComparisonBytes: MAX_BYTES, sizes,
    maxBytes: Math.max(...sizes.map((item) => item.bytes)) }));
});

test('unknown field and non-COSE messages are refused', () => {
  const item = messages()[0];
  assert.throws(() => encodeCompact({ ...item, unexpectedField: 1 }), /unregistered/);
  const wrongFormat = { ...item, signature: { ...item.signature, format: 'JWS-COMPACT-DETACHED' } };
  assert.throws(() => encodeCompact(wrongFormat), /requires a COSE/);
});

test('tampered compact bytes cannot authenticate', () => {
  const item = messages()[0];
  const wire = encodeCompact(item);
  const modified = Buffer.from(wire);
  modified[modified.length - 1] ^= 1;
  let accepted = false;
  try {
    const decoded = decodeCompact(modified);
    accepted = verifyEnvelope(decoded, decoded.signature, publicKey, SCOPE);
  } catch (_) { /* malformed or noncanonical is also rejection */ }
  assert.equal(accepted, false);
});

test('datagram gate fails closed for oversized but otherwise permitted identifiers', () => {
  const item = messages()[0];
  const long = 'x'.repeat(128);
  const enlarged = { ...item,
    negotiationId: long, intentId: long, requestId: long, operationId: long,
    sender: { ...item.sender, agentId: long },
    recipient: { ...item.recipient, agentId: long },
    signature: { ...item.signature, kid: long, nonce: long },
  };
  assert.ok(encodeCompact(enlarged).length > MAX_BYTES);
  assert.throws(() => encodeCompactWithin(enlarged, MAX_BYTES), /exceeds datagram bound/);
});

test('response linkage survives JSON-to-CBOR binding without changing logical hash', () => {
  for (const pair of [...source.committed, ...source.rejected]) {
    const request = JSON.parse(Buffer.from(pair.requestB64, 'base64').toString('utf8'));
    const response = JSON.parse(Buffer.from(pair.responseB64, 'base64').toString('utf8'));
    const requestWire = encodeCompactWithin(request, MAX_BYTES);
    const responseWire = encodeCompactWithin(response, MAX_BYTES);
    const reconstructedRequest = decodeCompact(requestWire);
    const reconstructedResponse = decodeCompact(responseWire);
    const expected = crypto.createHash('sha256').update(jcsCanonicalize(reconstructedRequest)).digest('hex');
    assert.equal(reconstructedResponse.requestPayloadSha256, expected);
    assert.notEqual(crypto.createHash('sha256').update(requestWire).digest('hex'), expected);
    assert.equal(verifyEnvelope(reconstructedRequest, reconstructedRequest.signature,
      publicKey, SCOPE), true);
    assert.equal(verifyEnvelope(reconstructedResponse, reconstructedResponse.signature,
      publicKey, SCOPE), true);
  }
});
