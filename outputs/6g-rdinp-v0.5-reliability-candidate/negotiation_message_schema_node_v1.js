'use strict';

// Covers every keyword in the exact pinned candidate message Schema, not a
// general JSON Schema engine. Formats target the local Python FormatChecker
// behavior, including documented permissive edges; no signature verification.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {canonicalize, parseUniqueIntegerJson} = require('./local_evidence_bundle_node_v1');
const SCHEMA_SHA = 'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd';
const LIMIT = 2 * 1024 * 1024;
const KEYWORDS = new Set(['$schema', '$id', '$comment', 'title', '$defs', '$ref', 'type',
  'additionalProperties', 'required', 'properties', 'const', 'enum', 'format', 'allOf',
  'if', 'then', 'not', 'anyOf', 'oneOf', 'minimum', 'maximum', 'minLength', 'maxLength', 'pattern']);
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const absoluteEnd = pattern => pattern.replace(/\$$/u, '(?=\\n?(?![\\s\\S]))');

function dateTime(value) {
  // Mirrors installed rfc3339_validator 0.1.4 + FormatChecker uppercase call:
  // no year zero or leap seconds; offset hour <=23; a final LF is accepted.
  const match = /^(\d{4})-(0[1-9]|1[0-2])-(\d{2})T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)(?=\n?(?![\s\S]))/u.exec(value.toUpperCase());
  if (!match) return false;
  const [year, month, day] = match.slice(1).map(Number);
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return year > 0 && day >= 1 && day <= days[month - 1];
}

function uuidCompat(value) {
  // Match UUID(value) plus four fixed hyphen positions used by Python
  // jsonschema, not a new canonical UUID wire restriction.
  const characters = [...value];
  if (![8, 13, 18, 23].every(i => characters[i] === '-')) return false;
  let hex = value.replaceAll('urn:', '').replaceAll('uuid:', '')
    .replace(/^[{}]+|[{}]+$/gu, '').replaceAll('-', '');
  if ([...hex].length !== 32) return false;
  // Python int(base=16) also accepts Unicode Nd digits, optional +/0x,
  // separators and edge whitespace. Preserve these implementation edges.
  hex = hex.replace(/\p{Nd}/gu, char => {
    const cp = char.codePointAt(0);
    let zero = cp;
    while (zero > 0 && /\p{Nd}/u.test(String.fromCodePoint(zero - 1))) zero -= 1;
    return String((cp - zero) % 10);
  }).replace(/^[\p{White_Space}\u001c-\u001f]+|[\p{White_Space}\u001c-\u001f]+$/gu, '');
  if (!/^[+]?(?:0[xX]_?)?[0-9a-fA-F](?:_?[0-9a-fA-F])*(?![\s\S])/u.test(hex)) return false;
  hex = hex.replace(/^\+/u, '').replace(/^0[xX]_?/u, '').replaceAll('_', '');
  try { return BigInt('0x' + hex) < (1n << 128n); } catch (_) { return false; }
}

