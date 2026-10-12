'use strict';

// Independent Node subset checker, not a Python bridge or a full ledger auditor.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const LIMIT = 16 * 1024 * 1024;
const SCHEMA_NAME = 'local-evidence-bundle-v1.schema.json';
const SCHEMA_SHA = '7da93494e75cfe541f1b4b98f05add1d2cb1cb696d6943dcc5cf6d281e42ed3e';
const PIN_FILES = [
  'local_evidence_bundle_v1.py', SCHEMA_NAME, 'complete_negotiation_evidence_v1.py',
  'known_terminal_ledger_binding.py', 'known_terminal_ledger_binding_v2.py',
  'known_terminal_ledger_binding_v3.py', 'resource_ledger.py',
  'bidirectional_exchange_loss_binding.py', 'request_loss_egress_binding.py',
  'loss_stream_scope.py', 'negotiation_message.py', 'negotiation_trace_transcript.py',
  'negotiation_terminal_trace.py', 'negotiation_phase_plan.py', 'roundtrip_reliability.py',
  'jcs_integer_profile.py', 'negotiation-message.schema.json',
  'negotiation-phase-plan.schema.json', 'negotiation-terminal-trace.schema.json',
  'roundtrip-reliability-profile.schema.json',
];
const PHASES = ['INTENT_INITIAL', 'INTENT_REPLAY', 'COMMIT_INITIAL', 'COMMIT_REPLAY'];
const STABLE = ['protocol', 'version', 'messageType', 'negotiationId', 'intentId',
  'requestId', 'operationId', 'compositionProfileDigest', 'phasePlanSha256',
  'sender', 'recipient', 'body'];
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;

function scalarString(value) {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      i += 1;
      assert(i < value.length && value.charCodeAt(i) >= 0xdc00 && value.charCodeAt(i) <= 0xdfff,
        'unpaired high surrogate');
    } else assert(code < 0xdc00 || code > 0xdfff, 'unpaired low surrogate');
  }
  return JSON.stringify(value);
}

function canonicalize(value) {
  const serialize = item => {
    if (item === null || typeof item === 'boolean') return JSON.stringify(item);
    if (typeof item === 'string') return scalarString(item);
    if (typeof item === 'number') {
      assert(Number.isSafeInteger(item), 'unsafe/non-integral number');
      return JSON.stringify(item);
    }
    if (Array.isArray(item)) return '[' + item.map(serialize).join(',') + ']';
    assert(object(item), 'unsupported JCS value');
    return '{' + Object.keys(item).sort().map(key => scalarString(key) + ':' + serialize(item[key])).join(',') + '}';
  };
  return Buffer.from(serialize(value), 'utf8');
}
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));

function parseUniqueIntegerJson(raw) {
  const text = raw.toString('utf8');
  assert(Buffer.from(text, 'utf8').equals(raw), 'invalid UTF-8');
  let offset = 0;
  const ws = () => { while (/[\u0009\u000a\u000d\u0020]/.test(text[offset] || '\0')) offset += 1; };
  const string = () => {
    const start = offset;
    assert(text[offset++] === '"', 'expected string');
    while (offset < text.length) {
      const code = text.charCodeAt(offset);
      if (code === 0x22) {
        offset += 1;
        const result = JSON.parse(text.slice(start, offset));
        scalarString(result);
        return result;
      }
      assert(code >= 0x20, 'control character in JSON string');
      if (code === 0x5c) {
        offset += 1;
        assert(offset < text.length, 'incomplete escape');
        if (text[offset] === 'u') {
          assert(/^[0-9a-fA-F]{4}$/.test(text.slice(offset + 1, offset + 5)), 'invalid unicode escape');
          offset += 5;
        } else {
          assert('"\\/bfnrt'.includes(text[offset]), 'invalid escape');
          offset += 1;
        }
      } else offset += 1;
    }
    throw new Error('unterminated string');
  };
  const value = depth => {
    assert(depth < 128, 'local parser nesting limit');
    ws();
    const current = text[offset];
    if (current === '"') return string();
    if (current === '{') {
      offset += 1; ws();
      const out = Object.create(null), seen = new Set();
      if (text[offset] === '}') { offset += 1; return out; }
      while (true) {
        ws(); const key = string();
        assert(!seen.has(key), 'duplicate JSON key'); seen.add(key);
        ws(); assert(text[offset++] === ':', 'expected colon');
        out[key] = value(depth + 1); ws();
        if (text[offset] === '}') { offset += 1; return out; }
        assert(text[offset++] === ',', 'expected object comma');
      }
    }
    if (current === '[') {
      offset += 1; ws(); const out = [];
      if (text[offset] === ']') { offset += 1; return out; }
      while (true) {
        out.push(value(depth + 1)); ws();
        if (text[offset] === ']') { offset += 1; return out; }
        assert(text[offset++] === ',', 'expected array comma');
      }
    }
    for (const [token, result] of [['true', true], ['false', false], ['null', null]]) {
      if (text.startsWith(token, offset)) { offset += token.length; return result; }
    }
    const number = /^-?(?:0|[1-9][0-9]*)/.exec(text.slice(offset));
    assert(number, 'invalid JSON value');
    offset += number[0].length;
    assert(!'.eE'.includes(text[offset] || '\0'), 'non-integer number spelling');
    const result = Number(number[0]);
    assert(Number.isSafeInteger(result), 'unsafe JSON integer');
    return result;
  };
  const result = value(0); ws();
  assert(offset === text.length, 'trailing JSON data');
  return result;
}

