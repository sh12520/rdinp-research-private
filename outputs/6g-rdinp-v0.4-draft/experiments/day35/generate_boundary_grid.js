'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {
  COSE_FORMAT, JWS_FORMAT, cborEncode, fromBase64url, generateKeys, jcsCanonicalize,
} = require('../../security/rdinp_crypto');
const { signAcceptReceipt, verifyAcceptReceipt } = require('../../security/accept_receipt_crypto');

const HERE = __dirname;
const transactionLengths = [8, 32, 64];
const kidLengths = [16, 64, 128];
const replicaLengths = [2, 16, 32];
const quorumSizes = [2, 3, 5];
const fragmentPayloads = [256, 512, 1024, 1280];
const burstBounds = [0, 1, 2];
const variants = [
  { id: 'JSON-JWS-ES256', format: JWS_FORMAT, compact: false },
  { id: 'JSON-COSE-ES256', format: COSE_FORMAT, compact: false },
  { id: 'CBOR-COSE-ES256', format: COSE_FORMAT, compact: true },
];
const candidate = {
  maxAcceptReceiptWireBytes: 1024, maxLearnProofWireBytes: 2048,
  maxFragmentsPerProof: 4, maxTransactionIdUtf8Bytes: 64,
  maxKidUtf8Bytes: 128, maxReplicaIdUtf8Bytes: 32, maxQuorumReceipts: 5,
};

function exactAscii(length, prefix, index = 0) {
  const head = `${prefix}${index}`;
  if (head.length > length) throw new Error('requested identifier is too short');
  return head + prefix.repeat(length - head.length);
}

function makeUnsigned(transactionLength, replicaLength, replicaIndex) {
  return {
    protocol: '6G-RDINP', version: '0.4-draft', messageType: 'ACCEPT_RECEIPT',
    transactionId: 't'.repeat(transactionLength), ballot: 65537,
    certificateDigest: 'a'.repeat(64),
    replicaId: exactAscii(replicaLength, 'r', replicaIndex),
    replicaSetDigest: 'b'.repeat(64), acceptedAt: '2026-09-11T00:00:00.000Z',
  };
}

function compactMap(receipt) {
  return new Map([
    [1, receipt.transactionId], [2, receipt.ballot],
    [3, Buffer.from(receipt.certificateDigest, 'hex')], [4, receipt.replicaId],
    [5, Buffer.from(receipt.replicaSetDigest, 'hex')], [6, Date.parse(receipt.acceptedAt)],
    [7, fromBase64url(receipt.signature.value)],
  ]);
}

function encodeReceipt(variant, receipt) {
  return variant.compact ? cborEncode(compactMap(receipt)) : jcsCanonicalize(receipt);
}

function encodeProof(variant, receipts) {
  return variant.compact ? cborEncode(receipts.map(compactMap)) : jcsCanonicalize(receipts);
}

function writeCsv(file, rows) {
  const fields = Object.keys(rows[0]);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, `${fields.join(',')}\n${rows.map((row) => fields.map((field) => row[field]).join(',')).join('\n')}\n`);
}

const keyPairs = Array.from({ length: 5 }, () => generateKeys().ES256);
const rows = [];
let signatureChecks = 0;
let verificationFailures = 0;
let profile = 0;

for (const transactionLength of transactionLengths) {
  for (const kidLength of kidLengths) {
    for (const replicaLength of replicaLengths) {
      for (const quorumSize of quorumSizes) {
        for (const variant of variants) {
          const receipts = [];
          const receiptSizes = [];
          for (let index = 0; index < quorumSize; index += 1) {
            const unsigned = makeUnsigned(transactionLength, replicaLength, index);
            const kid = exactAscii(kidLength, 'k', index);
            const receipt = signAcceptReceipt(unsigned, keyPairs[index].privateKey, kid, variant.format);
            const valid = verifyAcceptReceipt(receipt, keyPairs[index].publicKey, {
              kid, transactionId: receipt.transactionId, ballot: receipt.ballot,
              certificateDigest: receipt.certificateDigest, replicaId: receipt.replicaId,
              replicaSetDigest: receipt.replicaSetDigest,
            });
            signatureChecks += 1;
            if (!valid) verificationFailures += 1;
            receipts.push(receipt);
            receiptSizes.push(encodeReceipt(variant, receipt).length);
          }
          const largestReceiptBytes = Math.max(...receiptSizes);
          const proofBytes = encodeProof(variant, receipts).length;
          for (const fragmentPayloadBytes of fragmentPayloads) {
            const proofFragments = Math.ceil(proofBytes / fragmentPayloadBytes);
            const receiptFragments = Math.ceil(largestReceiptBytes / fragmentPayloadBytes);
            for (const boundedConsecutiveFragmentLoss of burstBounds) {
              profile += 1;
              rows.push({
                profileId: `D35-P${String(profile).padStart(4, '0')}`,
                variant: variant.id, transactionIdUtf8Bytes: transactionLength,
                kidUtf8Bytes: kidLength, replicaIdUtf8Bytes: replicaLength,
                quorumReceipts: quorumSize, fragmentPayloadBytes,
                boundedConsecutiveFragmentLoss, largestReceiptWireBytes: largestReceiptBytes,
                learnProofWireBytes: proofBytes, receiptFragments, proofFragments,
                proofWorstCaseTransmissions: proofFragments * (boundedConsecutiveFragmentLoss + 1),
                candidateReceiptAccepted: largestReceiptBytes <= candidate.maxAcceptReceiptWireBytes ? 1 : 0,
                candidateProofAccepted: proofBytes <= candidate.maxLearnProofWireBytes ? 1 : 0,
                candidateFragmentAccepted: proofFragments <= candidate.maxFragmentsPerProof ? 1 : 0,
                candidateOverallAccepted: (
                  largestReceiptBytes <= candidate.maxAcceptReceiptWireBytes
                  && proofBytes <= candidate.maxLearnProofWireBytes
                  && proofFragments <= candidate.maxFragmentsPerProof
                ) ? 1 : 0,
              });
            }
          }
        }
      }
    }
  }
}

const dataDir = path.join(HERE, 'data');
writeCsv(path.join(dataDir, 'boundary-grid.csv'), rows);
fs.writeFileSync(path.join(dataDir, 'grid-definition.json'), `${JSON.stringify({
  generatedAt: new Date().toISOString(), node: process.version, openssl: process.versions.openssl,
  platform: process.platform, arch: process.arch, cpu: os.cpus()[0]?.model ?? 'unknown',
  domain: { transactionLengths, kidLengths, replicaLengths, quorumSizes, fragmentPayloads, burstBounds, variants: variants.map((item) => item.id) },
  expectedProfiles: 2916, actualProfiles: rows.length, signatureChecks, verificationFailures,
  candidateBudget: candidate,
  boundaryOracle: 'equality accepts; actual one unit above maximum rejects before state mutation',
}, null, 2)}\n`);
fs.writeFileSync(path.join(dataDir, 'finite-domain-candidate-budget.json'), `${JSON.stringify({
  protocol: '6G-RDINP', version: '0.4-draft', messageType: 'REPLICA_PROOF_BUDGET',
  securityProfileId: 'RDINP-COSE-ES256-COMPACT-CBOR-2026A',
  receiptMediaType: 'application/rdinp-accept-receipt+cbor',
  ...candidate, fragmentPayloadBytes: 512, boundedConsecutiveFragmentLoss: 2,
}, null, 2)}\n`);
if (rows.length !== 2916 || verificationFailures !== 0) process.exitCode = 1;
console.log(JSON.stringify({ profiles: rows.length, signatureChecks, verificationFailures }));
