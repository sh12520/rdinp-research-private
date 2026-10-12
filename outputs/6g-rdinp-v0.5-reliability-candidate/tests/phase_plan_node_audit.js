#!/usr/bin/env node
'use strict';

// Independent candidate-only arithmetic/shape audit for a V0.5 phase plan.
// It never establishes runtime bounds, host qualification, or protocol approval.
const MAX_SAFE = Number.MAX_SAFE_INTEGER;
const ROOT_FIELDS = [
  'protocol', 'version', 'planId', 'status', 'timingDomain', 'phases',
  'rejectTerminalDeadlineMs', 'rejectMaxWireDatagrams',
  'terminalDeadlineMs', 'maxWireDatagrams', 'resourceLeaseMs',
  'resourceReleaseBudgetMs', 'resourceReleaseDeadlineMs',
  'resourceLeaseProofStatus', 'qualificationStatus',
];
const PHASE_FIELDS = [
  'phaseId', 'requestType', 'responseType', 'requestLossBurstBound',
  'responseLossBurstBound', 'maxAttempts', 'retryIntervalMs',
  'cleanExchangeBudgetMs', 'completionGuardMs', 'phaseDeadlineMs',
  'transitionBudgetMs',
];
const PHASES = [
  ['INTENT_INITIAL', 'INTENT_REQUEST', 'INTENT_DECISION'],
  ['INTENT_REPLAY', 'INTENT_REQUEST', 'INTENT_DECISION'],
  ['COMMIT_INITIAL', 'COMMIT_REQUEST', 'COMMIT_RECEIPT'],
  ['COMMIT_REPLAY', 'COMMIT_REQUEST', 'COMMIT_RECEIPT'],
];

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

// Parse the exact UTF-8 input while refusing duplicate object keys and all
// fractional/exponent JSON number spellings. JSON.parse alone silently keeps
// the last duplicate key and rounds integers above Number.MAX_SAFE_INTEGER.
function parseUniqueIntegerJson(raw) {
  const text = raw.toString('utf8');
  assert(Buffer.from(text, 'utf8').equals(raw), 'input is not valid UTF-8');
  let offset = 0;
  const ws = () => {
    while (offset < text.length && /[\u0009\u000a\u000d\u0020]/.test(text[offset])) offset += 1;
  };
  const string = () => {
    const start = offset;
    assert(text[offset] === '"', 'expected JSON string');
    offset += 1;
    while (offset < text.length) {
      const code = text.charCodeAt(offset);
      if (code === 0x22) {
        offset += 1;
        return JSON.parse(text.slice(start, offset));
      }
      if (code < 0x20) throw new Error('control character inside JSON string');
      if (code === 0x5c) {
        offset += 1;
        assert(offset < text.length, 'incomplete JSON string escape');
        if (text[offset] === 'u') {
          assert(/^[0-9a-fA-F]{4}$/.test(text.slice(offset + 1, offset + 5)),
            'invalid unicode escape');
          offset += 5;
        } else {
          assert('"\\/bfnrt'.includes(text[offset]), 'invalid JSON string escape');
          offset += 1;
        }
      } else {
        offset += 1;
      }
    }
    throw new Error('unterminated JSON string');
  };
  const value = () => {
    ws();
    const ch = text[offset];
    if (ch === '"') return string();
    if (ch === '{') {
      offset += 1;
      ws();
      const object = Object.create(null);
      const keys = new Set();
      if (text[offset] === '}') { offset += 1; return object; }
      while (true) {
        ws();
        const key = string();
        assert(!keys.has(key), 'duplicate JSON key: ' + key);
        keys.add(key);
        ws();
        assert(text[offset] === ':', 'expected colon after JSON key');
        offset += 1;
        object[key] = value();
        ws();
        if (text[offset] === '}') { offset += 1; return object; }
        assert(text[offset] === ',', 'expected comma between JSON object members');
        offset += 1;
      }
    }
    if (ch === '[') {
      offset += 1;
      ws();
      const array = [];
      if (text[offset] === ']') { offset += 1; return array; }
      while (true) {
        array.push(value());
        ws();
        if (text[offset] === ']') { offset += 1; return array; }
        assert(text[offset] === ',', 'expected comma between JSON array items');
        offset += 1;
      }
    }
    for (const [token, result] of [['true', true], ['false', false], ['null', null]]) {
      if (text.startsWith(token, offset)) { offset += token.length; return result; }
    }
    const integer = /^-?(?:0|[1-9][0-9]*)/.exec(text.slice(offset));
    if (integer) {
      offset += integer[0].length;
      if (text[offset] === '.' || text[offset] === 'e' || text[offset] === 'E') {
        throw new Error('non-integer number spelling is not permitted');
      }
      return Number(integer[0]);
    }
    throw new Error('invalid JSON or non-integer number spelling at character ' + offset);
  };
  const parsed = value();
  ws();
  assert(offset === text.length, 'trailing data or non-integer number spelling');
  return parsed;
}

