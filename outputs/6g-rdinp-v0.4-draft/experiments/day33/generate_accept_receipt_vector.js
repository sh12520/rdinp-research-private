'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {
  ACCEPT_SCOPE, generateAcceptReceiptKeyPair, signAcceptReceipt, verifyAcceptReceipt,
} = require('../../security/accept_receipt_crypto');

const outputDir = process.argv[2] ? path.resolve(process.argv[2]) : path.join(__dirname, 'vectors');
fs.mkdirSync(outputDir, { recursive: true });
const keys = generateAcceptReceiptKeyPair();
const kid = 'did:example:r1#day33-accept-es256';
const receipt = signAcceptReceipt({
  protocol: '6G-RDINP', version: '0.4-draft', messageType: 'ACCEPT_RECEIPT',
  transactionId: 'day33-public-vector', ballot: 65537,
  certificateDigest: 'a'.repeat(64), replicaId: 'r1',
  replicaSetDigest: 'b'.repeat(64), acceptedAt: '2026-09-11T00:00:00.000Z',
}, keys.privateKeyPem, kid);
if (!verifyAcceptReceipt(receipt, keys.publicKeyPem, {
  kid, transactionId: receipt.transactionId, ballot: receipt.ballot,
  certificateDigest: receipt.certificateDigest, replicaId: receipt.replicaId,
  replicaSetDigest: receipt.replicaSetDigest,
})) throw new Error('generated vector does not verify');
fs.writeFileSync(path.join(outputDir, 'accept-receipt-public.pem'), keys.publicKeyPem);
fs.writeFileSync(path.join(outputDir, 'accept-receipt-vector.json'), `${JSON.stringify({
  generatedOn: '2026-09-11', scope: ACCEPT_SCOPE, publicKeyFile: 'accept-receipt-public.pem', receipt,
}, null, 2)}\n`);
console.log('Generated one real ES256 detached-JWS ACCEPT_RECEIPT vector.');
