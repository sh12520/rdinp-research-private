'use strict';

// Independent candidate arithmetic/declared-clock semantics. No Python,
// transport observation, signature verification or owner choice is implied.
const {canonicalize} = require('./local_evidence_bundle_node_v1');
const MAX = BigInt(Number.MAX_SAFE_INTEGER);
const PHASES = ['INTENT_INITIAL', 'INTENT_REPLAY', 'COMMIT_INITIAL', 'COMMIT_REPLAY'];
const PLAN_FIELDS = ['protocol', 'version', 'planId', 'status', 'timingDomain', 'phases',
  'rejectTerminalDeadlineMs', 'rejectMaxWireDatagrams', 'terminalDeadlineMs', 'maxWireDatagrams',
  'resourceLeaseMs', 'resourceReleaseBudgetMs', 'resourceReleaseDeadlineMs',
  'resourceLeaseProofStatus', 'qualificationStatus'];
const POLICY_FIELDS = ['phaseId', 'requestType', 'responseType', 'requestLossBurstBound',
  'responseLossBurstBound', 'maxAttempts', 'retryIntervalMs', 'cleanExchangeBudgetMs',
  'completionGuardMs', 'phaseDeadlineMs', 'transitionBudgetMs'];
const TRACE_FIELDS = ['protocol', 'version', 'traceId', 'traceStatus', 'planId', 'sourcePlanSha256',
  'terminal', 'terminalAtMs', 'phases', 'resourceEffects', 'signatureEvidenceValidated', 'hostEvidenceQualified'];
const TRACE_PHASE_FIELDS = ['phaseId', 'startMs', 'completedAtMs', 'requestAttemptsSent',
  'responseToAttempt', 'responseDigest', 'resultKind', 'boundDecisionDigest'];
const EFFECT_FIELDS = ['reserveCount', 'rejectCount', 'commitCount', 'releaseCount', 'disposition'];
const integer = (value, min = 0, max = Number.MAX_SAFE_INTEGER) => Number.isSafeInteger(value) && value >= min && value <= max;
const text = value => typeof value === 'string' && [...value].length >= 1 && [...value].length <= 128;
const digest = value => typeof value === 'string' && /^[0-9a-f]{64}$/u.test(value);
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));
const closed = (value, fields) => value !== null && typeof value === 'object' && !Array.isArray(value) &&
  equal(Object.keys(value).sort(), [...fields].sort());
const assert = (ok, message) => { if (!ok) throw new Error(message); };
function safe(value, label) { assert(value >= 0n && value <= MAX, label + ' exceeds exact integer range'); return Number(value); }

function checkPlan(plan) {
  assert(closed(plan, PLAN_FIELDS), 'plan closed root fields');
  for (const [field, value] of Object.entries({protocol: '6G-RDINP', version: '0.5-candidate',
    status: 'CANDIDATE', timingDomain: 'SHARED_MONOTONIC_CANDIDATE',
    resourceLeaseProofStatus: 'OPEN', qualificationStatus: 'SYNTHETIC_ONLY'}))
    assert(plan[field] === value, 'plan unfrozen constant: ' + field);
  assert(text(plan.planId), 'planId invalid');
  assert(Array.isArray(plan.phases) && plan.phases.length === 4, 'exactly four plan phases');
  let total = 0n, reject = 0n, attempts = 0n, rejectAttempts = 0n;
  plan.phases.forEach((p, i) => {
    assert(closed(p, POLICY_FIELDS), 'policy closed fields');
    assert(p.phaseId === PHASES[i] && p.requestType === (i < 2 ? 'INTENT_REQUEST' : 'COMMIT_REQUEST') &&
      p.responseType === (i < 2 ? 'INTENT_DECISION' : 'COMMIT_RECEIPT'), 'policy phase family/order');
    for (const field of ['requestLossBurstBound', 'responseLossBurstBound']) assert(integer(p[field], 0, 16), field + ' invalid');
    for (const field of ['maxAttempts', 'retryIntervalMs', 'cleanExchangeBudgetMs', 'completionGuardMs', 'phaseDeadlineMs'])
      assert(integer(p[field], 1), field + ' invalid');
    assert(integer(p.transitionBudgetMs), 'transition budget invalid');
    assert(i !== 3 || p.transitionBudgetMs === 0, 'final phase post-terminal transition');
    const required = BigInt(p.requestLossBurstBound + 1) * BigInt(p.responseLossBurstBound + 1);
    assert(BigInt(p.maxAttempts) === required, 'two-direction attempt formula differs');
    const guard = safe((required - 1n) * BigInt(p.retryIntervalMs) + BigInt(p.cleanExchangeBudgetMs), 'completion guard');
    assert(p.completionGuardMs === guard && p.phaseDeadlineMs > guard, 'completion guard/strict phase deadline differs');
    const budget = BigInt(p.phaseDeadlineMs) + BigInt(p.transitionBudgetMs);
    safe(budget, 'phase budget'); total += budget; attempts += required;
    if (i < 2) { reject += BigInt(p.phaseDeadlineMs); rejectAttempts += required; }
    if (i === 0) reject += BigInt(p.transitionBudgetMs);
  });
  safe(total, 'total phase budget'); safe(reject, 'reject phase budget');
  for (const field of ['rejectTerminalDeadlineMs', 'rejectMaxWireDatagrams', 'terminalDeadlineMs',
    'maxWireDatagrams', 'resourceLeaseMs', 'resourceReleaseBudgetMs', 'resourceReleaseDeadlineMs'])
    assert(integer(plan[field], 1), field + ' invalid');
  assert(BigInt(plan.terminalDeadlineMs) > total && BigInt(plan.rejectTerminalDeadlineMs) > reject &&
    plan.rejectTerminalDeadlineMs <= plan.terminalDeadlineMs, 'terminal/reject budget differs');
  assert(plan.maxWireDatagrams === safe(2n * attempts, 'datagram budget') &&
    plan.rejectMaxWireDatagrams === safe(2n * rejectAttempts, 'reject datagram budget'), '2A datagram formula differs');
  assert(plan.resourceLeaseMs > plan.terminalDeadlineMs, 'shared-clock lease does not outlive terminal');
  assert(plan.resourceReleaseDeadlineMs === safe(BigInt(plan.resourceLeaseMs) + BigInt(plan.resourceReleaseBudgetMs),
    'release deadline'), 'lease release deadline differs');
}

