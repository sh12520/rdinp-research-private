'use strict';

// UNIT FIXTURE ONLY: two memory-only P-256 keys; stdout contains public keys
// and signed message bytes, never private keys. No network or durable writes.
const crypto = require('node:crypto');
const readline = require('node:readline');
const {signEnvelope, verifyEnvelope} = require('../../6g-rdinp-v0.4-draft/security/rdinp_crypto');
const {canonicalize} = require('../local_evidence_bundle_node_v1');
const format = process.argv[2];
if (!['JWS-COMPACT-DETACHED', 'COSE-SIGN1-DETACHED'].includes(format)) throw new Error('test format');
const entries = [['agent-c', 'INITIATOR'], ['agent-s', 'RESPONDER']].map(([agentId, role]) => ({
  agentId, role, kid: 'ephemeral-' + role.toLowerCase(), alg: 'ES256', format,
  keys: crypto.generateKeyPairSync('ec', {namedCurve: 'P-256'}),
}));
process.stdout.write(JSON.stringify({contract: 'RDINP-LOCAL-MESSAGE-KEY-BINDINGS-V1-CANDIDATE',
  status: 'UNTRUSTED_CALLER_INPUT', bindings: entries.map(({keys, ...entry}) => ({...entry,
    publicKeySpkiPem: keys.publicKey.export({type: 'spki', format: 'pem'})}))}) + '\n');
readline.createInterface({input: process.stdin}).on('line', line => {
  const {message, nonce} = JSON.parse(line);
  const entry = entries.find(e => e.agentId === message.sender.agentId && e.role === message.sender.role);
  if (!entry) throw new Error('unknown fixture sender');
  const signed = {...message, signature: signEnvelope(message, {alg: 'ES256', format,
    kid: entry.kid, scope: 'RDINP-COMPOSITION-V0.5-CANDIDATE', nonce}, entry.keys.privateKey)};
  if (!verifyEnvelope(signed, signed.signature, entry.keys.publicKey, 'RDINP-COMPOSITION-V0.5-CANDIDATE'))
    throw new Error('fixture signature self-check');
  process.stdout.write(JSON.stringify({wireB64: canonicalize(signed).toString('base64')}) + '\n');
});
