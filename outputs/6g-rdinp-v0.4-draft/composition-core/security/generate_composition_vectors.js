'use strict';

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {
  COSE_FORMAT, JWS_FORMAT, cborDecode, fromBase64url, jcsCanonicalize,
  signEnvelope, verifyEnvelope,
} = require('../../security/rdinp_crypto');

const HERE = __dirname;
const CORE = path.dirname(HERE);
const OUTPUT_ROOT = process.env.RDINP_SECURITY_OUTPUT_ROOT
  ? path.resolve(process.env.RDINP_SECURITY_OUTPUT_ROOT) : HERE;
const SCOPE = 'RDINP-COMPOSITION-V0.4-DRAFT';
const MAX_DATAGRAM_BYTES = 1400;
const CASES = [
  ['INTENT_REQUEST', 'intent-request.json', 'INTENT_REQUEST'],
  ['INTENT_DECISION', 'intent-offer.json', 'INTENT_DECISION'],
  ['COMMIT_REQUEST', 'commit-request.json', 'COMMIT_REQUEST'],
  ['COMMIT_RECEIPT', 'commit-receipt.json', 'COMMIT_RECEIPT'],
  ['TERMINAL_RESOURCE_COMMITTED', 'terminal-committed.json', 'NEGOTIATION_TERMINAL_RECORD'],
  ['TERMINAL_ASSUMPTION_BOUND_EXCEEDED', 'terminal-assumption-exceeded.json', 'NEGOTIATION_TERMINAL_RECORD'],
  ['TERMINAL_RECOVERY_REQUIRED', 'terminal-recovery-required.json', 'NEGOTIATION_TERMINAL_RECORD'],
];

function loadExample(name) {
  return JSON.parse(fs.readFileSync(path.join(CORE, 'examples', name), 'utf8'));
}

function tamper(message) {
  const value = JSON.parse(JSON.stringify(message));
  if (value.recordType === 'NEGOTIATION_TERMINAL_RECORD') value.elapsedMs += 0.01;
  else if (value.messageType === 'INTENT_REQUEST') value.body.requestedResources.cpuMilli += 1;
  else if (value.messageType === 'INTENT_DECISION') value.body.resourceEpoch += 1;
  else if (value.messageType === 'COMMIT_REQUEST') value.body.fencingToken += 1;
  else value.body.currentResourceEpoch += 1;
  return value;
}

function reverseObject(value) {
  if (Array.isArray(value)) return value.map(reverseObject);
  if (!value || typeof value !== 'object') return value;
  return Object.fromEntries(Object.entries(value).reverse().map(([key, item]) => [key, reverseObject(item)]));
}