function auditPlan(plan) {
  try { checkPlan(plan); return {valid: true, errors: []}; }
  catch (error) { return {valid: false, errors: [error.message]}; }
}

function checkTrace(plan, trace, planSha) {
  checkPlan(plan);
  assert(closed(trace, TRACE_FIELDS), 'trace closed root fields');
  for (const [field, value] of Object.entries({protocol: '6G-RDINP', version: '0.5-candidate',
    traceStatus: 'SYNTHETIC_REFERENCE_ONLY', signatureEvidenceValidated: false, hostEvidenceQualified: false}))
    assert(trace[field] === value, 'trace synthetic constant: ' + field);
  assert(digest(planSha) && text(trace.traceId) && trace.planId === plan.planId && trace.sourcePlanSha256 === planSha, 'trace plan identity differs');
  assert(['RESOURCE_COMMITTED', 'RESOURCE_REJECTED', 'ASSUMPTION_BOUND_EXCEEDED', 'RECOVERY_REQUIRED'].includes(trace.terminal), 'trace terminal unsupported');
  assert(integer(trace.terminalAtMs) && trace.terminalAtMs <= plan.terminalDeadlineMs, 'trace terminal timestamp invalid');
  assert(Array.isArray(trace.phases) && trace.phases.length >= 1 && trace.phases.length <= 4, 'trace phase prefix invalid');
  const deadlines = [];
  trace.phases.forEach((p, i) => {
    const policy = plan.phases[i];
    assert(closed(p, TRACE_PHASE_FIELDS) && p.phaseId === PHASES[i], 'trace phase fields/order');
    assert(integer(p.startMs) && (i !== 0 || p.startMs === 0), 'trace phase start invalid');
    const end = safe(BigInt(p.startMs) + BigInt(policy.phaseDeadlineMs), 'derived phase deadline'); deadlines.push(end);
    if (i > 0) {
      const before = trace.phases[i - 1];
      assert(integer(before.completedAtMs), 'phase follows incomplete phase');
      const transitionEnd = safe(BigInt(before.completedAtMs) + BigInt(plan.phases[i - 1].transitionBudgetMs), 'derived transition deadline');
      assert(before.completedAtMs <= p.startMs && p.startMs <= transitionEnd, 'phase outside prior transition budget');
    }
    assert(integer(p.requestAttemptsSent, 1, policy.maxAttempts), 'trace phase attempts invalid');
    const lastSend = safe(BigInt(p.startMs) + BigInt(p.requestAttemptsSent - 1) * BigInt(policy.retryIntervalMs), 'derived last send');
    assert(i < 2 ? p.boundDecisionDigest === null : digest(p.boundDecisionDigest), 'trace commit digest binding invalid');
    if (p.completedAtMs === null) {
      assert(i === trace.phases.length - 1 && p.responseToAttempt === null && p.responseDigest === null && p.resultKind === null,
        'incomplete phase claims response or following phase');
    } else {
      assert(integer(p.completedAtMs) && p.startMs <= p.completedAtMs && p.completedAtMs < end &&
        p.completedAtMs >= lastSend, 'completion outside strict deadline or precedes last send');
      assert(integer(p.responseToAttempt, 1, p.requestAttemptsSent) && digest(p.responseDigest), 'trace response binding invalid');
      assert((i < 2 ? ['OFFER', 'REJECT'] : ['COMMIT_RECEIPT']).includes(p.resultKind), 'trace result family invalid');
    }
  });
  const effects = trace.resourceEffects;
  assert(closed(effects, EFFECT_FIELDS), 'trace effect fields invalid');
  for (const field of EFFECT_FIELDS.filter(field => field !== 'disposition')) assert(integer(effects[field], 0, 1), 'effect count invalid');
  assert(['AVAILABLE', 'REVOKE_PENDING', 'REJECTED', 'CONFIRMED', 'EXPIRED', 'UNKNOWN'].includes(effects.disposition), 'effect disposition invalid');
  assert(!(effects.rejectCount && (effects.reserveCount || effects.commitCount || effects.releaseCount)) &&
    !(effects.commitCount && effects.releaseCount) && (!(effects.commitCount || effects.releaseCount) || effects.reserveCount), 'contradictory resource effects');
  const phases = trace.phases, n = phases.length, last = phases[n - 1], terminalAt = trace.terminalAtMs;
  if (n > 2) {
    assert(phases[0].resultKind === 'OFFER' && phases[1].resultKind === 'OFFER' &&
      phases[0].responseDigest === phases[1].responseDigest, 'commit lacks replay-confirmed offer');
    for (const p of phases.slice(2)) assert(p.boundDecisionDigest === phases[0].responseDigest, 'COMMIT trace offer digest differs');
  }
  assert(terminalAt >= (last.completedAtMs === null ? last.startMs : last.completedAtMs), 'terminal precedes last phase');
  if (last.completedAtMs === null) assert(terminalAt >= safe(BigInt(last.startMs) +
    BigInt(last.requestAttemptsSent - 1) * BigInt(plan.phases[n - 1].retryIntervalMs), 'terminal last send'), 'terminal precedes last send');
  if (trace.terminal === 'RESOURCE_COMMITTED' || trace.terminal === 'RESOURCE_REJECTED') {
    const committed = trace.terminal === 'RESOURCE_COMMITTED';
    assert(n === (committed ? 4 : 2) && phases.every(p => p.completedAtMs !== null), 'known terminal phase cardinality/completion');
    const expected = committed ? 'OFFER' : 'REJECT';
    assert(phases[0].resultKind === expected && phases[1].resultKind === expected &&
      phases[0].responseDigest === phases[1].responseDigest, 'known terminal decision replay differs');
    if (committed) assert(phases[2].responseDigest === phases[3].responseDigest, 'commit receipt replay differs');
    assert(terminalAt < (committed ? plan.terminalDeadlineMs : plan.rejectTerminalDeadlineMs), 'known terminal not strictly before deadline');
    assert(equal(effects, {reserveCount: committed ? 1 : 0, rejectCount: committed ? 0 : 1,
      commitCount: committed ? 1 : 0, releaseCount: 0, disposition: committed ? 'CONFIRMED' : 'REJECTED'}), 'known terminal effects differ');
  } else if (trace.terminal === 'ASSUMPTION_BOUND_EXCEEDED') {
    assert(n <= 2 && last.completedAtMs === null && terminalAt >= deadlines[n - 1] &&
      terminalAt <= plan.rejectTerminalDeadlineMs, 'assumption timeout branch/deadline differs');
    assert(effects.commitCount === 0 && effects.disposition === 'UNKNOWN' && effects.reserveCount + effects.rejectCount <= 1,
      'assumption timeout claims known resource decision');
  } else {
    const conflict = n === 2 && phases.every(p => p.completedAtMs !== null) &&
      (phases[0].resultKind !== phases[1].resultKind || phases[0].responseDigest !== phases[1].responseDigest);
    if (conflict) assert(terminalAt <= plan.rejectTerminalDeadlineMs && effects.disposition === 'UNKNOWN' &&
      effects.commitCount === 0 && effects.releaseCount === 0 && effects.reserveCount + effects.rejectCount <= 1,
      'intent conflict recovery effects/deadline differ');
    else assert(n >= 3 && phases[0].resultKind === 'OFFER' && phases[1].resultKind === 'OFFER' &&
      !(n === 4 && phases.every(p => p.completedAtMs !== null) && phases[2].responseDigest === phases[3].responseDigest) &&
      effects.disposition === 'UNKNOWN' && effects.rejectCount === 0 && effects.reserveCount === 1,
      'commit recovery branch/effects differ');
  }
}

function auditTrace(plan, trace, planSha) {
  try { checkTrace(plan, trace, planSha); return {valid: true, errors: [], declaredTimingConsistent: true,
    deadlineIndependentlyVerified: false, fullProtocolQualified: false}; }
  catch (error) { return {valid: false, errors: [error.message], declaredTimingConsistent: false,
    deadlineIndependentlyVerified: false, fullProtocolQualified: false}; }
}

module.exports = {auditPlan, auditTrace};
