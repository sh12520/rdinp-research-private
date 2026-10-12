#!/usr/bin/env node
'use strict';

// Independent Node.js check of the candidate-only seven-field D7 identity chain.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const IDENTITY = ['claimId', 'operationClassId', 'stratumId', 'runtimeStratumId',
  'faultStratumId', 'claimMetric', 'independentBlockId'];
const METRICS = { JOINT_D_RMAX: 'JOINT_D_AND_RMAX', D: 'RETRY_DISPATCH_LAG',
  RMAX: 'SUCCESSFUL_RESPONSE_LATENCY' };
const SOURCE_INPUT_FIELDS = [['intakePath', 'intakeSha256'],
  ['inventoryPath', 'inventorySha256'], ['statisticalMathPath', 'statisticalMathSha256']];
const SCHEMA_SPECS = {
  schedule: ['../rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json',
    '19207ac3ebc720d972d96b7df6a8565844263336965c363960a500d627c9746d'],
  registry: ['registered-claim-registry-v3-candidate.schema.json',
    '2818d3e17d5b37eddb163a6574ad6387c6a6cafe95bbb13f273f9896a41857c6'],
  plan: ['fault-identity-plan-v3-candidate.schema.json',
    'c1da480d7c5f34b4201ebc1066b68989734e9f0b859216b7111ab852fe9d0597'],
  evaluation: ['fault-identity-evaluation-v3-candidate.schema.json',
    'c5ac06fb92250514b7df0972a84ee5ced1bc30c286cc545aefdbaa0e55762002']
};
const SCHEMA_KEYWORDS = new Set(['$schema', '$id', '$comment', 'title', '$defs', '$ref',
  'type', 'const', 'enum', 'required', 'properties', 'additionalProperties',
  'items', 'minLength', 'maxLength', 'pattern', 'minItems', 'uniqueItems',
  'anyOf', 'allOf', 'if', 'then', 'minimum', 'maximum']);

