#!/usr/bin/env node
'use strict';

// Independent candidate-only verifier for exact D7 schedule -> registry ->
// plan -> evaluation identity projection. This is not a production gate.
const crypto = require('node:crypto');

const IDENTITY = ['claimId', 'operationClassId', 'runtimeStratumId',
  'faultStratumId', 'claimMetric', 'independentBlockId'];
const METRIC_MAP = {
  JOINT_D_RMAX: 'JOINT_D_AND_RMAX',
  D: 'RETRY_DISPATCH_LAG',
  RMAX: 'SUCCESSFUL_RESPONSE_LATENCY',
};

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function parseUniqueJson(raw, label) {
  const text = raw.toString('utf8');
  assert(Buffer.from(text, 'utf8').equals(raw), label + ' is not valid UTF-8');
  let offset = 0;
  const whitespace = () => {
    while (offset < text.length && /[\u0009\u000a\u000d\u0020]/.test(text[offset])) offset += 1;
  };
  const parseString = () => {
    const start = offset;
    assert(text[offset] === '"', label + ' expected JSON string');
    offset += 1;
    while (offset < text.length) {
      const code = text.charCodeAt(offset);
      if (code === 0x22) {
        offset += 1;
        return JSON.parse(text.slice(start, offset));
      }
      if (code < 0x20) throw new Error(label + ' contains a control character in a string');
      if (code === 0x5c) {
        offset += 1;
        assert(offset < text.length, label + ' has an incomplete escape');
        if (text[offset] === 'u') {
          const hex = text.slice(offset + 1, offset + 5);
          assert(/^[0-9a-fA-F]{4}$/.test(hex), label + ' has an invalid unicode escape');
          offset += 5;
        } else {
          assert('"\\/bfnrt'.includes(text[offset]), label + ' has an invalid escape');
          offset += 1;
        }
      } else {
        offset += 1;
      }
    }
    throw new Error(label + ' has an unterminated string');
  };
  const parseValue = () => {
    whitespace();
    const current = text[offset];
    if (current === '"') return parseString();
    if (current === '{') {
      offset += 1;
      whitespace();
      const value = Object.create(null);
      const keys = new Set();
      if (text[offset] === '}') { offset += 1; return value; }
      while (true) {
        whitespace();
        const key = parseString();
        assert(!keys.has(key), label + ' has duplicate JSON key: ' + key);
        keys.add(key);
        whitespace();
        assert(text[offset] === ':', label + ' expected colon');
        offset += 1;
        value[key] = parseValue();
        whitespace();
        if (text[offset] === '}') { offset += 1; return value; }
        assert(text[offset] === ',', label + ' expected object comma');
        offset += 1;
      }
    }
    if (current === '[') {
      offset += 1;
      whitespace();
      const value = [];
      if (text[offset] === ']') { offset += 1; return value; }
      while (true) {
        value.push(parseValue());
        whitespace();
        if (text[offset] === ']') { offset += 1; return value; }
        assert(text[offset] === ',', label + ' expected array comma');
        offset += 1;
      }
    }
    for (const [token, value] of [['true', true], ['false', false], ['null', null]]) {
      if (text.startsWith(token, offset)) { offset += token.length; return value; }
    }
    const number = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/.exec(text.slice(offset));
    if (number) {
      offset += number[0].length;
      return JSON.parse(number[0]);
    }
    throw new Error(label + ' contains invalid JSON at byte/character ' + offset);
  };
  const value = parseValue();
  whitespace();
  assert(offset === text.length, label + ' has trailing data');
  return value;
}

function decodeBase64(payload, name, optional = false) {
  if (optional && payload === undefined) return null;
  assert(typeof payload === 'string', name + 'Base64 must be a string');
  const raw = Buffer.from(payload, 'base64');
  assert(raw.toString('base64') === payload, name + 'Base64 is not canonical');
  return raw;
}

function sha256(raw) {
  return crypto.createHash('sha256').update(raw).digest('hex');
}

function isObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function identityTuple(value, label) {
  assert(isObject(value), label + ' must be an object');
  return IDENTITY.map(field => {
    assert(typeof value[field] === 'string', label + '.' + field + ' must be a string');
    return value[field];
  });
}

function multiset(rows, label) {
  assert(Array.isArray(rows), label + ' must be an array');
  const counts = new Map();
  for (const row of rows) {
    const key = JSON.stringify(identityTuple(row, label + ' row'));
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  return counts;
}

function equalMultisets(left, right) {
  if (left.size !== right.size) return false;
  for (const [key, count] of left) if (right.get(key) !== count) return false;
  return true;
}

function uniqueById(rows, idField, label) {
  assert(Array.isArray(rows) && rows.length > 0, label + ' must be a non-empty array');
  const result = new Map();
  for (const row of rows) {
    assert(isObject(row) && typeof row[idField] === 'string', label + ' has invalid ' + idField);
    assert(!result.has(row[idField]), label + ' has duplicate ' + idField + ': ' + row[idField]);
    result.set(row[idField], row);
  }
  return result;
}

function verify(payload) {
  const raw = {
    schedule: decodeBase64(payload.scheduleBase64, 'schedule'),
    registry: decodeBase64(payload.registryBase64, 'registry'),
    plan: decodeBase64(payload.planBase64, 'plan'),
    evaluation: decodeBase64(payload.evaluationBase64, 'evaluation'),
    preregistration: decodeBase64(payload.preregistrationBase64, 'preregistration', true),
  };
  const schedule = parseUniqueJson(raw.schedule, 'schedule');
  const registry = parseUniqueJson(raw.registry, 'registry');
  const plan = parseUniqueJson(raw.plan, 'plan');
  const evaluation = parseUniqueJson(raw.evaluation, 'evaluation');
  assert(isObject(schedule) && isObject(registry) && isObject(plan) && isObject(evaluation),
    'all chain documents must have object roots');
  assert(schedule.recordVersion === 'rdinp-v3b0-statistical-claim-schedule-v1',
    'unsupported D7 schedule version');
  assert(registry.registryVersion === 'rdinp-v3b0-registered-claim-registry-v2-candidate' &&
    registry.registryStatus === 'CANDIDATE' && registry.approved === false &&
    registry.formalHostRunAllowed === false, 'registry must remain an unapproved candidate');
  assert(registry.sourceD7ScheduleSha256 === sha256(raw.schedule),
    'registry does not pin exact schedule bytes');
  assert(plan.planVersion === 'rdinp-v3b0-d7-fault-identity-plan-v2-candidate' &&
    plan.planStatus === 'CANDIDATE' && plan.approved === false,
    'plan must remain an unapproved candidate');
  assert(plan.sourceRegistrySha256 === sha256(raw.registry),
    'plan does not pin exact registry bytes');
  assert(evaluation.evaluationVersion === 'rdinp-v3b0-d7-fault-identity-evaluation-v2-candidate' &&
    evaluation.evaluationStatus === 'SYNTHETIC_ONLY' && evaluation.qualified === false,
    'evaluation must remain synthetic and unqualified');
  assert(evaluation.sourcePlanSha256 === sha256(raw.plan),
    'evaluation does not pin exact plan bytes');

  const strata = uniqueById(schedule.strata, 'stratumId', 'schedule strata');
  const stratumPairs = new Set();
  for (const [stratumId, stratum] of strata) {
    assert(typeof stratum.runtimeStratumId === 'string' && stratum.runtimeStratumId.length > 0 &&
      typeof stratum.faultStratumId === 'string' && stratum.faultStratumId.length > 0,
    'invalid runtime/fault stratum identity: ' + stratumId);
    const pair = JSON.stringify([stratum.runtimeStratumId, stratum.faultStratumId]);
    assert(!stratumPairs.has(pair),
      'duplicate runtime/fault stratum identity: ' +
      stratum.runtimeStratumId + '/' + stratum.faultStratumId);
    stratumPairs.add(pair);
  }
  const scheduleClaims = uniqueById(schedule.claims, 'claimId', 'schedule claims');
  const registryClaims = uniqueById(registry.claims, 'claimId', 'registry claims');
  assert(scheduleClaims.size === registryClaims.size &&
    [...scheduleClaims.keys()].every(id => registryClaims.has(id)),
  'schedule and registry claim ID sets differ');

  const expectedRows = [];
  for (const [claimId, source] of scheduleClaims) {
    const target = registryClaims.get(claimId);
    const stratum = strata.get(source.stratumId);
    assert(stratum, 'claim has unknown stratumId: ' + claimId);
    assert(target.operationClassId === source.operationClassId,
      'claim ' + claimId + ' operationClassId mismatch');
    assert(target.runtimeStratumId === stratum.runtimeStratumId,
      'claim ' + claimId + ' runtimeStratumId mismatch');
    assert(target.faultStratumId === stratum.faultStratumId,
      'claim ' + claimId + ' faultStratumId mismatch');
    assert(target.claimMetric === METRIC_MAP[source.metric],
      'claim ' + claimId + ' claimMetric mismatch');
    assert(Array.isArray(target.independentBlockIds) && target.independentBlockIds.length > 0,
      'claim ' + claimId + ' must declare at least one independent block ID');
    const blocks = new Set();
    for (const blockId of target.independentBlockIds) {
      assert(typeof blockId === 'string' && blockId.length > 0,
        'claim ' + claimId + ' has invalid independentBlockId');
      assert(!blocks.has(blockId), 'claim ' + claimId + ' has duplicate independentBlockId');
      blocks.add(blockId);
      expectedRows.push({
        claimId,
        operationClassId: target.operationClassId,
        runtimeStratumId: target.runtimeStratumId,
        faultStratumId: target.faultStratumId,
        claimMetric: target.claimMetric,
        independentBlockId: blockId,
      });
    }
  }
  const expected = multiset(expectedRows, 'expanded registry identity');
  const planned = multiset(plan.keys, 'plan identity');
  const observed = multiset(evaluation.entries, 'evaluation identity');
  assert(equalMultisets(expected, planned), 'registry-to-plan full identity multiset mismatch');
  assert(equalMultisets(planned, observed), 'plan-to-evaluation full identity multiset mismatch');

  let preregistrationSha256 = null;
  let sourceBytesCompatible = false;
  if (raw.preregistration !== null) {
    preregistrationSha256 = sha256(raw.preregistration);
    sourceBytesCompatible = registry.sourcePreregistrationSha256 === preregistrationSha256;
  }
  return {
    scheduleSha256: sha256(raw.schedule),
    registrySha256: sha256(raw.registry),
    planSha256: sha256(raw.plan),
    evaluationSha256: sha256(raw.evaluation),
    preregistrationSha256,
    expectedKeys: expectedRows.length,
    plannedKeys: plan.keys.length,
    observedKeys: evaluation.entries.length,
    identityCompatible: true,
    sourceBytesCompatible,
    freezeReady: false,
    hostQualified: false,
    qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',
    errors: sourceBytesCompatible || raw.preregistration === null
      ? [] : ['registry does not pin exact preregistration bytes'],
  };
}

let exitCode = 0;
let result;
const chunks = [];
process.stdin.on('data', chunk => chunks.push(chunk));
process.stdin.on('end', () => {
  try {
    const payload = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    result = verify(payload);
    if (payload.preregistrationBase64 !== undefined && !result.sourceBytesCompatible) exitCode = 1;
  } catch (error) {
    result = { identityCompatible: false, sourceBytesCompatible: false,
      freezeReady: false, hostQualified: false,
      qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',
      errors: [String(error.message || error)] };
    exitCode = 1;
  }
  process.stdout.write(JSON.stringify(result) + '\n');
  process.exitCode = exitCode;
});
