import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {
  admitTiming, calculateTimingBounds, deterministicEd25519KeyPair,
  jcsCanonicalize, sha256Hex, signDetachedJws, timingProfiles,
} from './rdinp_client.mjs';


const here = path.dirname(fileURLToPath(import.meta.url));
const day = path.dirname(here);
const root = path.resolve(day, '..', '..');
const data = path.join(day, 'data');
fs.mkdirSync(data, {recursive: true});
const registry = JSON.parse(fs.readFileSync(path.join(root, 'protocol-registry-v0.4-draft.json'), 'utf8'));

const operations = new Map(registry.endpoints.map((item) => [item.operationId, item]));
const requiredOperations = {
  admitReplicatedResourceTiming: ['POST', '/replicated-resource-timing/admit'],
  reserveAtomicResourceBundle: ['POST', '/rdinp/v0.4/negotiations/{negotiationId}/bundle-reservations'],
};
for (const [operationId, expected] of Object.entries(requiredOperations)) {
  const actual = operations.get(operationId);
  if (!actual || actual.method !== expected[0] || actual.path !== expected[1]) {
    throw new Error(`frozen endpoint mismatch: ${operationId}`);
  }
}

const timingRows = [];
for (const profile of timingProfiles()) {
  const bound = calculateTimingBounds(profile).certifiedDeadlineBoundMs;
  for (const [boundary, deadlineMs] of [['EQUALITY', bound], ['MINUS_ONE', bound - 1], ['PLUS_ONE', bound + 1]]) {
    timingRows.push({profile, boundary, deadlineMs, nodeResult: admitTiming(profile, deadlineMs)});
  }
}
fs.writeFileSync(path.join(data, 'node-timing-requests.jsonl'), timingRows.map(JSON.stringify).join('\n') + '\n');

const keyPair = deterministicEd25519KeyPair();
const publicKeyJwk = keyPair.publicKey.export({format: 'jwk'});
const messageTypes = {
  'RDINP-DECISION-QUERY-V0.4-DRAFT': 'DECISION_QUERY',
  'RDINP-DISTRIBUTED-DECISION-V0.4-DRAFT': 'DECISION_CERTIFICATE',
  'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT': 'OFFER',
  'RDINP-PREPARE-VOTE-V0.4-DRAFT': 'PREPARE_VOTE',
  'RDINP-PROFILE-CONTROL-V0.4-DRAFT': 'PROFILE_UPDATE',
  'RDINP-REPLICA-ACCEPT-V0.4-DRAFT': 'ACCEPT_RECEIPT',
};
const signatureVectors = [];
for (const [index, item] of registry.signatureScopes.entries()) {
  const scope = item.scope;
  const base = {
    protocol: '6G-RDINP', version: '0.4-draft',
    messageType: messageTypes[scope], messageId: `day50-${index + 1}`,
    ordinal: index + 1, unicodeProbe: '资源协商-6G',
  };
  const envelope = signDetachedJws(base, scope, keyPair, `day50-nonce-${index + 1}`);
  const signed = {...base, signature: envelope};
  signatureVectors.push({caseId: `SIG-${index + 1}-VALID`, expectedVerified: true, expectedScope: scope, publicKeyJwk, message: signed});
  signatureVectors.push({caseId: `SIG-${index + 1}-TAMPER`, expectedVerified: false, expectedScope: scope, publicKeyJwk, message: {...signed, ordinal: 1000 + index}});
  signatureVectors.push({caseId: `SIG-${index + 1}-WRONG-SCOPE`, expectedVerified: false, expectedScope: `${scope}-WRONG`, publicKeyJwk, message: signed});
}
fs.writeFileSync(path.join(data, 'node-signature-vectors.json'), JSON.stringify({vectors: signatureVectors}, null, 2));

const snapshot = [
  {resourceId: 'buffer', resourceVersion: 1, unit: 'MiB', capacityLowerBound: 20.5},
  {resourceId: 'radio', resourceVersion: 1, unit: 'MHz', capacityLowerBound: 10.5},
];
const baseItems = [
  {resourceId: 'radio', resourceVersion: 1, amount: 4.5, unit: 'MHz'},
  {resourceId: 'buffer', resourceVersion: 1, amount: 8.5, unit: 'MiB'},
];
const resourceCommands = {
  setup: snapshot,
  resourceSnapshotDigest: sha256Hex(snapshot),
  negotiationId: 'day50-negotiation', idempotencyKey: 'day50-idempotency',
  validUntil: '2030-01-01T00:00:00+00:00', items: baseItems,
  conflictingItems: [{...baseItems[0], amount: 5.5}, baseItems[1]],
  infeasibleItems: [{...baseItems[0], amount: 7.0}, {...baseItems[1], amount: 13.0}],
};
fs.writeFileSync(path.join(data, 'node-resource-commands.json'), JSON.stringify(resourceCommands, null, 2));

const errorRoutes = registry.outcomeErrorMappings.map((item) => ({
  ...item,
  registered: registry.errorCodes.includes(item.errorCode),
  routeKey: `${item.outcome}->${item.errorCode}`,
}));
fs.writeFileSync(path.join(data, 'node-error-routing.json'), JSON.stringify({routes: errorRoutes}, null, 2));

const clientInventory = {
  implementation: 'independent-node-client', runtime: process.version,
  timingInteractions: timingRows.length, signatureInteractions: signatureVectors.length,
  resourceOperations: 6, errorRoutes: errorRoutes.length,
  endpointBindingsConsumed: Object.keys(requiredOperations).length,
  canonicalProbeSha256: sha256Hex({z: 1, a: '资源', nested: [true, null, 1.5]}),
  canonicalProbeUtf8: jcsCanonicalize({z: 1, a: '资源', nested: [true, null, 1.5]}).toString('utf8'),
};
fs.writeFileSync(path.join(data, 'client-inventory.json'), JSON.stringify(clientInventory, null, 2));
console.log(JSON.stringify(clientInventory));
