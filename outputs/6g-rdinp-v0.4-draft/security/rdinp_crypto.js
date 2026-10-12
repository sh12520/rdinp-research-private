'use strict';

const crypto = require('node:crypto');

const JCS_NAME = 'JCS-RFC8785';
const JWS_FORMAT = 'JWS-COMPACT-DETACHED';
const COSE_FORMAT = 'COSE-SIGN1-DETACHED';
const ALG_IDS = { ES256: -7, Ed25519: -19 };

function base64url(value) {
  return Buffer.from(value).toString('base64url');
}

function fromBase64url(value) {
  if (typeof value !== 'string' || !/^[A-Za-z0-9_-]*$/.test(value)) {
    throw new Error('invalid base64url');
  }
  return Buffer.from(value, 'base64url');
}

function assertUnicodeScalarString(value) {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      if (i + 1 >= value.length) throw new Error('lone high surrogate is not I-JSON');
      const low = value.charCodeAt(i + 1);
      if (low < 0xdc00 || low > 0xdfff) throw new Error('lone high surrogate is not I-JSON');
      i += 1;
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      throw new Error('lone low surrogate is not I-JSON');
    }
  }
}

function jcsCanonicalize(value) {
  const active = new Set();
  function serialize(item) {
    if (item === null) return 'null';
    if (item === true) return 'true';
    if (item === false) return 'false';
    if (typeof item === 'string') {
      assertUnicodeScalarString(item);
      return JSON.stringify(item);
    }
    if (typeof item === 'number') {
      if (!Number.isFinite(item)) throw new Error('non-finite number is not I-JSON');
      return JSON.stringify(item);
    }
    if (typeof item !== 'object') throw new Error(`unsupported JSON type: ${typeof item}`);
    if (active.has(item)) throw new Error('cyclic JSON value');
    active.add(item);
    let output;
    if (Array.isArray(item)) {
      output = `[${item.map(serialize).join(',')}]`;
    } else {
      const proto = Object.getPrototypeOf(item);
      if (proto !== Object.prototype && proto !== null) throw new Error('only plain JSON objects are supported');
      const keys = Object.keys(item).sort(); // ECMAScript UTF-16 code-unit order required by RFC 8785.
      output = `{${keys.map((key) => {
        assertUnicodeScalarString(key);
        return `${JSON.stringify(key)}:${serialize(item[key])}`;
      }).join(',')}}`;
    }
    active.delete(item);
    return output;
  }
  return Buffer.from(serialize(value), 'utf8');
}

function unsignedMessage(message) {
  // Node 16 is still used by the qualified remote host. These protocol
  // messages are I-JSON values, so JSON cloning is an equivalent fallback.
  const projected = typeof structuredClone === 'function'
    ? structuredClone(message)
    : JSON.parse(JSON.stringify(message));
  delete projected.signature;
  return projected;
}

function signRaw(alg, data, privateKey) {
  if (alg === 'ES256') {
    return crypto.sign('sha256', data, { key: privateKey, dsaEncoding: 'ieee-p1363' });
  }
  if (alg === 'Ed25519') return crypto.sign(null, data, privateKey);
  throw new Error(`unsupported algorithm: ${alg}`);
}

function verifyRaw(alg, data, signature, publicKey) {
  if (alg === 'ES256') {
    if (signature.length !== 64) return false;
    return crypto.verify('sha256', data, { key: publicKey, dsaEncoding: 'ieee-p1363' }, signature);
  }
  if (alg === 'Ed25519') {
    if (signature.length !== 64) return false;
    return crypto.verify(null, data, publicKey, signature);
  }
  return false;
}

function expectedJwsHeader(alg, kid, scope, nonce) {
  return {
    alg,
    crit: ['rdinp_canon', 'rdinp_nonce', 'rdinp_scope'],
    kid,
    rdinp_canon: JCS_NAME,
    rdinp_nonce: nonce,
    rdinp_scope: scope,
    typ: 'application/rdinp+jws',
  };
}

function signJwsDetached(payload, { alg, kid, scope, nonce }, privateKey) {
  const protectedBytes = jcsCanonicalize(expectedJwsHeader(alg, kid, scope, nonce));
  const encodedHeader = base64url(protectedBytes);
  const signingInput = Buffer.from(`${encodedHeader}.${base64url(payload)}`, 'ascii');
  const signature = signRaw(alg, signingInput, privateKey);
  return `${encodedHeader}..${base64url(signature)}`;
}

