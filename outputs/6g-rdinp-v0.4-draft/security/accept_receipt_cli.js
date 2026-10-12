'use strict';

const fs = require('node:fs');
const {
  generateAcceptReceiptKeyPair, signAcceptReceipt, verifyAcceptReceipt,
} = require('./accept_receipt_crypto');

function readInput() {
  return JSON.parse(fs.readFileSync(0, 'utf8'));
}

function main() {
  const input = readInput();
  if (input.op === 'generate') {
    const keys = generateAcceptReceiptKeyPair();
    fs.writeFileSync(input.privateKeyPath, keys.privateKeyPem, { mode: 0o600 });
    fs.writeFileSync(input.publicKeyPath, keys.publicKeyPem);
    return { generated: true };
  }
  if (input.op === 'sign') {
    const privateKey = fs.readFileSync(input.privateKeyPath, 'utf8');
    return { receipt: signAcceptReceipt(input.receipt, privateKey, input.kid, input.format) };
  }
  if (input.op === 'verify') {
    const publicKey = fs.readFileSync(input.publicKeyPath, 'utf8');
    return { valid: verifyAcceptReceipt(input.receipt, publicKey, input.expected || {}) };
  }
  throw new Error('unsupported operation');
}

try {
  process.stdout.write(`${JSON.stringify(main())}\n`);
} catch (error) {
  process.stderr.write(`${error.stack || error}\n`);
  process.exitCode = 1;
}
