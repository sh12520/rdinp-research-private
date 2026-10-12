import crypto from 'node:crypto';


export function jcsCanonicalize(value) {
  const active = new Set();
  function serialize(item) {
    if (item === null) return 'null';
    if (item === true) return 'true';
    if (item === false) return 'false';
    if (typeof item === 'string') return JSON.stringify(item);
    if (typeof item === 'number') {
      if (!Number.isFinite(item)) throw new Error('non-finite number is not I-JSON');
      return JSON.stringify(item);
    }
    if (typeof item !== 'object') throw new Error(`unsupported JSON type: ${typeof item}`);
    if (active.has(item)) throw new Error('cyclic JSON value');
    active.add(item);
    const output = Array.isArray(item)
      ? `[${item.map(serialize).join(',')}]`
      : `{${Object.keys(item).sort().map((key) => `${JSON.stringify(key)}:${serialize(item[key])}`).join(',')}}`;
    active.delete(item);
    return output;
  }
  return Buffer.from(serialize(value), 'utf8');
}


export function sha256Hex(value) {
  return crypto.createHash('sha256').update(Buffer.isBuffer(value) ? value : jcsCanonicalize(value)).digest('hex');
}


export function calculateTimingBounds(profile) {
  const nonnegative = [
    'boundedConsecutiveLosses', 'clockErrorMs', 'maxOneWayDelayMs',
    'maxProcessingMs', 'maxSecurityProcessingMs', 'certifiedEncodeMs',
    'maxReassemblyMs', 'certifiedVerifyMs', 'certifiedPersistMs', 'restartBoundMs',
  ];
  const positive = ['retryIntervalMs', 'fragmentPayloadBytes', 'proofWireBytes'];
  for (const name of nonnegative) {
    if (!Number.isInteger(profile[name]) || profile[name] < 0) throw new Error(`PROOF_TIMING_PROFILE_INVALID:${name}`);
  }
  for (const name of positive) {
    if (!Number.isInteger(profile[name]) || profile[name] <= 0) throw new Error(`PROOF_TIMING_PROFILE_INVALID:${name}`);
  }
  const fragments = Math.ceil(profile.proofWireBytes / profile.fragmentPayloadBytes);
  if ((profile.proofFragments ?? fragments) !== fragments) throw new Error('PROOF_FRAGMENT_COUNT_MISMATCH');
  const hop = profile.maxSecurityProcessingMs
    + profile.boundedConsecutiveLosses * profile.retryIntervalMs
    + profile.maxOneWayDelayMs + profile.maxProcessingMs + 2 * profile.clockErrorMs;
  const oneFragment = profile.boundedConsecutiveLosses * profile.retryIntervalMs
    + 2 * profile.maxOneWayDelayMs + 2 * profile.maxProcessingMs
    + profile.maxSecurityProcessingMs + 2 * profile.clockErrorMs;
  const proof = profile.certifiedEncodeMs + fragments * oneFragment
    + profile.maxReassemblyMs + profile.certifiedVerifyMs + profile.certifiedPersistMs;
  const normal = 7 * hop + proof;
  const coordinator = 11 * hop + profile.restartBoundMs + proof;
  const resource = 8 * hop + profile.restartBoundMs + 2 * proof;
  return {
    hopBoundMs: hop,
    quorumRoundBoundMs: 2 * hop,
    proofFragments: fragments,
    oneFragmentBoundMs: oneFragment,
    proofDeliveryBoundMs: proof,
    normalBoundMs: normal,
    coordinatorRecoveryBoundMs: coordinator,
    resourceRecoveryBoundMs: resource,
    certifiedDeadlineBoundMs: Math.max(normal, coordinator, resource),
    noQuorumRejectionBoundMs: 2 * hop,
  };
}


export function admitTiming(profile, deadlineMs) {
  const bounds = calculateTimingBounds(profile);
  const admitted = Number.isInteger(deadlineMs) && deadlineMs >= bounds.certifiedDeadlineBoundMs;
  return {
    protocol: '6G-RDINP', version: '0.4-draft',
    messageType: 'REPLICATED_RESOURCE_TIMING_ADMISSION',
    profileId: profile.profileId ?? 'UNSPECIFIED',
    profileDigest: sha256Hex(profile),
    admitted,
    decision: admitted ? 'ADMITTED' : 'REJECTED_TIME_BUDGET',
    deadlineMs,
    requiredDeadlineMs: bounds.certifiedDeadlineBoundMs,
    slackMs: deadlineMs - bounds.certifiedDeadlineBoundMs,
    prepareAllowed: admitted,
  };
}


function base64url(value) {
  return Buffer.from(value).toString('base64url');
}


export function deterministicEd25519KeyPair() {
  const seed = crypto.createHash('sha256').update('RDINP-Day50-independent-client-key').digest();
  const prefix = Buffer.from('302e020100300506032b657004220420', 'hex');
  const privateKey = crypto.createPrivateKey({key: Buffer.concat([prefix, seed]), format: 'der', type: 'pkcs8'});
  const publicKey = crypto.createPublicKey(privateKey);
  return {privateKey, publicKey};
}


export function signDetachedJws(message, scope, keyPair, nonce) {
  const unsigned = structuredClone(message);
  delete unsigned.signature;
  const header = {
    alg: 'Ed25519',
    crit: ['rdinp_canon', 'rdinp_nonce', 'rdinp_scope'],
    kid: 'day50-independent-client',
    rdinp_canon: 'JCS-RFC8785',
    rdinp_nonce: nonce,
    rdinp_scope: scope,
    typ: 'application/rdinp+jws',
  };
  const encodedHeader = base64url(jcsCanonicalize(header));
  const payload = jcsCanonicalize(unsigned);
  const signingInput = Buffer.from(`${encodedHeader}.${base64url(payload)}`, 'ascii');
  const signature = crypto.sign(null, signingInput, keyPair.privateKey);
  return {
    alg: 'Ed25519', canonicalization: 'JCS-RFC8785',
    format: 'JWS-COMPACT-DETACHED', kid: 'day50-independent-client',
    nonce, scope, value: `${encodedHeader}..${base64url(signature)}`,
  };
}


export function timingProfiles() {
  const profiles = [];
  let rank = 0;
  for (const losses of [0, 1, 2]) for (const retry of [4, 8])
    for (const delay of [2, 5]) for (const payload of [256, 512, 1024])
      for (const epsilon of [0, 1]) for (const restart of [20, 50]) {
        rank += 1;
        profiles.push({
          protocol: '6G-RDINP', version: '0.4-draft',
          messageType: 'REPLICATED_RESOURCE_TIMING_PROFILE',
          maxProcessingMs: 2, maxSecurityProcessingMs: 2,
          proofWireBytes: 3076, certifiedEncodeMs: 2,
          maxReassemblyMs: 3, certifiedVerifyMs: 2, certifiedPersistMs: 3,
          profileId: `D50-JS-P${String(rank).padStart(3, '0')}`,
          boundedConsecutiveLosses: losses, retryIntervalMs: retry,
          maxOneWayDelayMs: delay, fragmentPayloadBytes: payload,
          clockErrorMs: epsilon, restartBoundMs: restart,
          proofFragments: Math.ceil(3076 / payload),
        });
      }
  return profiles;
}