// Only the keyword subset present in the exact pinned archive Schema. This
// deliberately is not advertised as a general Draft 2020-12 implementation.
function validate(value, node, root, label = '$') {
  if (typeof node === 'boolean') { assert(node, label + ' disallowed item'); return; }
  if (node.$ref !== undefined) {
    assert(/^#\/\$defs\/[A-Za-z0-9]+$/.test(node.$ref), 'unsupported Schema ref');
    validate(value, root.$defs[node.$ref.slice(8)], root, label);
  }
  if (node.anyOf !== undefined) assert(node.anyOf.some(branch => {
    try { validate(value, branch, root, label); return true; } catch (_) { return false; }
  }), label + ' no anyOf branch');
  if (node.type !== undefined) {
    const types = {object: object(value), array: Array.isArray(value),
      string: typeof value === 'string', integer: Number.isSafeInteger(value),
      boolean: typeof value === 'boolean', null: value === null};
    assert(types[node.type], label + ' wrong type');
  }
  if (Object.hasOwn(node, 'const')) assert(equal(value, node.const), label + ' wrong const');
  if (node.enum) assert(node.enum.some(item => equal(value, item)), label + ' wrong enum');
  if (node.required) for (const key of node.required) assert(Object.hasOwn(value, key), label + ' missing ' + key);
  if (object(value)) {
    const keys = Object.keys(value), properties = node.properties || {};
    if (node.minProperties !== undefined) assert(keys.length >= node.minProperties, label + ' minProperties');
    if (node.maxProperties !== undefined) assert(keys.length <= node.maxProperties, label + ' maxProperties');
    for (const key of keys) {
      if (node.propertyNames) validate(key, node.propertyNames, root, label + '/key');
      if (Object.hasOwn(properties, key)) validate(value[key], properties[key], root, label + '/' + key);
      else if (node.additionalProperties !== undefined) validate(value[key], node.additionalProperties, root, label + '/' + key);
    }
  }
  if (Array.isArray(value)) {
    if (node.minItems !== undefined) assert(value.length >= node.minItems, label + ' minItems');
    if (node.maxItems !== undefined) assert(value.length <= node.maxItems, label + ' maxItems');
    value.forEach((item, index) => {
      if (node.prefixItems && index < node.prefixItems.length) validate(item, node.prefixItems[index], root, label + '/' + index);
      else if (node.items !== undefined) validate(item, node.items, root, label + '/' + index);
    });
  }
  if (typeof value === 'string') {
    const size = [...value].length;
    if (node.minLength !== undefined) assert(size >= node.minLength, label + ' minLength');
    if (node.maxLength !== undefined) assert(size <= node.maxLength, label + ' maxLength');
    if (node.pattern !== undefined) assert(new RegExp(node.pattern, 'u').test(value), label + ' pattern');
  }
  if (node.minimum !== undefined) assert(value >= node.minimum, label + ' minimum');
  if (node.maximum !== undefined) assert(value <= node.maximum, label + ' maximum');
}

function uniqueRows(rows, key, label) {
  const mapped = new Map();
  for (const row of rows) {
    const id = canonicalize(key(row)).toString();
    assert(!mapped.has(id), 'duplicate ' + label); mapped.set(id, row);
  }
  return mapped;
}

function auditBundle(raw, externalDigest = null) {
  const result = {valid: false, errors: [], acceptanceScope: 'BUNDLE_STRUCTURE_WIRE_IDENTITY_MANIFEST_SUBSET',
    archiveStructureVerified: false, bundleDigestVerified: false, externalBundleDigestMatched: false,
    wireIdentityBindingVerified: false, manifestRecomputed: false,
    wireMessageSchemaValidated: false, protocolTimingReplayed: false,
    resourceEventOrderReplayed: false, finiteLossBoundsReplayed: false,
    ledgerGlobalInvariantsReplayed: false, fullPythonAuditEquivalent: false,
    archiveSourceAuthenticated: false, signatureVerified: false,
    resourceEffectsIndependentlyVerified: false, futureLossBoundQualified: false,
    hostEvidenceQualified: false, fullProtocolQualified: false};
  try {
    assert(Buffer.isBuffer(raw) && raw.length <= LIMIT, 'archive byte limit');
    const bundle = parseUniqueIntegerJson(raw);
    assert(canonicalize(bundle).equals(raw), 'noncanonical bundle bytes');
    const schemaRaw = fs.readFileSync(path.join(__dirname, SCHEMA_NAME));
    assert(sha(schemaRaw) === SCHEMA_SHA, 'unreviewed archive Schema bytes');
    const schema = parseUniqueIntegerJson(schemaRaw);
    validate(bundle, schema, schema);
    result.archiveStructureVerified = true;
    const content = {...bundle}; delete content.bundleJcsSha256;
    assert(sha(canonicalize(content)) === bundle.bundleJcsSha256, 'bundle digest mismatch');
    result.bundleDigestVerified = true;
    if (externalDigest !== null) {
      assert(externalDigest === bundle.bundleJcsSha256, 'external bundle digest mismatch');
      result.externalBundleDigestMatched = true;
    }
    const expectedPins = Object.fromEntries(PIN_FILES.map(name => [name, sha(fs.readFileSync(path.join(__dirname, name)))]));
    assert(equal(bundle.auditorPins, expectedPins), 'auditor pins differ');
    const wires = new Map();
    for (const [digest, encoded] of Object.entries(bundle.wires)) {
      const bytes = Buffer.from(encoded, 'base64');
      assert(bytes.toString('base64') === encoded && sha(bytes) === digest, 'wire base64/hash mismatch');
      wires.set(digest, bytes);
    }
    const refs = new Set();
    const wire = digest => { refs.add(digest); assert(wires.has(digest), 'missing wire'); return wires.get(digest); };
    const plan = parseUniqueIntegerJson(wire(bundle.planWireSha256));
    const trace = parseUniqueIntegerJson(wire(bundle.traceWireSha256));
    assert(['RESOURCE_COMMITTED', 'RESOURCE_REJECTED'].includes(trace.terminal), 'unknown terminal scope');
    assert(bundle.phases.length === (trace.terminal === 'RESOURCE_COMMITTED' ? 4 : 2), 'terminal phase cardinality');
    assert(Array.isArray(trace.phases) && trace.phases.length === bundle.phases.length, 'trace phase cardinality');
    const tables = bundle.ledgerSnapshot, meta = tables.metadata[0];
    const negotiations = uniqueRows(tables.negotiations, row => row[0], 'negotiation');
    uniqueRows(tables.request_attempts, row => [row[0], row[2], row[3]], 'attempt key');
    uniqueRows(tables.request_attempts, row => row[5], 'attempt messageId');
    uniqueRows(tables.request_attempts, row => [row[1], row[6]], 'attempt nonce');
    uniqueRows(tables.audit, row => row[0], 'audit sequence');
    const first = parseUniqueIntegerJson(wire(bundle.phases[0].selectedRequestWireSha256));
    const negId = first.negotiationId;
    const row = negotiations.get(canonicalize(negId).toString());
    assert(row && row[1] === first.intentId && row[2] === first.sender.agentId, 'ledger negotiation identity differs');
    assert(row[4] === (trace.terminal === 'RESOURCE_COMMITTED' ? 'CONFIRMED' : 'REJECTED'), 'ledger terminal differs');
    assert(meta[8] === first.compositionProfileDigest && meta[9] === bundle.planWireSha256 && meta[10] === first.recipient.agentId,
      'ledger profile/plan/responder differs');
    const bodies = {
      INTENT_DECISION: [parseUniqueIntegerJson(Buffer.from(row[11])), parseUniqueIntegerJson(Buffer.from(row[14]))],
      COMMIT_RECEIPT: row[13] === null ? [null, null] :
        [parseUniqueIntegerJson(Buffer.from(row[13])), parseUniqueIntegerJson(Buffer.from(row[16]))],
    };
    const arrived = new Map(), phaseManifest = [], globalRequestIds = new Map(), globalNonces = new Map();
    const pairCheck = (request, response, phaseId) => {
      assert(response.phaseId === phaseId && response.responseToAttempt === request.messageAttempt, 'response attempt/phase differs');
      assert(response.requestPayloadSha256 === sha(canonicalize(request)), 'response signed-request hash differs');
      for (const field of STABLE.filter(key => !['messageType', 'sender', 'recipient', 'body'].includes(key)))
        assert(equal(response[field], request[field]), 'response identity differs: ' + field);
      assert(equal(response.sender, request.recipient) && equal(response.recipient, request.sender), 'response endpoints differ');
      assert(response.messageId !== request.messageId && response.signature.nonce !== request.signature.nonce, 'pair identity reused');
      const kind = phaseId.startsWith('INTENT') ? 'INTENT_DECISION' : 'COMMIT_RECEIPT';
      assert(response.messageType === kind, 'response family differs');
      const [body, context] = bodies[kind];
      const actualContext = Object.fromEntries(STABLE.filter(key => key !== 'body').map(key => [key, response[key]]));
      assert(equal(response.body, body) && equal(actualContext, context), 'generated business result differs');
      const field = kind === 'INTENT_DECISION' ? 'decisionDigest' : 'receiptDigest';
      const preimage = Object.fromEntries(STABLE.map(key => [key, response[key]]));
      preimage.body = {...response.body}; delete preimage.body[field];
      const domain = kind === 'INTENT_DECISION' ? 'RDINP-DECISION-V0.5-CANDIDATE\0' : 'RDINP-RECEIPT-V0.5-CANDIDATE\0';
      assert(response.body[field] === sha(Buffer.concat([Buffer.from(domain, 'ascii'), canonicalize(preimage)])), 'business digest differs');
    };
    bundle.phases.forEach((phase, index) => {
      const phaseId = PHASES[index], policy = plan.phases[index];
      const selected = parseUniqueIntegerJson(wire(phase.selectedRequestWireSha256));
      const selectedResponse = parseUniqueIntegerJson(wire(phase.selectedResponseWireSha256));
      assert(policy.phaseId === phaseId && trace.phases[index].phaseId === phaseId, 'phase order differs');
      assert(trace.phases[index].requestAttemptsSent === phase.requestSends.length, 'trace send count differs');
      assert(phase.requestSends.length <= policy.maxAttempts, 'phase send budget exceeded');
      pairCheck(selected, selectedResponse, phaseId);
      const counts = new Map(), observed = new Map(), attempts = new Map();
      const addCount = (map, key) => map.set(key, (map.get(key) || 0) + 1);
      for (const send of phase.requestSends) {
        const request = parseUniqueIntegerJson(wire(send.wireSha256));
        assert(request.phaseId === phaseId && request.messageType === policy.requestType, 'request phase/family differs');
        assert(request.negotiationId === negId && request.intentId === first.intentId &&
          request.compositionProfileDigest === meta[8] && request.phasePlanSha256 === meta[9] &&
          equal(request.sender, first.sender) && equal(request.recipient, first.recipient), 'request negotiation identity differs');
        assert(Number.isSafeInteger(request.messageAttempt) && request.messageAttempt > 0 && request.messageAttempt <= policy.maxAttempts, 'request attempt range');
        assert(equal(Object.fromEntries(STABLE.map(key => [key, request[key]])),
          Object.fromEntries(STABLE.map(key => [key, selected[key]]))), 'phase request business identity differs');
        if (attempts.has(request.messageAttempt)) assert(attempts.get(request.messageAttempt) === send.wireSha256, 'same-attempt wire changed');
        else {
          assert(request.messageAttempt === attempts.size + 1, 'noncontiguous attempt history');
          attempts.set(request.messageAttempt, send.wireSha256);
        }
        for (const [map, id] of [[globalRequestIds, request.messageId], [globalNonces, request.signature.nonce]]) {
          assert(typeof id === 'string' && (!map.has(id) || map.get(id) === send.wireSha256), 'request ID/nonce reused');
          map.set(id, send.wireSha256);
        }
        if (!send.dropped) addCount(counts, send.wireSha256);
      }
      assert(phase.requestSends.some(send => send.wireSha256 === phase.selectedRequestWireSha256), 'selected request not sent');
      let selectedDelivered = false;
      for (const arrival of phase.arrivals) {
        const request = parseUniqueIntegerJson(wire(arrival.requestWireSha256));
        const response = parseUniqueIntegerJson(wire(arrival.responseWireSha256));
        pairCheck(request, response, phaseId);
        addCount(observed, arrival.requestWireSha256);
        arrived.set(canonicalize([phaseId, request.messageAttempt]).toString(),
          [request.sender.agentId, sha(canonicalize(request)), request.messageId, request.signature.nonce]);
        if (!arrival.responseDropped && arrival.responseWireSha256 === phase.selectedResponseWireSha256) selectedDelivered = true;
      }
      assert(counts.size === observed.size && [...counts].every(([key, count]) => observed.get(key) === count), 'delivered request multiset differs');
      assert(selectedDelivered, 'selected response not delivered');
      phaseManifest.push({phaseId, ...phase});
    });
    assert(refs.size === wires.size && [...wires.keys()].every(key => refs.has(key)), 'unreferenced wire');
    const stored = tables.request_attempts.filter(item => item[0] === negId);
    assert(stored.length === arrived.size && stored.every(item => equal(
      arrived.get(canonicalize([item[2], item[3]]).toString()), [item[1], item[4], item[5], item[6]])),
    'complete arrived attempt rows differ');
    result.wireIdentityBindingVerified = true;
    const projection = {metadata: meta, negotiation: row,
      attempts: stored.map(item => [item[2], item[3], item[1], item[4], item[5], item[6]])
        .sort((a, b) => cmp(a[0], b[0]) || cmp(a[1], b[1])),
      audit: tables.audit.filter(item => item[3] === negId).sort((a, b) => cmp(a[0], b[0]))
        .map(item => [item[0], item[1], item[2], item[4]])};
    const manifest = {contract: 'RDINP-LOCAL-EVIDENCE-JOIN-V1-CANDIDATE',
      planWireSha256: bundle.planWireSha256, traceWireSha256: bundle.traceWireSha256,
      negotiationId: negId, auditNowServerNs: bundle.auditNowServerNs,
      snapshotProjectionJcsSha256: sha(canonicalize(projection)), phases: phaseManifest};
    const manifestSha = sha(canonicalize(manifest));
    assert(manifestSha === bundle.expectedManifestJcsSha256, 'manifest digest differs');
    result.manifestRecomputed = true;
    result.manifestJcsSha256 = manifestSha;
    result.bundleJcsSha256 = bundle.bundleJcsSha256;
    result.valid = true;
  } catch (error) { result.errors.push(error.message); }
  return result;
}

if (require.main === module) {
  let parts = [], size = 0;
  process.stdin.on('data', chunk => {
    size += chunk.length;
    if (size <= LIMIT) parts.push(chunk);
  });
  process.stdin.on('end', () => {
    const result = auditBundle(size > LIMIT ? Buffer.alloc(LIMIT + 1) : Buffer.concat(parts), process.argv[2] || null);
    process.stdout.write(JSON.stringify(result) + '\n');
    process.exitCode = result.valid ? 0 : 1;
  });
}
module.exports = {auditBundle, canonicalize, parseUniqueIntegerJson};
