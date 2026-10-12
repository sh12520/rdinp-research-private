'use strict';

// Declared phase timing and finite supplied loss evaluation on the v1 archive.
// No Python, real transport, signature validation or qualification promotion.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const v2 = require('./local_evidence_bundle_node_v2');
const {canonicalize, parseUniqueIntegerJson} = require('./local_evidence_bundle_node_v1');
const semantics = require('./negotiation_semantics_node_v1');
const V2_SHA = '267f057e0840798b8c7f772ea0f6e0326b0fbb52d79fc7c5700d998a492c7610';
const SEMANTICS_SHA = '21cf36a8fe904fd03eb60d67e3bdb44bf65d43999dfa3d8b169f7119bbfcfec8';
const LIMIT = 16 * 1024 * 1024;
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const maxRun = bits => {
  let current = 0, max = 0;
  for (const dropped of bits) { assert(typeof dropped === 'boolean', 'loss observation not boolean');
    current = dropped ? current + 1 : 0; max = Math.max(max, current); }
  return max;
};

function auditHistory(bundle) {
  const decode = digest => parseUniqueIntegerJson(Buffer.from(bundle.wires[digest], 'base64'));
  const plan = decode(bundle.planWireSha256), trace = decode(bundle.traceWireSha256);
  const checked = semantics.auditTrace(plan, trace, bundle.planWireSha256);
  assert(checked.valid, 'plan/trace: ' + checked.errors.join('; '));
  const pairs = bundle.phases.map(p => [decode(p.selectedRequestWireSha256), decode(p.selectedResponseWireSha256)]);
  const first = pairs[0][0], decision = pairs[0][1].body;
  assert(first.sender.agentId !== first.recipient.agentId, 'one agent occupies both roles');
  const ids = new Set(), nonces = new Set(), phaseResults = [];
  const addIdentity = message => {
    for (const [set, value, label] of [[ids, message.messageId, 'messageId'], [nonces, message.signature.nonce, 'nonce']]) {
      assert(typeof value === 'string' && value.length > 0 && !set.has(value), 'cross-phase ' + label + ' reused'); set.add(value);
    }
  };
  bundle.phases.forEach((p, i) => {
    const policy = plan.phases[i], phaseTrace = trace.phases[i], [request, response] = pairs[i];
    const digestField = i < 2 ? 'decisionDigest' : 'receiptDigest';
    const resultKind = response.body.status === 'RESOURCE_OFFER' ? 'OFFER' :
      response.body.status === 'RESOURCE_REJECTED' ? 'REJECT' : 'COMMIT_RECEIPT';
    assert(phaseTrace.responseToAttempt === request.messageAttempt &&
      phaseTrace.responseDigest === response.body[digestField] && phaseTrace.resultKind === resultKind,
    'trace selected response/digest/result differs');
    assert(i < 2 || phaseTrace.boundDecisionDigest === request.body.decisionDigest, 'trace COMMIT digest differs from request');
    let previous = 0;
    const unique = new Map(), signatures = new Set();
    for (const send of p.requestSends) {
      const message = decode(send.wireSha256), attempt = message.messageAttempt;
      assert(attempt >= previous, 'egress attempt order regresses'); previous = attempt;
      if (unique.has(attempt)) continue; // v1 already requires byte-identical repeats.
      assert(typeof message.signature.value === 'string' && !signatures.has(message.signature.value), 'new attempt signature bytes reused');
      signatures.add(message.signature.value); unique.set(attempt, message); addIdentity(message);
    }
    addIdentity(response); // Selected response vs all phase request identities.
    const requestRun = maxRun(p.requestSends.map(send => send.dropped));
    const responseRun = maxRun(p.arrivals.map(arrival => arrival.responseDropped));
    // Each archive phase is already an exact negotiation/operation/phase stream
    // by v1's identity and delivered multiset checks. Do not concatenate phases
    // or count missing responses for dropped requests as response sends.
    assert(p.arrivals.length <= policy.maxAttempts, 'response actual-send budget exceeded');
    phaseResults.push({phaseId: policy.phaseId, negotiationId: request.negotiationId,
      operationId: request.operationId, phasePlanSha256: bundle.planWireSha256,
      requestActualSendCount: p.requestSends.length, responseActualSendCount: p.arrivals.length,
      distinctRequestAttempts: unique.size, additionalSameAttemptSends: p.requestSends.length - unique.size,
      requestMaxConsecutiveLoss: requestRun, responseMaxConsecutiveLoss: responseRun,
      requestBound: policy.requestLossBurstBound, responseBound: policy.responseLossBurstBound,
      requestBoundHeldInGivenTrace: requestRun <= policy.requestLossBurstBound,
      responseBoundHeldInGivenTrace: responseRun <= policy.responseLossBurstBound,
      observedLogicalDatagrams: p.requestSends.length + p.arrivals.length,
      withinRegistered2ABudget: p.requestSends.length + p.arrivals.length <= 2 * policy.maxAttempts});
  });
  for (const [initial, replay, family] of [[0, 1, 'INTENT'], ...(pairs.length === 4 ? [[2, 3, 'COMMIT']] : [])]) {
    for (const field of ['requestId', 'operationId', 'body'])
      assert(equal(pairs[initial][0][field], pairs[replay][0][field]), family + ' replay identity/body differs');
    assert(equal(pairs[initial][1].body, pairs[replay][1].body), family + ' authoritative replay differs');
  }
  if (trace.terminal === 'RESOURCE_REJECTED') assert(decision.status === 'RESOURCE_REJECTED', 'rejection differs from message terminal');
  else {
    assert(decision.status === 'RESOURCE_OFFER' && pairs.length === 4, 'commit lacks agreed offer');
    const commit = pairs[2][0], receipt = pairs[2][1].body;
    assert(commit.requestId !== first.requestId && commit.operationId !== first.operationId, 'COMMIT reuses INTENT operation/request identity');
    for (const field of ['reservationId', 'resourceEpoch', 'fencingToken', 'decisionDigest'])
      assert(equal(commit.body[field], decision[field]), 'COMMIT not bound to replay-confirmed offer');
    assert(receipt.status === 'RESOURCE_COMMITTED' && receipt.acceptedResourceEpoch === commit.body.resourceEpoch,
      'nonapplication or wrong epoch is not timely known commit');
    for (const field of ['reservationId', 'fencingToken', 'decisionDigest'])
      assert(equal(receipt[field], commit.body[field]), 'receipt differs from requested reservation');
  }
  return {terminal: trace.terminal, terminalAtMs: trace.terminalAtMs, phaseResults,
    requestLossBoundsHeldInGivenTrace: phaseResults.every(p => p.requestBoundHeldInGivenTrace),
    responseLossBoundsHeldInGivenTrace: phaseResults.every(p => p.responseBoundHeldInGivenTrace),
    observedLogicalDatagrams: phaseResults.reduce((n, p) => n + p.observedLogicalDatagrams, 0),
    registeredLogicalDatagramBudget: trace.terminal === 'RESOURCE_COMMITTED' ? plan.maxWireDatagrams : plan.rejectMaxWireDatagrams};
}

