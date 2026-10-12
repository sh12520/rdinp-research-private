'use strict';

const fs = require('node:fs');
const readline = require('node:readline');
const { verifyAcceptReceipt } = require('../../security/accept_receipt_crypto');

const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const members = config.members;
const input = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });

input.on('line', (line) => {
  try {
    const request = JSON.parse(line);
    const valid = request.receipts.every((receipt) => {
      const member = members[receipt.replicaId];
      if (!member) return false;
      const publicKey = fs.readFileSync(member.publicKeyPath, 'utf8');
      return verifyAcceptReceipt(receipt, publicKey, {
        kid: member.kid,
        ...request.expected,
        replicaId: receipt.replicaId,
      });
    });
    process.stdout.write(`${JSON.stringify({ valid })}\n`);
  } catch (error) {
    process.stdout.write(`${JSON.stringify({ valid: false, error: String(error) })}\n`);
  }
});
