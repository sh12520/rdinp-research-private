'use strict';

// Independent Node JWS primitive over the existing integer/scalar-Unicode JCS
// profile. No Python call, trust store, Schema/effect authorization or I/O key fetch.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {canonicalize, parseUniqueIntegerJson} = require('../local_evidence_bundle_node_v1');
const PARSER_SHA = '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f';
const LIMIT = 2 * 1024 * 1024;
const SCOPE = 'RDINP-COMPOSITION-V0.5-CANDIDATE';
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
function decode(value) {
  assert(typeof value === 'string' && /^[A-Za-z0-9_-]+$/.test(value) && value.length % 4 !== 1,
    'invalid base64url');
  // Preserve historical unused-pad-bit acceptance; no new online wire policy.
  return Buffer.from(value, 'base64url');
}
function verifyEs256Jws(raw, publicKeyPem, expectedKid) {
  try {
    assert(Buffer.isBuffer(raw) && raw.length <= LIMIT, 'local message byte cap');
    assert(typeof publicKeyPem === 'string' && typeof expectedKid === 'string', 'caller key inputs');
    const parserRaw = fs.readFileSync(path.join(__dirname, '..', 'local_evidence_bundle_node_v1.js'));
    assert(crypto.createHash('sha256').update(parserRaw).digest('hex') === PARSER_SHA, 'unreviewed parser bytes');
    const item = parseUniqueIntegerJson(raw);
    assert(object(item), 'expected message object');
    canonicalize(item);
    const envelope = item.signature;
    assert(object(envelope) && envelope.alg === 'ES256' && envelope.format === 'JWS-COMPACT-DETACHED' &&
      envelope.canonicalization === 'JCS-RFC8785' && envelope.scope === SCOPE && envelope.kid === expectedKid &&
      typeof envelope.nonce === 'string' && typeof envelope.value === 'string', 'signature envelope');
    const parts = envelope.value.split('.');
    assert(parts.length === 3 && parts[1] === '', 'detached signature');
    const headerRaw = decode(parts[0]);
    const header = parseUniqueIntegerJson(headerRaw);
    const expected = {alg: 'ES256', crit: ['rdinp_canon', 'rdinp_nonce', 'rdinp_scope'],
      kid: expectedKid, rdinp_canon: 'JCS-RFC8785', rdinp_nonce: envelope.nonce,
      rdinp_scope: SCOPE, typ: 'application/rdinp+jws'};
    assert(canonicalize(header).equals(canonicalize(expected)) && canonicalize(header).equals(headerRaw),
      'protected headers');
    const signature = decode(parts[2]);
    assert(signature.length === 64, 'ES256 signature width');
    const unsigned = {...item}; delete unsigned.signature;
    const payload = canonicalize(unsigned);
    const input = Buffer.from(parts[0] + '.' + payload.toString('base64url'), 'ascii');
    const key = crypto.createPublicKey(publicKeyPem);
    assert(key.asymmetricKeyType === 'ec' && key.asymmetricKeyDetails.namedCurve === 'prime256v1',
      'ES256 P-256 key required');
    return crypto.verify('sha256', input, {key, dsaEncoding: 'ieee-p1363'}, signature);
  } catch (_) { return false; }
}
module.exports = {verifyEs256Jws};
