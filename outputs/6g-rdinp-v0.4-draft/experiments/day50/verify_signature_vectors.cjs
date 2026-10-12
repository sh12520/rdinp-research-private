'use strict';

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {verifyEnvelope} = require('../../security/rdinp_crypto.js');

const here = __dirname;
const data = path.join(here, 'data');
const document = JSON.parse(fs.readFileSync(path.join(data, 'node-signature-vectors.json'), 'utf8'));
const rows = [];
for (const vector of document.vectors) {
  const publicKey = crypto.createPublicKey({key: vector.publicKeyJwk, format: 'jwk'});
  const verified = verifyEnvelope(vector.message, vector.message.signature, publicKey, vector.expectedScope);
  rows.push({
    caseId: vector.caseId,
    caseClass: vector.caseId.endsWith('-VALID') ? 'VALID' : vector.caseId.endsWith('-TAMPER') ? 'TAMPER' : 'WRONG_SCOPE',
    expectedVerified: vector.expectedVerified,
    actualVerified: verified,
    passed: verified === vector.expectedVerified,
  });
}
const fields = ['caseId', 'caseClass', 'expectedVerified', 'actualVerified', 'passed'];
const csv = [fields.join(','), ...rows.map((row) => fields.map((field) => row[field]).join(','))].join('\n') + '\n';
fs.writeFileSync(path.join(data, 'signature-interop-results.csv'), csv);
console.log(JSON.stringify({signatureInteractions: rows.length, passed: rows.filter((row) => row.passed).length}));
