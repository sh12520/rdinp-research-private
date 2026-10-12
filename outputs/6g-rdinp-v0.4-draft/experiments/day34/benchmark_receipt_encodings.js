'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {
  ALG_IDS, COSE_FORMAT, JWS_FORMAT, base64url, cborDecode, cborEncode,
  fromBase64url, generateKeys, jcsCanonicalize,
} = require('../../security/rdinp_crypto');
const {
  ACCEPT_SCOPE, receiptNonce, signAcceptReceipt, verifyAcceptReceipt,
} = require('../../security/accept_receipt_crypto');

const HERE = __dirname;
const SAMPLES = 300;
const INNER = 10;
const FRAGMENT_PAYLOADS = [256, 512, 1024, 1280];
const CANDIDATE_RECEIPT_MAX = 1024;
const CANDIDATE_PROOF_MAX = 2048;

const variants = [
  { id: 'JSON-JWS-ES256', format: JWS_FORMAT, compact: false },
  { id: 'JSON-COSE-ES256', format: COSE_FORMAT, compact: false },
  { id: 'CBOR-COSE-ES256', format: COSE_FORMAT, compact: true },
];

function unsignedReceipt(replicaId) {
  return {
    protocol: '6G-RDINP', version: '0.4-draft', messageType: 'ACCEPT_RECEIPT',
    transactionId: 'day34-fixed-comparison', ballot: 65537,
    certificateDigest: 'a'.repeat(64), replicaId,
    replicaSetDigest: 'b'.repeat(64), acceptedAt: '2026-09-11T00:00:00.000Z',
  };
}

function compactMap(receipt) {
  if (receipt.signature.format !== COSE_FORMAT) throw new Error('compact binding requires COSE');
  return new Map([
    [1, receipt.transactionId], [2, receipt.ballot],
    [3, Buffer.from(receipt.certificateDigest, 'hex')], [4, receipt.replicaId],
    [5, Buffer.from(receipt.replicaSetDigest, 'hex')], [6, Date.parse(receipt.acceptedAt)],
    [7, fromBase64url(receipt.signature.value)],
  ]);
}

function decodeCompact(wire) {
  const map = cborDecode(wire);
  if (!(map instanceof Map) || map.size !== 7) throw new Error('invalid compact receipt map');
  const artifact = map.get(7);
  const tagged = cborDecode(artifact);
  if (!tagged || tagged.tag !== 18 || !Array.isArray(tagged.value)) throw new Error('invalid COSE_Sign1');
  const protectedMap = cborDecode(tagged.value[0]);
  if (!(protectedMap instanceof Map)) throw new Error('invalid protected header');
  const alg = Object.entries(ALG_IDS).find(([, value]) => value === protectedMap.get(1))?.[0];
  if (!alg) throw new Error('unknown algorithm');
  for (const digest of [map.get(3), map.get(5)]) {
    if (!Buffer.isBuffer(digest) || digest.length !== 32) throw new Error('invalid digest');
  }
  if (!Number.isSafeInteger(map.get(6))) throw new Error('invalid acceptedAt');
  return {
    protocol: '6G-RDINP', version: '0.4-draft', messageType: 'ACCEPT_RECEIPT',
    transactionId: map.get(1), ballot: map.get(2), certificateDigest: map.get(3).toString('hex'),
    replicaId: map.get(4), replicaSetDigest: map.get(5).toString('hex'),
    acceptedAt: new Date(map.get(6)).toISOString(),
    signature: {
      alg, canonicalization: protectedMap.get(-70002), format: COSE_FORMAT,
      kid: protectedMap.get(4).toString('utf8'), nonce: protectedMap.get(-70001),
      scope: protectedMap.get(-70000), value: base64url(artifact),
    },
  };
}

function encodeReceipt(variant, receipt) {
  return variant.compact ? cborEncode(compactMap(receipt)) : jcsCanonicalize(receipt);
}

function decodeReceipt(variant, wire) {
  return variant.compact ? decodeCompact(wire) : JSON.parse(Buffer.from(wire).toString('utf8'));
}

