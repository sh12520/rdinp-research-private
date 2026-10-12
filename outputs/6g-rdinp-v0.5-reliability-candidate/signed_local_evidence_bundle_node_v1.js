'use strict';

// Independent Node all-wire ES256 join over the versioned Node local audit.
// It does NOT perform Python's fresh-SQLite replay or authenticate provenance.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const archive = require('./local_evidence_bundle_node_v4');
const {canonicalize, parseUniqueIntegerJson} = require('./local_evidence_bundle_node_v1');
const {verifyEs256Jws} = require('./security/verify_jws_es256_node_v1');
const {verifyEs256Cose} = require('./security/verify_cose_es256_node_v1');
const PINS = Object.freeze({
  'local_evidence_bundle_node_v4.js': '8a15e98369cfd473ad3ec5d3d14cfa994131fe5a0efa33c976dc752d5e753bce',
  'local_evidence_bundle_node_v1.js': '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f',
  'security/verify_jws_es256_node_v1.js': '467b9c0ea942d9c0ec13d80d899acc20ee4f3c8405903e24d28a3718ca4bc0ae',
  'security/verify_cose_es256_node_v1.js': 'ecbb01a45d0306234f6c595af20b0ec641ce648a1673347116c42b43e5ddc1d6',
  'local-message-key-bindings-v1.schema.json': 'f08d025a86f897e755c37169c1f9683116de2f090e1426bec94c231e2e56475a',
});
const MAX_BINDINGS_BYTES = 128 * 1024;
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));
const identity = item => canonicalize(['agentId', 'role', 'kid', 'alg', 'format'].map(k => item[k])).toString('utf8');

// Covers only the keywords present in the exact pinned caller-input Schema.
// Never exported or advertised as a general JSON Schema validator.
function validate(value, schema, label = 'caller bindings') {
  if (schema === false) throw new Error(label + ' additional property');
  assert(object(schema), 'unsupported caller Schema node');
  const supported = new Set(['$schema', '$id', '$comment', 'type', 'const', 'enum', 'required',
    'additionalProperties', 'properties', 'items', 'minItems', 'maxItems', 'minLength', 'maxLength']);
  for (const key of Object.keys(schema)) assert(supported.has(key), 'unsupported caller Schema keyword ' + key);
  if (schema.type) assert((schema.type === 'object' && object(value)) ||
    (schema.type === 'array' && Array.isArray(value)) ||
    (schema.type === 'string' && typeof value === 'string'), label + ' type');
  if (Object.hasOwn(schema, 'const')) assert(equal(value, schema.const), label + ' const');
  if (schema.enum) assert(schema.enum.some(item => equal(value, item)), label + ' enum');
  if (object(value)) {
    for (const key of schema.required || []) assert(Object.hasOwn(value, key), label + ' missing ' + key);
    for (const key of Object.keys(value)) {
      if (Object.hasOwn(schema.properties || {}, key)) validate(value[key], schema.properties[key], label + '/' + key);
      else if (Object.hasOwn(schema, 'additionalProperties')) validate(value[key], schema.additionalProperties, label + '/' + key);
    }
  }
  if (Array.isArray(value)) {
    assert(schema.minItems === undefined || value.length >= schema.minItems, label + ' minItems');
    assert(schema.maxItems === undefined || value.length <= schema.maxItems, label + ' maxItems');
    if (schema.items) value.forEach((item, i) => validate(item, schema.items, label + '/' + i));
  }
  if (typeof value === 'string') {
    const length = [...value].length;
    assert(schema.minLength === undefined || length >= schema.minLength, label + ' minLength');
    assert(schema.maxLength === undefined || length <= schema.maxLength, label + ' maxLength');
  }
}

