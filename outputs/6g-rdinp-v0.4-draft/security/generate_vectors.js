'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { COSE_FORMAT, JWS_FORMAT, generateKeys, signEnvelope, verifyEnvelope } = require('./rdinp_crypto');

const here = __dirname;
const messagePath = path.join(here, '..', 'negotiation-examples', 'offer-valid.json');
const message = JSON.parse(fs.readFileSync(messagePath, 'utf8'));
delete message.signature;
const keys = generateKeys();
const vectors = [];
for (const format of [JWS_FORMAT, COSE_FORMAT]) {
  for (const alg of ['ES256', 'Ed25519']) {
    const metadata = {
      format, alg, kid: `did:example:resource-01#day25-${alg.toLowerCase()}`,
      scope: 'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT', nonce: `day25-${format}-${alg}`,
    };
    const envelope = signEnvelope(message, metadata, keys[alg].privateKey);
    vectors.push({
      caseId: `${format}-${alg}`,
      message,
      envelope,
      publicKeySpkiPem: keys[alg].publicKey.export({ type: 'spki', format: 'pem' }),
      verified: verifyEnvelope({ ...message, signature: envelope }, envelope, keys[alg].publicKey, metadata.scope),
    });
  }
}
const output = path.join(here, 'vectors', 'real-signature-vectors.json');
fs.mkdirSync(path.dirname(output), { recursive: true });
fs.writeFileSync(output, `${JSON.stringify({ generatedBy: 'Node.js crypto/OpenSSL', vectors }, null, 2)}\n`);
console.log(JSON.stringify({ output, vectors: vectors.length, verified: vectors.filter((v) => v.verified).length }));