function encodeProof(variant, receipts) {
  return variant.compact ? cborEncode(receipts.map(compactMap)) : jcsCanonicalize(receipts);
}

function expectedFor(receipt, kid) {
  return {
    kid, transactionId: receipt.transactionId, ballot: receipt.ballot,
    certificateDigest: receipt.certificateDigest, replicaId: receipt.replicaId,
    replicaSetDigest: receipt.replicaSetDigest,
  };
}

function semanticEqual(actual, expected) {
  return ['protocol', 'version', 'messageType', 'transactionId', 'ballot',
    'certificateDigest', 'replicaId', 'replicaSetDigest', 'acceptedAt']
    .every((field) => actual[field] === expected[field]);
}

function measure(fn, count = INNER) {
  const start = process.hrtime.bigint();
  let result;
  for (let index = 0; index < count; index += 1) result = fn();
  return { ms: Number(process.hrtime.bigint() - start) / 1e6 / count, result };
}

function csvCell(value) {
  const text = String(value);
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

function writeCsv(file, rows) {
  const fields = Object.keys(rows[0]);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, `${fields.join(',')}\n${rows.map((row) => fields.map((field) => csvCell(row[field])).join(',')).join('\n')}\n`);
}

const keys = generateKeys().ES256;
const secondKeys = generateKeys().ES256;
const kids = { r1: 'did:example:r1#day34-es256', r2: 'did:example:r2#day34-es256' };
const fixed = {};

for (const variant of variants) {
  const first = signAcceptReceipt(unsignedReceipt('r1'), keys.privateKey, kids.r1, variant.format);
  const second = signAcceptReceipt(unsignedReceipt('r2'), secondKeys.privateKey, kids.r2, variant.format);
  const wire = encodeReceipt(variant, first);
  const proof = encodeProof(variant, [first, second]);
  const decoded = decodeReceipt(variant, wire);
  if (!semanticEqual(decoded, first) || !verifyAcceptReceipt(decoded, keys.publicKey, expectedFor(first, kids.r1))) {
    throw new Error(`${variant.id} fixed vector failed`);
  }
  fixed[variant.id] = { first, second, wire, proof };
}

for (const variant of variants) {
  for (let index = 0; index < 150; index += 1) {
    const receipt = signAcceptReceipt(unsignedReceipt('r1'), keys.privateKey, kids.r1, variant.format);
    const wire = encodeReceipt(variant, receipt);
    const decoded = decodeReceipt(variant, wire);
    if (!verifyAcceptReceipt(decoded, keys.publicKey, expectedFor(receipt, kids.r1))) throw new Error('warmup failed');
  }
}

const rows = [];
for (let sample = 1; sample <= SAMPLES; sample += 1) {
  const rotation = sample % variants.length;
  const ordered = variants.slice(rotation).concat(variants.slice(0, rotation));
  for (const variant of ordered) {
    const base = unsignedReceipt('r1');
    const signing = measure(() => {
      const receipt = signAcceptReceipt(base, keys.privateKey, kids.r1, variant.format);
      return { receipt, wire: encodeReceipt(variant, receipt) };
    });
    const verification = measure(() => {
      const decoded = decodeReceipt(variant, signing.result.wire);
      return {
        decoded,
        valid: semanticEqual(decoded, base)
          && verifyAcceptReceipt(decoded, keys.publicKey, expectedFor(base, kids.r1)),
      };
    });
    const receiptBytes = signing.result.wire.length;
    const proofBytes = fixed[variant.id].proof.length;
    const row = {
      sample, variant: variant.id, receiptBytes, twoReceiptProofBytes: proofBytes,
      signEncodeMs: signing.ms, decodeVerifyMs: verification.ms,
      totalProcessingMs: signing.ms + verification.ms,
      verified: verification.result.valid ? 1 : 0,
      receiptGate1024: receiptBytes <= CANDIDATE_RECEIPT_MAX ? 1 : 0,
      proofGate2048: proofBytes <= CANDIDATE_PROOF_MAX ? 1 : 0,
    };
    for (const payload of FRAGMENT_PAYLOADS) {
      row[`receiptFragments${payload}`] = Math.ceil(receiptBytes / payload);
      row[`proofFragments${payload}`] = Math.ceil(proofBytes / payload);
    }
    rows.push(row);
  }
}