function auditSignedBundle(raw, bindingsRaw, externalDigest = null, externalBindingsDigest = null) {
  const result = {valid: false, errors: [],
    acceptanceScope: 'ALL_REFERENCED_ES256_SIGNATURES_AND_NODE_LOCAL_AUDIT_V1_CANDIDATE',
    status: 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',
    nodeLocalAuditVerified: false, offlineReplayVerified: false, fullPythonAuditEquivalent: false,
    callerKeyBindingsMatched: false, signatureVerified: false, messageSignaturesVerified: false,
    signatureScope: 'ALL_REFERENCED_UNIQUE_MESSAGE_WIRES_ONLY',
    externalBindingsWireDigestMatched: false,
    trustRootQualified: false, senderKeyOwnershipAuthenticated: false,
    keyValidityAndRevocationVerified: false, noncePersistenceVerified: false,
    planTraceLedgerCryptographicallyAuthenticated: false, archiveSourceAuthenticated: false,
    captureProvenanceVerified: false, lossObservationProvenanceVerified: false,
    resourceEffectsIndependentlyVerified: false, deadlineIndependentlyVerified: false,
    futureLossBoundQualified: false, safeToApplyResourceEffect: false,
    hostEvidenceQualified: false, fullProtocolQualified: false};
  try {
    let schemaRaw;
    for (const [name, digest] of Object.entries(PINS)) {
      const checkedRaw = fs.readFileSync(path.join(__dirname, name));
      assert(sha(checkedRaw) === digest, 'unreviewed local dependency bytes: ' + name);
      if (name === 'local-message-key-bindings-v1.schema.json') schemaRaw = checkedRaw;
    }
    assert(Buffer.isBuffer(bindingsRaw) && bindingsRaw.length <= MAX_BINDINGS_BYTES, 'bounded caller key-binding bytes required');
    const bindings = parseUniqueIntegerJson(bindingsRaw);
    // Validate the same pinned bytes; do not reread an unpinned Schema buffer.
    validate(bindings, parseUniqueIntegerJson(schemaRaw));
    assert(canonicalize(bindings).equals(bindingsRaw), 'caller bindings must be canonical integer-profile JCS bytes');
    result.bindingsWireSha256 = sha(bindingsRaw);
    if (externalBindingsDigest !== null) {
      assert(externalBindingsDigest === result.bindingsWireSha256, 'external caller key-binding wire digest mismatch');
      result.externalBindingsWireDigestMatched = true;
    }
    const keys = new Map();
    for (const entry of bindings.bindings) {
      const id = identity(entry);
      assert(!keys.has(id), 'duplicate caller sender/role/kid/algorithm/format binding');
      // createPublicKey alone also accepts private PEMs: forbid them here.
      assert(/^[\x00-\x7f]*$/.test(entry.publicKeySpkiPem) &&
        entry.publicKeySpkiPem.trimStart().startsWith('-----BEGIN PUBLIC KEY-----'), 'SPKI public PEM required');
      const key = crypto.createPublicKey(entry.publicKeySpkiPem);
      assert(key.asymmetricKeyType === 'ec' && key.asymmetricKeyDetails.namedCurve === 'prime256v1', 'ES256 P-256 public key required');
      const summary = Object.fromEntries(['agentId', 'role', 'kid', 'alg', 'format'].map(k => [k, entry[k]]));
      summary.publicKeySpkiDerSha256 = sha(key.export({type: 'spki', format: 'der'}));
      keys.set(id, {pem: entry.publicKeySpkiPem, summary});
    }
    result.localAudit = archive.auditBundle(raw, externalDigest);
    assert(result.localAudit.valid, 'Node local audit rejected: ' + result.localAudit.errors.join('; '));
    result.nodeLocalAuditVerified = true;
    const bundle = parseUniqueIntegerJson(raw), used = new Set(), checked = [];
    const counts = {'JWS-COMPACT-DETACHED': 0, 'COSE-SIGN1-DETACHED': 0};
    for (const digest of Object.keys(bundle.wires).sort()) {
      if (digest === bundle.planWireSha256 || digest === bundle.traceWireSha256) continue;
      const wire = Buffer.from(bundle.wires[digest], 'base64'), message = parseUniqueIntegerJson(wire);
      const envelope = message.signature;
      const id = identity({...message.sender, kid: envelope.kid, alg: envelope.alg, format: envelope.format});
      assert(keys.has(id), 'message has no exact caller sender/role/key binding: ' + digest);
      const binding = keys.get(id);
      assert(envelope.format === 'JWS-COMPACT-DETACHED' || envelope.format === 'COSE-SIGN1-DETACHED', 'unsupported signature format');
      const verified = envelope.format === 'JWS-COMPACT-DETACHED' ?
        verifyEs256Jws(wire, binding.pem, envelope.kid) : verifyEs256Cose(wire, binding.pem, envelope.kid);
      assert(verified, 'message signature verification rejected: ' + digest);
      used.add(id); ++counts[envelope.format];
      checked.push({messageWireSha256: digest, messageId: message.messageId, binding: binding.summary});
    }
    assert(checked.length > 0 && used.size === keys.size, 'caller key bindings must be exactly those used by archive messages');
    Object.assign(result, {valid: true, callerKeyBindingsMatched: true, messageSignaturesVerified: true,
      signatureVerified: true, uniqueMessageWiresVerified: checked.length,
      messageSignatureChecks: checked, signatureFormatCounts: counts, bundleJcsSha256: bundle.bundleJcsSha256});
  } catch (error) { result.errors.push(error.message); }
  return result;
}
module.exports = {auditSignedBundle, PINS};
