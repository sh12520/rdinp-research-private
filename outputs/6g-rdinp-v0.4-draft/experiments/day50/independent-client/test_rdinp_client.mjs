import assert from 'node:assert/strict';
import test from 'node:test';
import crypto from 'node:crypto';
import {admitTiming, calculateTimingBounds, deterministicEd25519KeyPair, jcsCanonicalize, signDetachedJws, timingProfiles} from './rdinp_client.mjs';


test('JCS orders object keys and preserves UTF-8', () => {
  assert.equal(jcsCanonicalize({z: 1, a: '资源'}).toString(), '{"a":"资源","z":1}');
});

test('independent grid contains 144 timing profiles', () => {
  assert.equal(timingProfiles().length, 144);
});

test('closed deadline equality admits and minus one rejects', () => {
  const profile = timingProfiles().at(-1);
  const required = calculateTimingBounds(profile).certifiedDeadlineBoundMs;
  assert.equal(admitTiming(profile, required).decision, 'ADMITTED');
  assert.equal(admitTiming(profile, required - 1).decision, 'REJECTED_TIME_BUDGET');
});

test('fragment mismatch fails before admission', () => {
  const profile = {...timingProfiles()[0], proofFragments: 999};
  assert.throws(() => calculateTimingBounds(profile), /PROOF_FRAGMENT_COUNT_MISMATCH/);
});

test('detached Ed25519 artifact verifies with Node crypto primitives', () => {
  const pair = deterministicEd25519KeyPair();
  const message = {protocol: '6G-RDINP', version: '0.4-draft', messageType: 'OFFER', value: 7};
  const envelope = signDetachedJws(message, 'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT', pair, 'test-nonce');
  const [header, empty, signature] = envelope.value.split('.');
  assert.equal(empty, '');
  const input = Buffer.from(`${header}.${jcsCanonicalize(message).toString('base64url')}`, 'ascii');
  assert.ok(crypto.verify(null, input, pair.publicKey, Buffer.from(signature, 'base64url')));
});
