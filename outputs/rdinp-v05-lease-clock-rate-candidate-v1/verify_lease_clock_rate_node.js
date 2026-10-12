#!/usr/bin/env node
'use strict';

// Independent arithmetic parity check; not a Draft 2020-12 schema validator.
const crypto = require('node:crypto');
const { parseUniqueIntegerJson, validatePlan } = require(
  '../6g-rdinp-v0.5-reliability-candidate/tests/phase_plan_node_audit.js');

const FIELDS = ['$schema', 'recordVersion', 'recordStatus', 'sourcePhasePlanSha256',
  'clientClockSlowPpm', 'serverClockFastPpm', 'clockRateBoundsProven',
  'approved', 'qualificationStatus'];
const SCALE = 1000000n;
function assert(ok, message) { if (!ok) throw new Error(message); }
function object(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
function exactKeys(value, fields) {
  return object(value) && Object.keys(value).length === fields.length &&
    fields.every(key => Object.hasOwn(value, key));
}
function decoded(payload, name) {
  const value = payload[name + 'Base64'];
  assert(typeof value === 'string', name + 'Base64 required');
  const raw = Buffer.from(value, 'base64');
  assert(raw.toString('base64') === value, name + 'Base64 non-canonical');
  return raw;
}
function audit(payload) {
  assert(exactKeys(payload, ['planBase64', 'contractBase64']), 'exact payload fields required');
  const planRaw = decoded(payload, 'plan');
  const contractRaw = decoded(payload, 'contract');
  const plan = parseUniqueIntegerJson(planRaw);
  const contract = parseUniqueIntegerJson(contractRaw);
  const planErrors = validatePlan(plan).errors;
  assert(planErrors.length === 0, 'phase plan arithmetic invalid: ' + planErrors.join('; '));
  assert(exactKeys(contract, FIELDS), 'exact contract fields required');
  const constants = {
    '$schema': 'https://json-schema.org/draft/2020-12/schema',
    recordVersion: 'rdinp-v05-lease-clock-rate-candidate-v1',
    recordStatus: 'CANDIDATE', clockRateBoundsProven: false,
    approved: false, qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',
  };
  for (const [key, expected] of Object.entries(constants)) {
    assert(contract[key] === expected, key + ' candidate value mismatch');
  }
  assert(typeof contract.sourcePhasePlanSha256 === 'string' &&
    /^[0-9a-f]{64}$/.test(contract.sourcePhasePlanSha256), 'source plan SHA invalid');
  assert(contract.sourcePhasePlanSha256 === crypto.createHash('sha256').update(planRaw).digest('hex'),
    'contract does not pin exact phase plan bytes');
  for (const key of ['clientClockSlowPpm', 'serverClockFastPpm']) {
    assert(Number.isSafeInteger(contract[key]) && contract[key] >= 0 &&
      contract[key] <= 999999, key + ' must be an integer in 0..999999');
  }
  const left = BigInt(plan.resourceLeaseMs) * (SCALE - BigInt(contract.clientClockSlowPpm));
  const right = BigInt(plan.terminalDeadlineMs) * (SCALE + BigInt(contract.serverClockFastPpm));
  return { arithmeticallySufficient: left > right, errors: [],
    strictInequalityLeft: left.toString(), strictInequalityRight: right.toString(),
    sourcePlanArithmeticValidated: true, sourcePlanSchemaValidated: false,
    contractShapeValidated: true, contractSchemaValidated: false,
    causalAnchorVerified: false, clockRateBoundsProven: false,
    crossHostTimingDomainQualified: false, leaseEffectTimingVerified: false,
    hostQualified: false, fullProtocolQualified: false,
    qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED' };
}

const chunks = [];
process.stdin.on('data', chunk => chunks.push(chunk));
process.stdin.on('end', () => {
  let result;
  try { result = audit(parseUniqueIntegerJson(Buffer.concat(chunks))); }
  catch (error) {
    result = { arithmeticallySufficient: false, errors: [String(error.message || error)],
      sourcePlanSchemaValidated: false, contractSchemaValidated: false,
      causalAnchorVerified: false, clockRateBoundsProven: false,
      crossHostTimingDomainQualified: false, leaseEffectTimingVerified: false,
      hostQualified: false, fullProtocolQualified: false,
      qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED' };
    process.exitCode = 1;
  }
  process.stdout.write(JSON.stringify(result) + '\n');
});