function auditBundle(raw, externalDigest = null) {
  const result = {...v2.auditBundle(raw, externalDigest),
    acceptanceScope: 'BUNDLE_RESOURCE_KNOWN_TERMINAL_DECLARED_TIMING_FINITE_LOSS_V3',
    protocolTimingReplayed: false, finiteLossBoundsReplayed: false,
    planArithmeticReplayed: false, knownTerminalTraceMessageBindingReplayed: false,
    deadlineIndependentlyVerified: false, captureProvenanceVerified: false,
    lossObservationProvenanceVerified: false,
    protocolTimingScope: 'DECLARED_SHARED_MONOTONIC_TRACE_CANDIDATE'};
  if (!result.valid) return result;
  result.valid = false;
  try {
    assert(sha(fs.readFileSync(path.join(__dirname, 'local_evidence_bundle_node_v2.js'))) === V2_SHA, 'unreviewed Node v2 dependency bytes');
    assert(sha(fs.readFileSync(path.join(__dirname, 'negotiation_semantics_node_v1.js'))) === SEMANTICS_SHA, 'unreviewed Node semantics dependency bytes');
    result.protocolSummary = auditHistory(parseUniqueIntegerJson(raw));
    result.planArithmeticReplayed = true; result.knownTerminalTraceMessageBindingReplayed = true;
    result.protocolTimingReplayed = true; result.finiteLossBoundsReplayed = true;
    result.valid = true;
  } catch (error) { result.errors.push(error.message); }
  return result;
}

if (require.main === module) {
  let size = 0, parts = [];
  process.stdin.on('data', chunk => { size += chunk.length; if (size <= LIMIT) parts.push(chunk); });
  process.stdin.on('end', () => {
    const result = auditBundle(size > LIMIT ? Buffer.alloc(LIMIT + 1) : Buffer.concat(parts), process.argv[2] || null);
    process.stdout.write(JSON.stringify(result) + '\n'); process.exitCode = result.valid ? 0 : 1;
  });
}
module.exports = {auditBundle};