function exactKeys(value, fields) {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false;
  const actual = Object.keys(value);
  return actual.length === fields.length && fields.every((field) =>
    Object.prototype.hasOwnProperty.call(value, field));
}

function safeInt(value, min, max = MAX_SAFE) {
  return typeof value === 'number' && Number.isSafeInteger(value) &&
    value >= min && value <= max;
}

function validatePlan(plan) {
  const errors = [];
  if (!exactKeys(plan, ROOT_FIELDS)) {
    return { errors: ['plan must use the exact closed candidate root fields'] };
  }
  const constants = {
    protocol: '6G-RDINP', version: '0.5-candidate', status: 'CANDIDATE',
    timingDomain: 'SHARED_MONOTONIC_CANDIDATE',
    resourceLeaseProofStatus: 'OPEN', qualificationStatus: 'SYNTHETIC_ONLY',
  };
  for (const [field, expected] of Object.entries(constants)) {
    if (plan[field] !== expected) errors.push(field + ' is not the unfrozen candidate value');
  }
  if (typeof plan.planId !== 'string' || Array.from(plan.planId).length < 1 ||
      Array.from(plan.planId).length > 128) errors.push('planId is invalid');
  if (!Array.isArray(plan.phases) || plan.phases.length !== 4) {
    return { errors: errors.concat(['phases must contain exactly four ordered exchanges']) };
  }

  let totalPhaseBudget = 0n;
  let totalAttempts = 0n;
  let rejectPhaseBudget = 0n;
  let rejectAttempts = 0n;
  const guards = [];
  for (let index = 0; index < PHASES.length; index += 1) {
    const phase = plan.phases[index];
    const prefix = `phases[${index}]`;
    if (!exactKeys(phase, PHASE_FIELDS)) {
      errors.push(prefix + ' must use exact closed phase fields');
      continue;
    }
    const identity = [phase.phaseId, phase.requestType, phase.responseType];
    if (identity.some((value, slot) => value !== PHASES[index][slot])) {
      errors.push(prefix + ' message family/order mismatch');
    }
    for (const field of ['requestLossBurstBound', 'responseLossBurstBound']) {
      if (!safeInt(phase[field], 0, 16)) errors.push(prefix + '.' + field + ' must be 0..16');
    }
    for (const field of ['maxAttempts', 'retryIntervalMs', 'cleanExchangeBudgetMs',
      'completionGuardMs', 'phaseDeadlineMs']) {
      if (!safeInt(phase[field], 1)) {
        errors.push(prefix + '.' + field + ' must be a positive integer <= ' + MAX_SAFE +
          ' (cross-runtime exact bound)');
      }
    }
    if (!safeInt(phase.transitionBudgetMs, 0)) {
      errors.push(prefix + '.transitionBudgetMs must be a nonnegative integer <= ' + MAX_SAFE +
        ' (cross-runtime exact bound)');
    }
    if (index === 3 && phase.transitionBudgetMs !== 0) {
      errors.push('final phase cannot declare a post-terminal transition');
    }
    if (errors.some((message) => message.startsWith(prefix + '.'))) continue;

    const expectedAttempts = BigInt(phase.requestLossBurstBound + 1) *
      BigInt(phase.responseLossBurstBound + 1);
    if (BigInt(phase.maxAttempts) !== expectedAttempts) {
      errors.push(prefix + ' maxAttempts must equal the two-direction bound');
    }
    const expectedGuard = BigInt(phase.maxAttempts - 1) * BigInt(phase.retryIntervalMs) +
      BigInt(phase.cleanExchangeBudgetMs);
    if (expectedGuard > BigInt(MAX_SAFE)) {
      errors.push(prefix + ' computed completionGuardMs exceeds the cross-runtime exact integer limit');
    } else if (phase.completionGuardMs !== Number(expectedGuard)) {
      errors.push(prefix + ' completionGuardMs arithmetic mismatch');
    }
    if (phase.phaseDeadlineMs <= Number(expectedGuard)) {
      errors.push(prefix + ' phaseDeadlineMs must be strictly later than completionGuardMs');
    }
    const phaseBudget = BigInt(phase.phaseDeadlineMs) + BigInt(phase.transitionBudgetMs);
    if (phaseBudget > BigInt(MAX_SAFE)) {
      errors.push(prefix + ' computed phase budget exceeds the cross-runtime exact integer limit');
    }
    totalPhaseBudget += phaseBudget;
    totalAttempts += BigInt(phase.maxAttempts);
    guards.push(Number(expectedGuard));
    if (index < 2) {
      rejectPhaseBudget += BigInt(phase.phaseDeadlineMs);
      rejectAttempts += BigInt(phase.maxAttempts);
      if (index === 0) rejectPhaseBudget += BigInt(phase.transitionBudgetMs);
    }
  }
  if (totalPhaseBudget > BigInt(MAX_SAFE)) {
    errors.push('computed total phase budget exceeds the cross-runtime exact integer limit');
  }
  if (rejectPhaseBudget > BigInt(MAX_SAFE)) {
    errors.push('computed rejection phase budget exceeds the cross-runtime exact integer limit');
  }
  for (const field of ['rejectTerminalDeadlineMs', 'rejectMaxWireDatagrams',
    'terminalDeadlineMs', 'maxWireDatagrams', 'resourceLeaseMs',
    'resourceReleaseBudgetMs', 'resourceReleaseDeadlineMs']) {
    if (!safeInt(plan[field], 1)) {
      errors.push(field + ' must be a positive integer <= ' + MAX_SAFE +
        ' (cross-runtime exact bound)');
    }
  }
  if (errors.length) return { errors };

  if (BigInt(plan.terminalDeadlineMs) <= totalPhaseBudget) {
    errors.push('terminalDeadlineMs must strictly exceed four phase deadlines plus transitions');
  }
  if (BigInt(plan.rejectTerminalDeadlineMs) <= rejectPhaseBudget) {
    errors.push('rejectTerminalDeadlineMs must strictly exceed two intent-phase deadlines plus transition');
  }
  if (plan.rejectTerminalDeadlineMs > plan.terminalDeadlineMs) {
    errors.push('rejectTerminalDeadlineMs cannot exceed the overall terminal deadline');
  }
  const expectedWire = 2n * totalAttempts;
  if (expectedWire > BigInt(MAX_SAFE)) errors.push('computed maxWireDatagrams exceeds the cross-runtime exact integer limit');
  else if (BigInt(plan.maxWireDatagrams) !== expectedWire) errors.push('maxWireDatagrams must equal 2*sum(maxAttempts)');
  const expectedRejectWire = 2n * rejectAttempts;
  if (expectedRejectWire > BigInt(MAX_SAFE)) errors.push('computed rejectMaxWireDatagrams exceeds the cross-runtime exact integer limit');
  else if (BigInt(plan.rejectMaxWireDatagrams) !== expectedRejectWire) {
    errors.push('rejectMaxWireDatagrams must equal 2*sum(intent maxAttempts)');
  }
  if (plan.resourceLeaseMs <= plan.terminalDeadlineMs) {
    errors.push('resourceLeaseMs must strictly exceed the client terminal deadline in this shared-clock candidate');
  }
  const releaseDeadline = BigInt(plan.resourceLeaseMs) + BigInt(plan.resourceReleaseBudgetMs);
  if (releaseDeadline > BigInt(MAX_SAFE)) {
    errors.push('computed resourceReleaseDeadlineMs exceeds the cross-runtime exact integer limit');
  } else if (BigInt(plan.resourceReleaseDeadlineMs) !== releaseDeadline) {
    errors.push('resourceReleaseDeadlineMs must equal lease plus release budget');
  }
  if (errors.length) return { errors };

  const rejectGuard = BigInt(guards[0]) + BigInt(plan.phases[0].transitionBudgetMs) + BigInt(guards[1]);
  const commitGuard = guards.reduce((sum, guard) => sum + BigInt(guard), 0n) +
    plan.phases.slice(0, 3).reduce((sum, phase) => sum + BigInt(phase.transitionBudgetMs), 0n);
  return {
    errors,
    summary: {
      attemptsPerPhase: plan.phases.map((phase) => phase.maxAttempts),
      completionGuardsMs: guards,
      commitResponseGuardMs: Number(commitGuard),
      rejectPhaseBudgetMs: Number(rejectPhaseBudget),
      rejectResponseGuardMs: Number(rejectGuard),
      totalPhaseBudgetMs: Number(totalPhaseBudget),
      expectedMaxWireDatagrams: Number(expectedWire),
      expectedRejectMaxWireDatagrams: Number(expectedRejectWire),
      expectedResourceReleaseDeadlineMs: Number(releaseDeadline),
    },
  };
}

function main() {
  const chunks = [];
  process.stdin.on('data', (chunk) => chunks.push(chunk));
  process.stdin.on('end', () => {
    let result;
    try {
      const raw = Buffer.concat(chunks);
      const plan = parseUniqueIntegerJson(raw);
      result = validatePlan(plan);
    } catch (error) {
      result = { errors: [String(error.message || error)] };
    }
    const valid = result.errors.length === 0;
    process.stdout.write(JSON.stringify({
      valid,
      errors: result.errors,
      summary: valid ? result.summary : null,
      resourceLeaseProven: false,
      hostQualified: false,
      fullProtocolQualified: false,
    }) + '\n');
    if (!valid) process.exitCode = 1;
  });
}

if (require.main === module) main();
module.exports = { MAX_SAFE, parseUniqueIntegerJson, validatePlan };
