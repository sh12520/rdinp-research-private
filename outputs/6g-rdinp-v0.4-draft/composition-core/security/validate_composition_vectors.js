'use strict';

const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { jcsCanonicalize, verifyEnvelope } = require('../../security/rdinp_crypto');

const HERE = __dirname;
const OUTPUT_ROOT = process.env.RDINP_SECURITY_OUTPUT_ROOT
  ? path.resolve(process.env.RDINP_SECURITY_OUTPUT_ROOT) : HERE;
const file = path.join(OUTPUT_ROOT, 'vectors', 'composition-es256-vectors.json');
const document = JSON.parse(fs.readFileSync(file, 'utf8'));
const publicKey = crypto.createPublicKey(document.publicKeySpkiPem);
const expectedClasses = [
  'INTENT_REQUEST', 'INTENT_DECISION', 'COMMIT_REQUEST', 'COMMIT_RECEIPT',
  'TERMINAL_RESOURCE_COMMITTED', 'TERMINAL_ASSUMPTION_BOUND_EXCEEDED',
  'TERMINAL_RECOVERY_REQUIRED',
];

assert.equal(document.protocol, '6G-RDINP');
assert.equal(document.version, '0.4-draft');
assert.equal(document.scope, 'RDINP-COMPOSITION-V0.4-DRAFT');
assert.deepEqual([...new Set(document.vectors.map((item) => item.caseClass))], expectedClasses);
assert.equal(document.vectors.length, 14);

let assertions = 5;
for (const vector of document.vectors) {
  const message = vector.signedMessage;
  const envelope = message.signature;
  assert.equal(verifyEnvelope(message, envelope, publicKey, document.scope), true);
  assert.equal(jcsCanonicalize(message).length, vector.signedWireBytes);
  if (vector.binding === 'UDP_CONSTRAINED') {
    assert.equal(vector.signedWireBytes <= vector.maxDatagramBytes, true);
  }
  assert.equal(Object.values(vector.checks).every(Boolean), true);
  assertions += 4;
}

console.log(JSON.stringify({ status: 'PASS', vectors: document.vectors.length, assertions }));