function assert(ok, message) { if (!ok) throw new Error(message); }
function sha(raw) { return crypto.createHash('sha256').update(raw).digest('hex'); }
function object(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
function parseUniqueJson(raw, label) {
  const text = raw.toString('utf8');
  assert(Buffer.from(text, 'utf8').equals(raw), label + ' invalid UTF-8');
  let offset = 0;
  const whitespace = () => {
    while (offset < text.length && /[\u0009\u000a\u000d\u0020]/.test(text[offset])) offset += 1;
  };
  const string = () => {
    const start = offset;
    assert(text[offset] === '"', label + ' expected string');
    offset += 1;
    while (offset < text.length) {
      const code = text.charCodeAt(offset);
      if (code === 0x22) { offset += 1; return JSON.parse(text.slice(start, offset)); }
      if (code < 0x20) throw new Error(label + ' control character in string');
      if (code === 0x5c) {
        offset += 1;
        assert(offset < text.length, label + ' incomplete escape');
        if (text[offset] === 'u') {
          assert(/^[0-9a-fA-F]{4}$/.test(text.slice(offset + 1, offset + 5)), label + ' invalid unicode escape');
          offset += 5;
        } else {
          assert('"\\/bfnrt'.includes(text[offset]), label + ' invalid escape');
          offset += 1;
        }
      } else offset += 1;
    }
    throw new Error(label + ' unterminated string');
  };
  const value = () => {
    whitespace();
    const current = text[offset];
    if (current === '"') return string();
    if (current === '{') {
      offset += 1; whitespace();
      const out = Object.create(null); const keys = new Set();
      if (text[offset] === '}') { offset += 1; return out; }
      while (true) {
        whitespace(); const key = string();
        assert(!keys.has(key), label + ' duplicate JSON key: ' + key); keys.add(key);
        whitespace(); assert(text[offset] === ':', label + ' expected colon'); offset += 1;
        out[key] = value(); whitespace();
        if (text[offset] === '}') { offset += 1; return out; }
        assert(text[offset] === ',', label + ' expected object comma'); offset += 1;
      }
    }
    if (current === '[') {
      offset += 1; whitespace(); const out = [];
      if (text[offset] === ']') { offset += 1; return out; }
      while (true) {
        out.push(value()); whitespace();
        if (text[offset] === ']') { offset += 1; return out; }
        assert(text[offset] === ',', label + ' expected array comma'); offset += 1;
      }
    }
    for (const [token, result] of [['true', true], ['false', false], ['null', null]]) {
      if (text.startsWith(token, offset)) { offset += token.length; return result; }
    }
    const number = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/.exec(text.slice(offset));
    if (number) { offset += number[0].length; return JSON.parse(number[0]); }
    throw new Error(label + ' invalid JSON at offset ' + offset);
  };
  const parsed = value(); whitespace();
  assert(offset === text.length, label + ' trailing data');
  return parsed;
}
function mapById(rows, field, label) {
  assert(Array.isArray(rows) && rows.length > 0, label + ' must be non-empty');
  const out = new Map();
  for (const row of rows) {
    assert(object(row) && typeof row[field] === 'string', label + ' invalid ' + field);
    assert(!out.has(row[field]), label + ' duplicate ' + field + ': ' + row[field]);
    out.set(row[field], row);
  }
  return out;
}
function tuple(row, label) {
  assert(object(row), label + ' must be object');
  return IDENTITY.map(field => {
    assert(typeof row[field] === 'string', label + '.' + field + ' missing');
    return row[field];
  });
}
function counts(rows, label) {
  assert(Array.isArray(rows), label + ' must be array');
  const out = new Map();
  for (const row of rows) {
    const key = JSON.stringify(tuple(row, label));
    out.set(key, (out.get(key) || 0) + 1);
  }
  return out;
}
function same(left, right) {
  return left.size === right.size && [...left].every(([key, n]) => right.get(key) === n);
}
function bytes(payload, name) {
  const value = payload[name + 'Base64'];
  assert(typeof value === 'string', name + 'Base64 required');
  const raw = Buffer.from(value, 'base64');
  assert(raw.toString('base64') === value, name + 'Base64 non-canonical');
  return raw;
}
function checkSchemaKeywords(schema, label) {
  assert(object(schema), label + ' schema node must be object');
  for (const key of Object.keys(schema))
    assert(SCHEMA_KEYWORDS.has(key), label + ' unsupported pinned Schema keyword: ' + key);
  if (object(schema.$defs))
    for (const [key, node] of Object.entries(schema.$defs)) checkSchemaKeywords(node, label + '/$defs/' + key);
  if (object(schema.properties))
    for (const [key, node] of Object.entries(schema.properties)) checkSchemaKeywords(node, label + '/properties/' + key);
  if (schema.items !== undefined) checkSchemaKeywords(schema.items, label + '/items');
  if (Array.isArray(schema.anyOf))
    schema.anyOf.forEach((node, index) => checkSchemaKeywords(node, label + '/anyOf/' + index));
  if (Array.isArray(schema.allOf))
    schema.allOf.forEach((node, index) => checkSchemaKeywords(node, label + '/allOf/' + index));
  if (schema.if !== undefined) checkSchemaKeywords(schema.if, label + '/if');
  if (schema.then !== undefined) checkSchemaKeywords(schema.then, label + '/then');
}
function validateFrozenSchema(value, node, root, label) {
  if (node.$ref !== undefined) {
    assert(typeof node.$ref === 'string' && /^#\/\$defs\/[A-Za-z0-9]+$/.test(node.$ref),
      label + ' unsupported source Schema reference');
    const target = root.$defs[node.$ref.slice('#/$defs/'.length)];
    assert(object(target), label + ' missing source Schema reference');
    validateFrozenSchema(value, target, root, label);
  }
  if (node.anyOf !== undefined) {
    assert(Array.isArray(node.anyOf) && node.anyOf.length > 0, label + ' invalid anyOf');
    assert(node.anyOf.some(branch => {
      try { validateFrozenSchema(value, branch, root, label); return true; }
      catch (_) { return false; }
    }), label + ' schema invalid: no anyOf branch');
  }
  if (node.allOf !== undefined) {
    assert(Array.isArray(node.allOf), label + ' invalid allOf');
    node.allOf.forEach(branch => validateFrozenSchema(value, branch, root, label));
  }
  if (node.if !== undefined) {
    let matches = false;
    try { validateFrozenSchema(value, node.if, root, label); matches = true; }
    catch (_) { /* A nonmatching if imposes no then constraint. */ }
    if (matches && node.then !== undefined) validateFrozenSchema(value, node.then, root, label);
  }
  if (node.type !== undefined) {
    const matches = { object: object(value), array: Array.isArray(value),
      string: typeof value === 'string', null: value === null,
      integer: Number.isSafeInteger(value) };
    assert(Object.hasOwn(matches, node.type) && matches[node.type],
      label + ' schema invalid: type');
  }
  if (Object.hasOwn(node, 'const'))
    assert(JSON.stringify(value) === JSON.stringify(node.const),
      label + ' schema invalid: const');
  if (node.enum !== undefined)
    assert(Array.isArray(node.enum) && node.enum.some(item => JSON.stringify(item) === JSON.stringify(value)),
      label + ' schema invalid: enum');
  if (node.required !== undefined) {
    assert(object(value) && Array.isArray(node.required), label + ' invalid required target');
    for (const field of node.required)
      assert(Object.hasOwn(value, field), label + ' schema invalid: missing ' + field);
  }
  if (node.properties !== undefined) {
    assert(object(value) && object(node.properties), label + ' invalid properties target');
    for (const [key, child] of Object.entries(node.properties))
      if (Object.hasOwn(value, key)) validateFrozenSchema(value[key], child, root, label + '/' + key);
    if (node.additionalProperties === false)
      for (const key of Object.keys(value))
        assert(Object.hasOwn(node.properties, key),
          label + ' schema invalid: extra ' + key);
  }
  if (node.items !== undefined) {
    assert(Array.isArray(value), label + ' invalid items target');
    value.forEach((item, index) => validateFrozenSchema(item, node.items, root, label + '/' + index));
  }
  if (node.minLength !== undefined)
    assert(typeof value === 'string' && [...value].length >= node.minLength,
      label + ' schema invalid: minLength');
  if (node.maxLength !== undefined)
    assert(typeof value === 'string' && [...value].length <= node.maxLength,
      label + ' schema invalid: maxLength');
  if (node.pattern !== undefined)
    assert(typeof value === 'string' && new RegExp(node.pattern, 'u').test(value),
      label + ' schema invalid: pattern');
  if (node.minItems !== undefined)
    assert(Array.isArray(value) && value.length >= node.minItems,
      label + ' schema invalid: minItems');
  if (node.uniqueItems === true)
    assert(Array.isArray(value) && new Set(value.map(item => JSON.stringify(item))).size === value.length,
      label + ' schema invalid: uniqueItems');
  if (node.minimum !== undefined)
    assert(typeof value === 'number' && value >= node.minimum,
      label + ' schema invalid: minimum');
  if (node.maximum !== undefined)
    assert(typeof value === 'number' && value <= node.maximum,
      label + ' schema invalid: maximum');
}
function validatePinnedSchema(name, value) {
  const [relativePath, expectedSha] = SCHEMA_SPECS[name];
  const raw = fs.readFileSync(path.join(__dirname, relativePath));
  assert(sha(raw) === expectedSha, 'unreviewed ' + name + ' Schema bytes');
  const schema = parseUniqueJson(raw, name + ' Schema');
  checkSchemaKeywords(schema, name);
  validateFrozenSchema(value, schema, schema, name);
}
function verifySourceInputBytes(schedule, supplied) {
  assert(object(schedule.sourceInputs), 'schedule sourceInputs missing');
  assert(object(supplied), 'sourceInputsBase64 must be a path-to-base64 object');
  const expected = new Map();
  for (const [pathField, shaField] of SOURCE_INPUT_FIELDS) {
    const path = schedule.sourceInputs[pathField];
    const expectedSha = schedule.sourceInputs[shaField];
    assert(typeof path === 'string' && path.length > 0, 'invalid source input path');
    assert(typeof expectedSha === 'string' && /^[0-9a-f]{64}$/.test(expectedSha),
      'invalid source input SHA-256');
    assert(!expected.has(path), 'duplicate source input path');
    expected.set(path, expectedSha);
  }
  assert(Object.keys(supplied).length === expected.size &&
    Object.keys(supplied).every(path => expected.has(path)), 'source input byte path set mismatch');
  for (const [path, expectedSha] of expected) {
    const value = supplied[path];
    assert(typeof value === 'string', 'source input base64 missing: ' + path);
    const raw = Buffer.from(value, 'base64');
    assert(raw.toString('base64') === value, 'source input base64 non-canonical: ' + path);
    assert(sha(raw) === expectedSha, 'source input SHA-256 mismatch: ' + path);
  }
}

function verify(payload) {
  const raw = Object.fromEntries(['schedule', 'registry', 'plan', 'evaluation']
    .map(name => [name, bytes(payload, name)]));
  const doc = Object.fromEntries(Object.entries(raw).map(([name, value]) => [name, parseUniqueJson(value, name)]));
  const { schedule, registry, plan, evaluation } = doc;
  assert(Object.values(doc).every(object), 'all roots must be objects');
  for (const name of ['schedule', 'registry', 'plan', 'evaluation'])
    validatePinnedSchema(name, doc[name]);
  assert(schedule.recordVersion === 'rdinp-v3b0-statistical-claim-schedule-v1', 'schedule version mismatch');
  const sourceInputBytesVerified = Object.hasOwn(payload, 'sourceInputsBase64');
  if (sourceInputBytesVerified) verifySourceInputBytes(schedule, payload.sourceInputsBase64);
  assert(registry.registryVersion === 'rdinp-v3b0-registered-claim-registry-v3-candidate' &&
    registry.registryStatus === 'CANDIDATE' && registry.approved === false &&
    registry.formalHostRunAllowed === false, 'registry must remain unapproved candidate');
  const preregistrationBytesVerified = Object.hasOwn(payload, 'preregistrationBase64');
  if (preregistrationBytesVerified) {
    const preregistrationRaw = bytes(payload, 'preregistration');
    assert(registry.sourcePreregistrationSha256 === sha(preregistrationRaw),
      'registry does not pin exact preregistration bytes');
  }
  assert(registry.sourceD7ScheduleSha256 === sha(raw.schedule), 'schedule byte pin mismatch');
  assert(plan.planVersion === 'rdinp-v3b0-d7-fault-identity-plan-v3-candidate' &&
    plan.planStatus === 'CANDIDATE' && plan.approved === false, 'plan must remain candidate');
  assert(plan.sourceRegistrySha256 === sha(raw.registry), 'registry byte pin mismatch');
  assert(evaluation.evaluationVersion === 'rdinp-v3b0-d7-fault-identity-evaluation-v3-candidate' &&
    evaluation.evaluationStatus === 'SYNTHETIC_ONLY' && evaluation.qualified === false,
    'evaluation must remain synthetic-only');
  assert(evaluation.sourcePlanSha256 === sha(raw.plan), 'plan byte pin mismatch');

  const strata = mapById(schedule.strata, 'stratumId', 'strata');
  const sourceClaims = mapById(schedule.claims, 'claimId', 'schedule claims');
  const registryClaims = mapById(registry.claims, 'claimId', 'registry claims');
  assert(sourceClaims.size === registryClaims.size &&
    [...sourceClaims.keys()].every(id => registryClaims.has(id)), 'claim id sets differ');
  const expanded = [];
  for (const [claimId, source] of sourceClaims) {
    const target = registryClaims.get(claimId);
    const stratum = strata.get(source.stratumId);
    assert(stratum, 'unknown source stratumId: ' + claimId);
    for (const field of ['stratumId', 'operationClassId']) {
      const expected = field === 'stratumId' ? source.stratumId : source.operationClassId;
      assert(target[field] === expected, 'claim ' + claimId + ' ' + field + ' mismatch');
    }
    assert(target.runtimeStratumId === stratum.runtimeStratumId, 'runtimeStratumId mismatch');
    assert(target.faultStratumId === stratum.faultStratumId, 'faultStratumId mismatch');
    assert(target.claimMetric === METRICS[source.metric], 'claimMetric mismatch');
    assert(Array.isArray(target.independentBlockIds) && target.independentBlockIds.length > 0,
      'claim must have block IDs');
    for (const independentBlockId of target.independentBlockIds) {
      expanded.push({ claimId, operationClassId: target.operationClassId,
        stratumId: target.stratumId, runtimeStratumId: target.runtimeStratumId,
        faultStratumId: target.faultStratumId, claimMetric: target.claimMetric,
        independentBlockId });
    }
  }
  const expected = counts(expanded, 'expanded key');
  const planned = counts(plan.keys, 'plan key');
  const observed = counts(evaluation.entries, 'evaluation key');
  assert([...expected.values(), ...planned.values(), ...observed.values()].every(n => n === 1),
    'duplicate identity key');
  assert(same(expected, planned), 'registry-to-plan seven-field identity mismatch');
  assert(same(planned, observed), 'plan-to-evaluation seven-field identity mismatch');
  return { identityCompatible: true, identityFields: IDENTITY,
    expectedKeys: expanded.length, plannedKeys: plan.keys.length,
    observedKeys: evaluation.entries.length,
    allPinnedSchemasValidated: true,
    sourceScheduleSchemaValidated: true, registrySchemaValidated: true,
    planSchemaValidated: true, evaluationSchemaValidated: true,
    sourceInputBytesVerified,
    preregistrationBytesVerified,
    freezeReady: false, hostQualified: false,
    qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED' };
}

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => { input += chunk; });
process.stdin.on('end', () => {
  let result; let exitCode = 0;
  try { result = verify(parseUniqueJson(Buffer.from(input, 'utf8'), 'payload')); }
  catch (error) {
    result = { identityCompatible: false, allPinnedSchemasValidated: false,
      sourceScheduleSchemaValidated: false,
      registrySchemaValidated: false, planSchemaValidated: false,
      evaluationSchemaValidated: false,
      sourceInputBytesVerified: false, preregistrationBytesVerified: false,
      freezeReady: false, hostQualified: false,
      qualificationStatus: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',
      errors: [String(error.message || error)] };
    exitCode = 1;
  }
  process.stdout.write(JSON.stringify(result) + '\n');
  process.exitCode = exitCode;
});