function main() {
  const keyPair = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });
  const wrongKeyPair = crypto.generateKeyPairSync('ec', { namedCurve: 'P-256' });
  const publicKeySpkiPem = keyPair.publicKey.export({ type: 'spki', format: 'pem' });
  const generatedAt = new Date().toISOString();
  const vectors = [];

  for (const [caseClass, file, discriminator] of CASES) {
    for (const format of [JWS_FORMAT, COSE_FORMAT]) {
      const message = loadExample(file);
      delete message.signature;
      assert.equal(message.messageType || message.recordType, discriminator);
      const formatName = format === JWS_FORMAT ? 'JWS' : 'COSE';
      const metadata = {
        alg: 'ES256', format,
        kid: 'did:example:composition-test#es256-1',
        scope: SCOPE, nonce: `composition-${caseClass.toLowerCase()}-${formatName.toLowerCase()}-001`,
      };
      const envelope = signEnvelope(message, metadata, keyPair.privateKey);
      const signedMessage = { ...message, signature: envelope };
      const canonicalPayloadBytes = jcsCanonicalize(message).length;
      const signedWireBytes = jcsCanonicalize(signedMessage).length;
      const artifact = format === JWS_FORMAT
        ? Buffer.from(envelope.value, 'ascii') : fromBase64url(envelope.value);
      const signatureBytes = format === JWS_FORMAT
        ? fromBase64url(envelope.value.split('.')[2]).length
        : cborDecode(artifact).value[3].length;

      const checks = {
        validSignature: verifyEnvelope(signedMessage, envelope, keyPair.publicKey, SCOPE),
        reorderedProperties: verifyEnvelope(reverseObject(signedMessage), envelope, keyPair.publicKey, SCOPE),
        payloadTamperRejected: !verifyEnvelope({ ...tamper(message), signature: envelope }, envelope, keyPair.publicKey, SCOPE),
        wrongScopeRejected: !verifyEnvelope(signedMessage, envelope, keyPair.publicKey, 'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT'),
        wrongNonceRejected: !verifyEnvelope(signedMessage, { ...envelope, nonce: 'wrong-nonce' }, keyPair.publicKey, SCOPE),
        wrongKeyRejected: !verifyEnvelope(signedMessage, envelope, wrongKeyPair.publicKey, SCOPE),
      };
      const singleDatagram = signedWireBytes <= MAX_DATAGRAM_BYTES;
      const failedChecks = Object.entries(checks).filter(([, value]) => !value).map(([name]) => name);
      assert.ok(failedChecks.length === 0,
        `${caseClass}/${formatName} security check failed: ${failedChecks.join(',')}`);
      assert.equal(signatureBytes, 64, `${caseClass}/${formatName} ES256 raw signature must be 64 bytes`);
      if (format === COSE_FORMAT) {
        assert.equal(singleDatagram, true,
          `${caseClass}/COSE exceeds ${MAX_DATAGRAM_BYTES}: ${signedWireBytes}`);
      }
      vectors.push({
        caseId: `COMPOSITION-${caseClass}-${formatName}-ES256`,
        caseClass, messageType: message.messageType || null,
        terminalState: message.terminalState || null,
        format, binding: format === JWS_FORMAT ? 'HTTP_JSON' : 'UDP_CONSTRAINED',
        sourceExample: file, canonicalPayloadBytes, artifactBytes: artifact.length,
        signedWireBytes, wireExpansionBytes: signedWireBytes - canonicalPayloadBytes,
        maxDatagramBytes: MAX_DATAGRAM_BYTES, singleDatagram, signatureBytes,
        signedMessage, checks,
      });
    }
  }

  const output = {
    protocol: '6G-RDINP', version: '0.4-draft', generatedAt,
    profiles: ['RDINP-JWS-ES256-JCS-2026A', 'RDINP-COSE-ES256-JCS-2026A'], scope: SCOPE,
    keyUse: 'PUBLIC TEST VECTOR ONLY; NOT FOR PRODUCTION',
    publicKeySpkiPem, vectors,
  };
  const vectorDir = path.join(OUTPUT_ROOT, 'vectors');
  const resultDir = path.join(OUTPUT_ROOT, 'results');
  fs.mkdirSync(vectorDir, { recursive: true });
  fs.mkdirSync(resultDir, { recursive: true });
  fs.writeFileSync(path.join(vectorDir, 'composition-es256-vectors.json'), `${JSON.stringify(output, null, 2)}\n`);

  const summary = {
    protocol: output.protocol, version: output.version, generatedAt,
    cases: vectors.length,
    securityAssertions: vectors.length * 6,
    signatureLengthAssertions: vectors.length,
    allVerified: vectors.every((item) => Object.values(item.checks).every(Boolean)),
    coseAllSingleDatagram: vectors.filter((item) => item.format === COSE_FORMAT).every((item) => item.singleDatagram),
    jwsDatagramViolations: vectors.filter((item) => item.format === JWS_FORMAT && !item.singleDatagram)
      .map((item) => ({ caseClass: item.caseClass, signedWireBytes: item.signedWireBytes,
        excessBytes: item.signedWireBytes - MAX_DATAGRAM_BYTES })),
    maximumCoseSignedWireBytes: Math.max(...vectors.filter((item) => item.format === COSE_FORMAT).map((item) => item.signedWireBytes)),
    minimumCoseHeadroomBytes: Math.min(...vectors.filter((item) => item.format === COSE_FORMAT)
      .map((item) => MAX_DATAGRAM_BYTES - item.signedWireBytes)),
  };
  fs.writeFileSync(path.join(resultDir, 'security-summary.json'), `${JSON.stringify(summary, null, 2)}\n`);
  const csv = ['caseClass,format,binding,canonicalPayloadBytes,artifactBytes,signedWireBytes,wireExpansionBytes,maxDatagramBytes,headroomBytes,singleDatagram,signatureBytes'];
  for (const item of vectors) {
    csv.push([item.caseClass, item.format, item.binding, item.canonicalPayloadBytes,
      item.artifactBytes, item.signedWireBytes, item.wireExpansionBytes, item.maxDatagramBytes,
      item.maxDatagramBytes - item.signedWireBytes, item.singleDatagram, item.signatureBytes].join(','));
  }
  fs.writeFileSync(path.join(resultDir, 'wire-size.csv'), `${csv.join('\n')}\n`);
  console.log(JSON.stringify(summary));
}

main();
