export interface ReplicatedResourceTimingProfile {
  protocol: '6G-RDINP';
  version: '0.4-draft';
  messageType: 'REPLICATED_RESOURCE_TIMING_PROFILE';
  profileId: string;
  boundedConsecutiveLosses: number;
  retryIntervalMs: number;
  maxOneWayDelayMs: number;
  maxProcessingMs: number;
  maxSecurityProcessingMs: number;
  fragmentPayloadBytes: number;
  proofWireBytes: number;
  proofFragments: number;
  certifiedEncodeMs: number;
  maxReassemblyMs: number;
  certifiedVerifyMs: number;
  certifiedPersistMs: number;
  clockErrorMs: number;
  restartBoundMs: number;
}

export interface TimingBounds {
  hopBoundMs: number;
  quorumRoundBoundMs: number;
  proofFragments: number;
  oneFragmentBoundMs: number;
  proofDeliveryBoundMs: number;
  normalBoundMs: number;
  coordinatorRecoveryBoundMs: number;
  resourceRecoveryBoundMs: number;
  certifiedDeadlineBoundMs: number;
  noQuorumRejectionBoundMs: number;
}

export interface TimingAdmission {
  protocol: '6G-RDINP';
  version: '0.4-draft';
  messageType: 'REPLICATED_RESOURCE_TIMING_ADMISSION';
  profileId: string;
  profileDigest: string;
  admitted: boolean;
  decision: 'ADMITTED' | 'REJECTED_TIME_BUDGET';
  deadlineMs: number;
  requiredDeadlineMs: number;
  slackMs: number;
  prepareAllowed: boolean;
}

export interface DetachedJwsEnvelope {
  alg: 'Ed25519';
  canonicalization: 'JCS-RFC8785';
  format: 'JWS-COMPACT-DETACHED';
  kid: string;
  nonce: string;
  scope: string;
  value: string;
}

export function jcsCanonicalize(value: unknown): Buffer;
export function sha256Hex(value: unknown): string;
export function calculateTimingBounds(profile: ReplicatedResourceTimingProfile): TimingBounds;
export function admitTiming(profile: ReplicatedResourceTimingProfile, deadlineMs: number): TimingAdmission;
export function deterministicEd25519KeyPair(): {privateKey: unknown; publicKey: unknown};
export function signDetachedJws(message: object, scope: string, keyPair: object, nonce: string): DetachedJwsEnvelope;
export function timingProfiles(): ReplicatedResourceTimingProfile[];