function verifyJwsDetached(value, payload, expected, publicKey) {
  try {
    const parts = value.split('.');
    if (parts.length !== 3 || parts[1] !== '') return false;
    const header = JSON.parse(fromBase64url(parts[0]).toString('utf8'));
    if (!crypto.timingSafeEqual(jcsCanonicalize(header), jcsCanonicalize(expectedJwsHeader(expected.alg, expected.kid, expected.scope, expected.nonce)))) return false;
    const signature = fromBase64url(parts[2]);
    const signingInput = Buffer.from(`${parts[0]}.${base64url(payload)}`, 'ascii');
    return verifyRaw(expected.alg, signingInput, signature, publicKey);
  } catch (_) {
    return false;
  }
}

class CborTag {
  constructor(tag, value) { this.tag = tag; this.value = value; }
}

function cborHead(major, value) {
  const number = BigInt(value);
  if (number < 0n) throw new Error('negative CBOR head value');
  if (number < 24n) return Buffer.from([(major << 5) | Number(number)]);
  if (number <= 0xffn) return Buffer.from([(major << 5) | 24, Number(number)]);
  if (number <= 0xffffn) {
    const out = Buffer.alloc(3); out[0] = (major << 5) | 25; out.writeUInt16BE(Number(number), 1); return out;
  }
  if (number <= 0xffffffffn) {
    const out = Buffer.alloc(5); out[0] = (major << 5) | 26; out.writeUInt32BE(Number(number), 1); return out;
  }
  if (number <= 0xffffffffffffffffn) {
    const out = Buffer.alloc(9); out[0] = (major << 5) | 27; out.writeBigUInt64BE(number, 1); return out;
  }
  throw new Error('integer outside supported CBOR range');
}

function cborEncode(value) {
  if (value instanceof CborTag) return Buffer.concat([cborHead(6, value.tag), cborEncode(value.value)]);
  if (Buffer.isBuffer(value) || value instanceof Uint8Array) {
    const bytes = Buffer.from(value); return Buffer.concat([cborHead(2, bytes.length), bytes]);
  }
  if (typeof value === 'string') {
    assertUnicodeScalarString(value);
    const bytes = Buffer.from(value, 'utf8'); return Buffer.concat([cborHead(3, bytes.length), bytes]);
  }
  if (typeof value === 'number' && Number.isSafeInteger(value)) {
    return value >= 0 ? cborHead(0, value) : cborHead(1, -1 - value);
  }
  if (value === null) return Buffer.from([0xf6]);
  if (value === false) return Buffer.from([0xf4]);
  if (value === true) return Buffer.from([0xf5]);
  if (Array.isArray(value)) return Buffer.concat([cborHead(4, value.length), ...value.map(cborEncode)]);
  let entries;
  if (value instanceof Map) entries = [...value.entries()];
  else if (value && typeof value === 'object') entries = Object.entries(value);
  else throw new Error('unsupported CBOR type');
  const encoded = entries.map(([key, item]) => [cborEncode(key), cborEncode(item)]);
  encoded.sort((a, b) => a[0].length - b[0].length || Buffer.compare(a[0], b[0]));
  return Buffer.concat([cborHead(5, encoded.length), ...encoded.flat()]);
}

function cborDecode(buffer) {
  const bytes = Buffer.from(buffer);
  function read(offset) {
    if (offset >= bytes.length) throw new Error('truncated CBOR');
    const initial = bytes[offset];
    const major = initial >> 5;
    const ai = initial & 31;
    let cursor = offset + 1;
    let argument;
    if (ai < 24) argument = BigInt(ai);
    else if (ai === 24) { argument = BigInt(bytes.readUInt8(cursor)); cursor += 1; }
    else if (ai === 25) { argument = BigInt(bytes.readUInt16BE(cursor)); cursor += 2; }
    else if (ai === 26) { argument = BigInt(bytes.readUInt32BE(cursor)); cursor += 4; }
    else if (ai === 27) { argument = bytes.readBigUInt64BE(cursor); cursor += 8; }
    else throw new Error('indefinite/reserved CBOR form not accepted');
    const n = Number(argument);
    if (!Number.isSafeInteger(n)) throw new Error('CBOR argument exceeds safe integer');
    if (major === 0) return [n, cursor];
    if (major === 1) return [-1 - n, cursor];
    if (major === 2 || major === 3) {
      if (cursor + n > bytes.length) throw new Error('truncated CBOR string');
      const raw = bytes.subarray(cursor, cursor + n);
      return [major === 2 ? Buffer.from(raw) : raw.toString('utf8'), cursor + n];
    }
    if (major === 4) {
      const array = [];
      for (let i = 0; i < n; i += 1) { const [item, next] = read(cursor); array.push(item); cursor = next; }
      return [array, cursor];
    }
    if (major === 5) {
      const map = new Map();
      for (let i = 0; i < n; i += 1) {
        const [key, afterKey] = read(cursor); const [item, afterItem] = read(afterKey);
        if (map.has(key)) throw new Error('duplicate CBOR map key');
        map.set(key, item); cursor = afterItem;
      }
      return [map, cursor];
    }
    if (major === 6) { const [item, next] = read(cursor); return [new CborTag(n, item), next]; }
    if (major === 7 && ai === 20) return [false, cursor];
    if (major === 7 && ai === 21) return [true, cursor];
    if (major === 7 && ai === 22) return [null, cursor];
    throw new Error('unsupported CBOR primitive');
  }
  const [value, offset] = read(0);
  if (offset !== bytes.length) throw new Error('trailing CBOR data');
  return value;
}