let compactTamperRejected = false;
try {
  const tampered = Buffer.from(fixed['CBOR-COSE-ES256'].wire);
  tampered[Math.floor(tampered.length / 2)] ^= 1;
  const decoded = decodeCompact(tampered);
  compactTamperRejected = !verifyAcceptReceipt(decoded, keys.publicKey, expectedFor(unsignedReceipt('r1'), kids.r1));
} catch (_) {
  compactTamperRejected = true;
}

const dataDir = path.join(HERE, 'data');
writeCsv(path.join(dataDir, 'encoding-benchmark-raw.csv'), rows);
const publicKey = keys.publicKey.export({ type: 'spki', format: 'pem' });
const secondPublicKey = secondKeys.publicKey.export({ type: 'spki', format: 'pem' });
fs.writeFileSync(path.join(dataDir, 'encoding-vectors.json'), `${JSON.stringify({
  generatedOn: new Date().toISOString(),
  publicKeys: { r1: publicKey, r2: secondPublicKey },
  variants: variants.map((variant) => ({
    id: variant.id,
    signedReceipt: fixed[variant.id].first,
    receiptWireBase64: fixed[variant.id].wire.toString('base64'),
    proofWireBase64: fixed[variant.id].proof.toString('base64'),
    receiptBytes: fixed[variant.id].wire.length,
    twoReceiptProofBytes: fixed[variant.id].proof.length,
  })),
}, null, 2)}\n`);
fs.writeFileSync(path.join(dataDir, 'candidate-proof-budget.json'), `${JSON.stringify({
  protocol: '6G-RDINP', version: '0.4-draft', messageType: 'REPLICA_PROOF_BUDGET',
  securityProfileId: 'RDINP-COSE-ES256-COMPACT-CBOR-2026A',
  receiptMediaType: 'application/rdinp-accept-receipt+cbor',
  maxAcceptReceiptWireBytes: CANDIDATE_RECEIPT_MAX,
  maxLearnProofWireBytes: CANDIDATE_PROOF_MAX,
  fragmentPayloadBytes: 512, maxFragmentsPerProof: 4,
  boundedConsecutiveFragmentLoss: 2,
  maxTransactionIdUtf8Bytes: 64, maxKidUtf8Bytes: 64,
  maxReplicaIdUtf8Bytes: 16, maxQuorumReceipts: 2,
} , null, 2)}\n`);
fs.writeFileSync(path.join(dataDir, 'benchmark-host.json'), `${JSON.stringify({
  generatedAt: new Date().toISOString(), node: process.version, openssl: process.versions.openssl,
  platform: process.platform, arch: process.arch, cpu: os.cpus()[0]?.model ?? 'unknown',
  logicalCpuCount: os.cpus().length, samplesPerVariant: SAMPLES,
  innerIterationsPerSample: INNER, rows: rows.length, fragmentPayloadBytes: FRAGMENT_PAYLOADS,
  candidateReceiptMaxBytes: CANDIDATE_RECEIPT_MAX, candidateProofMaxBytes: CANDIDATE_PROOF_MAX,
  compactTamperRejected,
  authenticatedLogicalFields: ['protocol', 'version', 'messageType', 'transactionId', 'ballot',
    'certificateDigest', 'replicaId', 'replicaSetDigest', 'acceptedAt'],
  protectedMetadata: ['alg', 'canonicalization', 'kid', 'nonce', 'scope'],
  scope: ACCEPT_SCOPE,
}, null, 2)}\n`);

if (rows.some((row) => row.verified !== 1) || !compactTamperRejected) process.exitCode = 1;
console.log(JSON.stringify({ rows: rows.length, compactTamperRejected, sizes: Object.fromEntries(
  variants.map((variant) => [variant.id, {
    receipt: fixed[variant.id].wire.length, proof: fixed[variant.id].proof.length,
  }]),
) }));
