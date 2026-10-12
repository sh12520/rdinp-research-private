'use strict';

// Independent fixed-contract COSE_Sign1 verifier, not a general CBOR decoder.
// No Python, historical Node signature verifier, key fetch or authorization.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {canonicalize, parseUniqueIntegerJson} = require('../local_evidence_bundle_node_v1');
const PARSER_SHA = '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f';
const LIMIT = 2 * 1024 * 1024;
const SCOPE = 'RDINP-COMPOSITION-V0.5-CANDIDATE';
const assert = (ok, message) => { if (!ok) throw new Error(message); };
function head(major, count) {
  assert(Number.isSafeInteger(count) && count >= 0, 'local CBOR count');
  if (count < 24) return Buffer.from([(major << 5) | count]);
  for (const [ai, width, upper] of [[24, 1, 256], [25, 2, 65536], [26, 4, 4294967296], [27, 8, Infinity]]) {
    if (count < upper) {
      const out = Buffer.alloc(1 + width); out[0] = (major << 5) | ai;
      let n = BigInt(count);
      for (let i = width; i > 0; --i) { out[i] = Number(n & 255n); n >>= 8n; }
      return out;
    }
  }
}
function encode(value) {
  if (value === null) return Buffer.from([0xf6]);
  if (Buffer.isBuffer(value)) return Buffer.concat([head(2, value.length), value]);
  if (typeof value === 'string') { const raw = Buffer.from(value, 'utf8'); return Buffer.concat([head(3, raw.length), raw]); }
  if (Number.isSafeInteger(value)) return value >= 0 ? head(0, value) : head(1, -1 - value);
  if (Array.isArray(value)) return Buffer.concat([head(4, value.length), ...value.map(encode)]);
  if (value instanceof Map) {
    const pairs = [...value].map(([k, v]) => [encode(k), encode(v)])
      .sort((a, b) => a[0].length - b[0].length || Buffer.compare(a[0], b[0]));
    return Buffer.concat([head(5, pairs.length), ...pairs.flat()]);
  }
  throw new Error('outside fixed COSE encoding contract');
}
function byteString(raw, offset) {
  assert(offset < raw.length && raw[offset] >> 5 === 2, 'COSE byte string required');
  const ai = raw[offset] & 31; let cursor = offset + 1, count;
  if (ai < 24) count = ai;
  else {
    const width = {24: 1, 25: 2, 26: 4, 27: 8}[ai];
    assert(width && cursor + width <= raw.length, 'indefinite/reserved/truncated COSE count');
    let n = 0n;
    for (let i = 0; i < width; ++i) n = (n << 8n) | BigInt(raw[cursor++]);
    assert(n <= BigInt(Number.MAX_SAFE_INTEGER), 'unsafe COSE count'); count = Number(n);
  }
  const prefix = head(2, count);
  assert(raw.subarray(offset, cursor).equals(prefix), 'nonminimal COSE byte-string count');
  assert(count <= raw.length - cursor, 'truncated COSE byte string');
  return [raw.subarray(cursor, cursor + count), cursor + count];
}
function verifyEs256Cose(raw, publicKeyPem, expectedKid) {
  try {
    assert(Buffer.isBuffer(raw) && raw.length <= LIMIT, 'local message byte cap');
    assert(typeof publicKeyPem === 'string' && typeof expectedKid === 'string', 'caller key inputs');
    const parser = fs.readFileSync(path.join(__dirname, '..', 'local_evidence_bundle_node_v1.js'));
    assert(crypto.createHash('sha256').update(parser).digest('hex') === PARSER_SHA, 'unreviewed parser bytes');
    const item = parseUniqueIntegerJson(raw); canonicalize(item);
    const envelope = item.signature;
    assert(envelope && envelope.alg === 'ES256' && envelope.format === 'COSE-SIGN1-DETACHED' &&
      envelope.canonicalization === 'JCS-RFC8785' && envelope.scope === SCOPE && envelope.kid === expectedKid &&
      typeof envelope.nonce === 'string' && typeof envelope.value === 'string', 'signature envelope');
    assert(/^[A-Za-z0-9_-]+$/.test(envelope.value) && envelope.value.length % 4 !== 1, 'invalid base64url');
    // Historical unused-pad-bit aliases remain accepted; this is not a wire-policy change.
    const artifact = Buffer.from(envelope.value, 'base64url');
    // Minimal tag 18, definite four-item array; any other spelling is outside this contract.
    assert(artifact[0] === 0xd2 && artifact[1] === 0x84, 'COSE tag/array contract');
    const [protectedRaw, afterProtected] = byteString(artifact, 2);
    const expectedProtected = encode(new Map([[1, -7], [4, Buffer.from(expectedKid, 'utf8')],
      [-70000, SCOPE], [-70001, envelope.nonce], [-70002, 'JCS-RFC8785']]));
    assert(protectedRaw.equals(expectedProtected), 'protected COSE headers');
    assert(artifact[afterProtected] === 0xa0 && artifact[afterProtected + 1] === 0xf6,
      'COSE empty unprotected map and detached payload required');
    const [signature, end] = byteString(artifact, afterProtected + 2);
    assert(signature.length === 64 && end === artifact.length, 'COSE signature width/trailing bytes');
    const unsigned = {...item}; delete unsigned.signature;
    const input = encode(['Signature1', protectedRaw, Buffer.alloc(0), canonicalize(unsigned)]);
    const key = crypto.createPublicKey(publicKeyPem);
    assert(key.asymmetricKeyType === 'ec' && key.asymmetricKeyDetails.namedCurve === 'prime256v1', 'P-256 key required');
    return crypto.verify('sha256', input, {key, dsaEncoding: 'ieee-p1363'}, signature);
  } catch (_) { return false; }
}
module.exports = {verifyEs256Cose};