function inspectSchema(node, used) {
  if (typeof node === 'boolean') return;
  assert(object(node), 'invalid Schema node');
  for (const key of Object.keys(node)) {
    assert(KEYWORDS.has(key), 'unsupported Schema keyword: ' + key); used.add(key);
  }
  if (node.$ref !== undefined) assert(/^#\/\$defs\/[A-Za-z0-9]+$/u.test(node.$ref), 'unsupported reference');
  if (node.type !== undefined) assert(['object', 'string', 'integer', 'boolean', 'null', 'array'].includes(node.type), 'unsupported type');
  if (node.format !== undefined) assert(['uuid', 'date-time'].includes(node.format), 'unsupported format');
  for (const key of ['properties', '$defs']) if (node[key]) Object.values(node[key]).forEach(child => inspectSchema(child, used));
  for (const key of ['allOf', 'anyOf', 'oneOf']) if (node[key]) node[key].forEach(child => inspectSchema(child, used));
  for (const key of ['if', 'then', 'not', 'additionalProperties']) if (Object.hasOwn(node, key)) inspectSchema(node[key], used);
}

function validate(value, node, root, label = '$') {
  if (typeof node === 'boolean') { assert(node, label + ' additional property forbidden'); return; }
  if (node.$ref !== undefined) {
    const key = node.$ref.slice(8);
    assert(Object.hasOwn(root.$defs, key), 'unresolved reference'); validate(value, root.$defs[key], root, label);
  }
  const matches = branch => { try { validate(value, branch, root, label); return true; } catch (_) { return false; } };
  if (node.allOf) node.allOf.forEach(branch => validate(value, branch, root, label));
  if (node.anyOf) assert(node.anyOf.some(matches), label + ' anyOf failed');
  if (node.oneOf) assert(node.oneOf.filter(matches).length === 1, label + ' oneOf failed');
  if (node.not) assert(!matches(node.not), label + ' forbidden field combination');
  if (node.if && matches(node.if) && node.then) validate(value, node.then, root, label);
  if (node.type !== undefined) {
    const validType = {object: object(value), array: Array.isArray(value), string: typeof value === 'string',
      integer: Number.isSafeInteger(value), boolean: typeof value === 'boolean', null: value === null};
    assert(validType[node.type], label + ' wrong type');
  }
  if (Object.hasOwn(node, 'const')) assert(equal(value, node.const), label + ' const mismatch');
  if (node.enum) assert(node.enum.some(item => equal(value, item)), label + ' enum mismatch');
  if (object(value)) {
    if (node.required) for (const key of node.required) assert(Object.hasOwn(value, key), label + ' missing ' + key);
    const properties = node.properties || {};
    for (const key of Object.keys(value)) {
      if (Object.hasOwn(properties, key)) validate(value[key], properties[key], root, label + '/' + key);
      else if (Object.hasOwn(node, 'additionalProperties')) validate(value[key], node.additionalProperties, root, label + '/' + key);
    }
  }
  if (typeof value === 'string') {
    const length = [...value].length;
    if (node.minLength !== undefined) assert(length >= node.minLength, label + ' minLength');
    if (node.maxLength !== undefined) assert(length <= node.maxLength, label + ' maxLength');
    if (node.pattern !== undefined) assert(new RegExp(absoluteEnd(node.pattern), 'u').test(value), label + ' pattern mismatch');
    if (node.format === 'uuid') assert(uuidCompat(value), label + ' uuid format');
    if (node.format === 'date-time') assert(dateTime(value), label + ' date-time format');
  }
  if (typeof value === 'number') {
    if (node.minimum !== undefined) assert(value >= node.minimum, label + ' minimum');
    if (node.maximum !== undefined) assert(value <= node.maximum, label + ' maximum');
  }
}

function auditMessageBytes(raw, suppliedSchemaRaw = null) {
  const result = {valid: false, errors: [], wireMessageSchemaValidated: false,
    schemaSha256: SCHEMA_SHA, formatProfile: 'LOCAL_PYTHON_FORMATCHECKER_COMPAT_CANDIDATE',
    signatureVerified: false, safeToApplyResourceEffect: false, fullProtocolQualified: false};
  try {
    assert(Buffer.isBuffer(raw) && raw.length <= LIMIT, 'local message parser byte limit');
    const schemaRaw = suppliedSchemaRaw === null ? fs.readFileSync(path.join(__dirname, 'negotiation-message.schema.json')) : suppliedSchemaRaw;
    assert(Buffer.isBuffer(schemaRaw) && sha(schemaRaw) === SCHEMA_SHA, 'unreviewed message Schema bytes');
    const schema = parseUniqueIntegerJson(schemaRaw), used = new Set(); inspectSchema(schema, used);
    const value = parseUniqueIntegerJson(raw); validate(value, schema, schema);
    canonicalize(value); // Existing candidate integer-only/scalar-Unicode JCS profile.
    result.schemaKeywordsEvaluated = [...used].sort(); result.messageWireSha256 = sha(raw);
    result.wireMessageSchemaValidated = true; result.valid = true;
  } catch (error) { result.errors.push(error.message); }
  return result;
}

module.exports = {auditMessageBytes};
