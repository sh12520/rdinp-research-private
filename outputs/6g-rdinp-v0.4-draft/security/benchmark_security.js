'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {
  COSE_FORMAT, JWS_FORMAT, fromBase64url, generateKeys, jcsCanonicalize,
  signEnvelope, unsignedMessage, verifyEnvelope,
} = require('./rdinp_crypto');

const HERE = __dirname;
const SAMPLES = 300;
const INNER = 20;
const DEADLINE_MS = 320;
const methods = [
  { method: 'JWS-ES256', format: JWS_FORMAT, alg: 'ES256' },
  { method: 'JWS-Ed25519', format: JWS_FORMAT, alg: 'Ed25519' },
  { method: 'COSE-ES256', format: COSE_FORMAT, alg: 'ES256' },
  { method: 'COSE-Ed25519', format: COSE_FORMAT, alg: 'Ed25519' },
];

function load(relative) {
  const value = JSON.parse(fs.readFileSync(path.join(HERE, relative), 'utf8'));
  delete value.signature;
  return value;
}

const profile = load(path.join('..', 'conformance', 'generated', 'valid', 'profile_update.json'));
const offer = load(path.join('..', 'negotiation-examples', 'offer-valid.json'));
const evidence = structuredClone(offer);
evidence.messageId = '00000000-0000-4000-8000-000000002500';
evidence.payload.benchmarkOnlyEvidence = 'x'.repeat(16 * 1024);

const messages = [
  { messageClass: 'PROFILE_UPDATE', schemaStatus: 'valid-v0.4-vector', value: profile },
  { messageClass: 'OFFER', schemaStatus: 'valid-v0.4-vector', value: offer },
  { messageClass: 'OFFER_EVIDENCE_16K', schemaStatus: 'benchmark-only-size-stress', value: evidence },
];

function nsPerCall(fn, count = INNER) {
  const start = process.hrtime.bigint();
  let result;
  for (let i = 0; i < count; i += 1) result = fn();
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

const keys = generateKeys();
for (const method of methods) {
  const message = offer;
  const metadata = {
    ...method, kid: `did:example:resource-01#${method.alg.toLowerCase()}`,
    scope: 'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT', nonce: 'warmup',
  };
  for (let i = 0; i < 400; i += 1) {
    const envelope = signEnvelope(message, metadata, keys[method.alg].privateKey);
    if (!verifyEnvelope({ ...message, signature: envelope }, envelope, keys[method.alg].publicKey, metadata.scope)) throw new Error('warmup verification failed');
  }
}

const rows = [];
let verificationFailures = 0;
for (const messageInfo of messages) {
  for (let sample = 1; sample <= SAMPLES; sample += 1) {
    const rotation = sample % methods.length;
    const ordered = methods.slice(rotation).concat(methods.slice(0, rotation));
    for (const method of ordered) {
      const message = messageInfo.value;
      const metadata = {
        format: method.format, alg: method.alg,
        kid: `did:example:resource-01#${method.alg.toLowerCase()}`,
        scope: 'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT',
        nonce: `day25-${messageInfo.messageClass}-${sample}`,
      };
      const canonical = nsPerCall(() => jcsCanonicalize(unsignedMessage(message)));
      const signed = nsPerCall(() => signEnvelope(message, metadata, keys[method.alg].privateKey));
      const envelope = signed.result;
      const signedMessage = { ...message, signature: envelope };
      const verified = nsPerCall(() => verifyEnvelope(signedMessage, envelope, keys[method.alg].publicKey, metadata.scope));
      if (!verified.result) verificationFailures += 1;
      const payloadBytes = canonical.result.length;
      const artifactBytes = method.format === JWS_FORMAT ? Buffer.byteLength(envelope.value, 'ascii') : fromBase64url(envelope.value).length;
      const embeddedValueBytes = Buffer.byteLength(envelope.value, 'ascii');
      const signedWireBytes = jcsCanonicalize(signedMessage).length;
      const twoEndpointProcessingMs = signed.ms + verified.ms;
      rows.push({
        sample, messageClass: messageInfo.messageClass, schemaStatus: messageInfo.schemaStatus,
        method: method.method, format: method.format, alg: method.alg,
        payloadBytes, artifactBytes, embeddedValueBytes, signedWireBytes,
        wireExpansionBytes: signedWireBytes - payloadBytes,
        wireExpansionRatio: signedWireBytes / payloadBytes,
        canonicalizeMs: canonical.ms, signerPathMs: signed.ms, verifierPathMs: verified.ms,
        twoEndpointProcessingMs,
        deadlineBudgetPercent: 100 * twoEndpointProcessingMs / DEADLINE_MS,
        verified: verified.result ? 1 : 0,
      });
    }
  }
}

const dataPath = path.join(HERE, 'data', 'security-benchmark-raw.csv');
writeCsv(dataPath, rows);
const host = {
  generatedAt: new Date().toISOString(), node: process.version, openssl: process.versions.openssl,
  platform: process.platform, arch: process.arch, cpu: os.cpus()[0]?.model ?? 'unknown',
  logicalCpuCount: os.cpus().length, samplesPerCondition: SAMPLES,
  innerIterationsPerSample: INNER, deadlineBudgetMs: DEADLINE_MS,
  conditions: messages.length * methods.length, rows: rows.length,
  verificationFailures,
  messageClasses: messages.map(({ messageClass, schemaStatus, value }) => ({
    messageClass, schemaStatus, canonicalBytes: jcsCanonicalize(value).length,
  })),
};
fs.writeFileSync(path.join(HERE, 'data', 'benchmark-host.json'), `${JSON.stringify(host, null, 2)}\n`);
console.log(JSON.stringify(host));