function coseProtected(alg, kid, scope, nonce) {
  return new Map([
    [1, ALG_IDS[alg]],
    [4, Buffer.from(kid, 'utf8')],
    [-70000, scope],
    [-70001, nonce],
    [-70002, JCS_NAME],
  ]);
}

function signCoseDetached(payload, { alg, kid, scope, nonce }, privateKey) {
  if (!(alg in ALG_IDS)) throw new Error(`unsupported COSE algorithm: ${alg}`);
  const protectedBytes = cborEncode(coseProtected(alg, kid, scope, nonce));
  const toBeSigned = cborEncode(['Signature1', protectedBytes, Buffer.alloc(0), Buffer.from(payload)]);
  const signature = signRaw(alg, toBeSigned, privateKey);
  return cborEncode(new CborTag(18, [protectedBytes, new Map(), null, signature]));
}

function mapFieldEqual(map, key, expected) {
  const actual = map.get(key);
  if (Buffer.isBuffer(actual)) return Buffer.isBuffer(expected) && actual.equals(expected);
  return actual === expected;
}

function verifyCoseDetached(artifact, payload, expected, publicKey) {
  try {
    const tagged = cborDecode(artifact);
    if (!(tagged instanceof CborTag) || tagged.tag !== 18 || !Array.isArray(tagged.value) || tagged.value.length !== 4) return false;
    const [protectedBytes, unprotected, embeddedPayload, signature] = tagged.value;
    if (!Buffer.isBuffer(protectedBytes) || !(unprotected instanceof Map) || unprotected.size !== 0 || embeddedPayload !== null || !Buffer.isBuffer(signature)) return false;
    const header = cborDecode(protectedBytes);
    if (!(header instanceof Map) || header.size !== 5) return false;
    if (!mapFieldEqual(header, 1, ALG_IDS[expected.alg])) return false;
    if (!mapFieldEqual(header, 4, Buffer.from(expected.kid, 'utf8'))) return false;
    if (!mapFieldEqual(header, -70000, expected.scope) || !mapFieldEqual(header, -70001, expected.nonce) || !mapFieldEqual(header, -70002, JCS_NAME)) return false;
    const toBeSigned = cborEncode(['Signature1', protectedBytes, Buffer.alloc(0), Buffer.from(payload)]);
    return verifyRaw(expected.alg, toBeSigned, signature, publicKey);
  } catch (_) {
    return false;
  }
}

function signEnvelope(message, metadata, privateKey) {
  const payload = jcsCanonicalize(unsignedMessage(message));
  let artifact;
  if (metadata.format === JWS_FORMAT) artifact = Buffer.from(signJwsDetached(payload, metadata, privateKey), 'ascii');
  else if (metadata.format === COSE_FORMAT) artifact = signCoseDetached(payload, metadata, privateKey);
  else throw new Error(`unsupported signature format: ${metadata.format}`);
  return {
    alg: metadata.alg,
    canonicalization: JCS_NAME,
    format: metadata.format,
    kid: metadata.kid,
    nonce: metadata.nonce,
    scope: metadata.scope,
    value: metadata.format === JWS_FORMAT ? artifact.toString('ascii') : base64url(artifact),
  };
}

function verifyEnvelope(message, envelope, publicKey, expectedScope) {
  if (!envelope || envelope.canonicalization !== JCS_NAME || envelope.scope !== expectedScope) return false;
  if (!['ES256', 'Ed25519'].includes(envelope.alg)) return false;
  const payload = jcsCanonicalize(unsignedMessage(message));
  const expected = { alg: envelope.alg, kid: envelope.kid, scope: envelope.scope, nonce: envelope.nonce };
  if (envelope.format === JWS_FORMAT) return verifyJwsDetached(envelope.value, payload, expected, publicKey);
  if (envelope.format === COSE_FORMAT) return verifyCoseDetached(fromBase64url(envelope.value), payload, expected, publicKey);
  return false;
}

function generateKeys() {
  return {
    ES256: crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' }),
    Ed25519: crypto.generateKeyPairSync('ed25519'),
  };
}

module.exports = {
  ALG_IDS, COSE_FORMAT, JCS_NAME, JWS_FORMAT, base64url, cborDecode, cborEncode,
  fromBase64url, generateKeys, jcsCanonicalize, signEnvelope, unsignedMessage, verifyEnvelope,
};
