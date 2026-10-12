'use strict';

const assert = require('node:assert/strict');
const {
  COSE_FORMAT, JWS_FORMAT, generateKeys, jcsCanonicalize, signEnvelope, verifyEnvelope,
} = require('./rdinp_crypto');

const sample = {
  numbers: [333333333.33333329, 1E30, 4.50, 2e-3, 0.000000000000000000000000001],
  string: "€$\u000f\nA'B\"\\\\\"/",
  literals: [null, true, false],
};
const expected = '{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\\"/"}';
assert.equal(jcsCanonicalize(sample).toString('utf8'), expected, 'RFC 8785 section 3.2.2 sample');
assert.equal(jcsCanonicalize({ b: 1, a: { z: 2, y: 3 } }).toString(), '{"a":{"y":3,"z":2},"b":1}');
assert.equal(jcsCanonicalize({ n: -0 }).toString(), '{"n":0}');
assert.throws(() => jcsCanonicalize({ n: Infinity }), /non-finite/);
assert.throws(() => jcsCanonicalize({ s: '\ud800' }), /surrogate/);

const messageA = { z: 3, payload: { amount: 17, resource: 'slice-α' }, messageId: 'm-1' };
const messageReordered = { messageId: 'm-1', payload: { resource: 'slice-α', amount: 17 }, z: 3 };
const keys = generateKeys();
let count = 0;
for (const format of [JWS_FORMAT, COSE_FORMAT]) {
  for (const alg of ['ES256', 'Ed25519']) {
    const metadata = { format, alg, kid: `did:example:r#${alg}`, scope: 'RDINP-LOGICAL-MESSAGE-V0.4-DRAFT', nonce: `nonce-${format}-${alg}` };
    const envelope = signEnvelope(messageA, metadata, keys[alg].privateKey);
    assert.equal(verifyEnvelope({ ...messageA, signature: envelope }, envelope, keys[alg].publicKey, metadata.scope), true);
    assert.equal(verifyEnvelope({ ...messageReordered, signature: envelope }, envelope, keys[alg].publicKey, metadata.scope), true, 'JCS must remove property-order sensitivity');
    assert.equal(verifyEnvelope({ ...messageA, z: 4, signature: envelope }, envelope, keys[alg].publicKey, metadata.scope), false, 'tamper must fail');
    assert.equal(verifyEnvelope({ ...messageA, signature: envelope }, { ...envelope, nonce: 'wrong' }, keys[alg].publicKey, metadata.scope), false);
    assert.equal(verifyEnvelope({ ...messageA, signature: envelope }, { ...envelope, alg: alg === 'ES256' ? 'Ed25519' : 'ES256' }, keys[alg].publicKey, metadata.scope), false);
    assert.equal(verifyEnvelope({ ...messageA, signature: envelope }, envelope, keys[alg].publicKey, 'RDINP-PROFILE-CONTROL-V0.4-DRAFT'), false);
    count += 6;
  }
}
console.log(JSON.stringify({ status: 'PASS', assertions: count + 5, profiles: 4 }));
