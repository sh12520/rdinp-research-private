'use strict';

// Versioned extension of v1's archive subset: read-only resource co-records.
// No Python calls, resource mutations, source DB, or qualification promotion.
const fs = require('node:fs');
const crypto = require('node:crypto');
const path = require('node:path');
const v1 = require('./local_evidence_bundle_node_v1');
const {canonicalize, parseUniqueIntegerJson} = v1;
const V1_SHA = '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f';
const LIMIT = 16 * 1024 * 1024;
const STABLE = ['protocol', 'version', 'messageType', 'negotiationId', 'intentId',
  'requestId', 'operationId', 'compositionProfileDigest', 'phasePlanSha256', 'sender', 'recipient', 'body'];
const CONTEXT = STABLE.filter(field => field !== 'body');
const EFFECTS = new Set(['RESERVATION_CREATED', 'RESOURCE_REJECTED', 'COMMIT_APPLIED',
  'RESERVATION_EXPIRED', 'RESERVATION_EXPIRED_ON_BOOT_CHANGE', 'COMMIT_NOT_APPLIED']);
const DUPLICATE_GUARDED = new Set([...EFFECTS].filter(event => event !== 'RESOURCE_REJECTED'));
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));
const decode = text => parseUniqueIntegerJson(Buffer.from(text, 'utf8'));
const exact = (value, fields) => value !== null && typeof value === 'object' &&
  !Array.isArray(value) && equal(Object.keys(value).sort(), [...fields].sort());

function responseDigest(context, body, field, domain) {
  const preimage = {...context, body: {...body}};
  delete preimage.body[field];
  return sha(Buffer.concat([Buffer.from(domain + '\0', 'ascii'), canonicalize(preimage)]));
}

function contextMatches(context, row, meta, kind) {
  return exact(context, CONTEXT) && context.protocol === '6G-RDINP' &&
    context.version === '0.5-candidate' && context.messageType === kind &&
    context.negotiationId === row[0] && context.intentId === row[1] &&
    context.compositionProfileDigest === meta[8] && context.phasePlanSha256 === meta[9] &&
    equal(context.sender, {agentId: meta[10], role: 'RESPONDER'}) &&
    equal(context.recipient, {agentId: row[2], role: 'INITIATOR'}) &&
    typeof context.requestId === 'string' && context.requestId.length > 0 &&
    typeof context.operationId === 'string' && context.operationId.length > 0;
}

function auditReceipt(row, meta) {
  const offer = decode(row[11]), offerContext = decode(row[14]);
  const offerFields = ['status', 'reason', 'resourceEpoch', 'decisionDigest',
    'reservationId', 'fencingToken', 'reservationExpiresAt'];
  assert(exact(offer, offerFields) && offer.status === 'RESOURCE_OFFER' &&
    offer.reason === 'RESOURCE_RESERVED' && offer.resourceEpoch === row[9] &&
    offer.reservationId === row[7] && offer.fencingToken === row[8] &&
    typeof offer.reservationExpiresAt === 'string' && offer.decisionDigest === row[15] &&
    contextMatches(offerContext, row, meta, 'INTENT_DECISION') &&
    offer.decisionDigest === responseDigest(offerContext, offer, 'decisionDigest', 'RDINP-DECISION-V0.5-CANDIDATE'),
  'durable offer binding/digest invalid: ' + row[0]);
  const receipt = decode(row[13]), context = decode(row[16]);
  assert(contextMatches(context, row, meta, 'COMMIT_RECEIPT'), 'durable receipt context invalid: ' + row[0]);
  const commit = {...context, messageType: 'COMMIT_REQUEST', sender: context.recipient,
    recipient: context.sender, body: {reservationId: row[7], resourceEpoch: row[9],
      fencingToken: row[8], decisionDigest: offer.decisionDigest}};
  assert(sha(canonicalize(commit)) === row[12], 'durable commit fingerprint invalid: ' + row[0]);
  let validBody = false;
  if (row[4] === 'CONFIRMED') {
    validBody = exact(receipt, ['status', 'reason', 'reservationId', 'acceptedResourceEpoch',
      'currentResourceEpoch', 'fencingToken', 'decisionDigest', 'receiptDigest']) &&
      receipt.status === 'RESOURCE_COMMITTED' && receipt.reason === 'COMMIT_APPLIED' &&
      Number.isSafeInteger(receipt.currentResourceEpoch) && receipt.currentResourceEpoch >= 1 &&
      receipt.acceptedResourceEpoch === row[9];
  } else if (row[4] === 'EXPIRED') {
    validBody = exact(receipt, ['status', 'reason', 'reservationId', 'resourceEpoch',
      'fencingToken', 'decisionDigest', 'commitApplied', 'receiptDigest']) &&
      receipt.status === 'COMMIT_NOT_APPLIED' && receipt.reason === 'RESERVATION_EXPIRED' &&
      receipt.commitApplied === false && receipt.resourceEpoch === row[9];
  }
  assert(validBody && receipt.reservationId === row[7] && receipt.fencingToken === row[8] &&
    receipt.decisionDigest === offer.decisionDigest && receipt.receiptDigest ===
    responseDigest(context, receipt, 'receiptDigest', 'RDINP-RECEIPT-V0.5-CANDIDATE'),
  'durable receipt body/binding/digest invalid: ' + row[0]);
}

function auditResourceRows(bundle) {
  const tables = bundle.ledgerSnapshot, meta = tables.metadata[0];
  const plan = parseUniqueIntegerJson(Buffer.from(bundle.wires[bundle.planWireSha256], 'base64'));
  const first = parseUniqueIntegerJson(Buffer.from(
    bundle.wires[bundle.phases[0].selectedRequestWireSha256], 'base64'));
  const trace = parseUniqueIntegerJson(Buffer.from(bundle.wires[bundle.traceWireSha256], 'base64'));
  const now = BigInt(bundle.auditNowServerNs);
  let usedCpu = 0n, usedBw = 0n, receiptCount = 0;
  const reservations = new Set();
  assert(meta[3] <= meta[1] && meta[4] <= meta[2], 'admission capacity exceeds physical pool');
  assert(meta[7] === plan.resourceLeaseMs, 'ledger lease configuration differs from plan');
  assert(Number.isSafeInteger(plan.resourceReleaseBudgetMs) && plan.resourceReleaseBudgetMs >= 0,
    'invalid release budget integer');
  for (const row of tables.negotiations) {
    const status = row[4];
    if (row[7] !== null) {
      assert(!reservations.has(row[7]), 'duplicate reservation identity'); reservations.add(row[7]);
    }
    if (status === 'RESERVED' || status === 'CONFIRMED') {
      usedCpu += BigInt(row[5]); usedBw += BigInt(row[6]);
    }
    if (status === 'REJECTED') assert(!row[5] && !row[6] && !row[7] && !row[13],
      'rejected negotiation changed resources: ' + row[0]);
    if (['RESERVED', 'CONFIRMED', 'EXPIRED'].includes(status))
      assert(row[5] > 0 && row[6] > 0 && row[7] && row[8] && row[9],
        'reservation identity/resource fields missing: ' + row[0]);
    const hasBody = row[13] !== null, hasContext = row[16] !== null, hasFingerprint = row[12] !== null;
    const any = hasBody || hasContext || hasFingerprint;
    assert(!(status === 'CONFIRMED' || any) || (hasBody && hasContext && hasFingerprint),
      'durable receipt artifacts incomplete: ' + row[0]);
    assert(!any || ['CONFIRMED', 'EXPIRED'].includes(status),
      'receipt exists for non-terminal resource state: ' + row[0]);
    if (hasBody) { auditReceipt(row, meta); receiptCount += 1; }
    if (status === 'RESERVED' && row[10] !== null) {
      const releaseDeadline = BigInt(row[10]) + BigInt(plan.resourceReleaseBudgetMs) * 1000000n;
      assert(now <= releaseDeadline, 'server-local release deadline exceeded: ' + row[0]);
    }
  }
  // Exact arithmetic, not JavaScript floating accumulation. The protected pool
  // itself is safe-integer bounded by the archive Schema before this function.
  assert(usedCpu <= BigInt(meta[1]) && usedBw <= BigInt(meta[2]), 'active allocations exceed physical pool');
  const counts = new Map();
  for (const row of tables.audit) {
    if (row[3] === null || !DUPLICATE_GUARDED.has(row[2])) continue;
    const key = canonicalize([row[3], row[2]]).toString();
    counts.set(key, (counts.get(key) || 0) + 1);
    assert(counts.get(key) <= 1, 'duplicate resource effect: ' + row[3] + '/' + row[2]);
  }
  const selected = tables.negotiations.find(row => row[0] === first.negotiationId);
  const decision = decode(selected[11]);
  assert(selected[15] === decision.decisionDigest, 'selected initial decision digest differs');
  const effects = tables.audit.filter(row => row[3] === first.negotiationId && EFFECTS.has(row[2]))
    .sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0);
  const expected = trace.terminal === 'RESOURCE_COMMITTED' ?
    ['RESERVATION_CREATED', 'COMMIT_APPLIED'] : ['RESOURCE_REJECTED'];
  assert(equal(effects.map(row => row[2]), expected), 'selected resource effect sequence/multiset differs');
  effects.forEach((row, index) => {
    if (index > 0) assert(effects[index - 1][0] < row[0] && effects[index - 1][1] <= row[1],
      'resource event order or server timestamp regresses');
  });
  if (trace.terminal === 'RESOURCE_COMMITTED') {
    assert(selected[10] && equal(decode(effects[0][4]), {cpuMilli: selected[5],
      bandwidthKbps: selected[6], leaseUntilServerNs: selected[10], epoch: selected[9]}) &&
      equal(decode(effects[1][4]), {reservationId: selected[7], fencingToken: selected[8]}),
    'selected resource event details differ from allocation');
  } else {
    assert(selected[5] === 0 && selected[6] === 0 && selected[7] === null &&
      selected[13] === null && selected[16] === null &&
      equal(decode(effects[0][4]), {reason: decision.reason}), 'selected rejection effects differ');
  }
  return {used: {cpuMilli: Number(usedCpu), bandwidthKbps: Number(usedBw)},
    resourceEpoch: meta[5], durableReceiptCount: receiptCount,
    selectedEffectEvents: expected, integerAccumulation: 'EXACT_BIGINT'};
}

function auditBundle(raw, externalDigest = null) {
  const result = {...v1.auditBundle(raw, externalDigest),
    acceptanceScope: 'BUNDLE_WIRE_IDENTITY_MANIFEST_AND_RESOURCE_CORE_V2',
    ledgerGlobalInvariantsReplayed: false, resourceEventOrderReplayed: false,
    resourceCoreReplayed: false, serverClockQualified: false,
    traceToServerTimeBridgeVerified: false, eventTimestampIsEffectLinearization: false};
  if (!result.valid) return result;
  result.valid = false;
  try {
    assert(sha(fs.readFileSync(path.join(__dirname, 'local_evidence_bundle_node_v1.js'))) === V1_SHA,
      'unreviewed v1 Node checker bytes');
    result.resourceSummary = auditResourceRows(parseUniqueIntegerJson(raw));
    result.resourceCoreReplayed = true;
    result.ledgerGlobalInvariantsReplayed = true;
    result.resourceEventOrderReplayed = true;
    result.valid = true;
  } catch (error) { result.errors.push(error.message); }
  return result;
}

if (require.main === module) {
  let size = 0, parts = [];
  process.stdin.on('data', chunk => { size += chunk.length; if (size <= LIMIT) parts.push(chunk); });
  process.stdin.on('end', () => {
    const result = auditBundle(size > LIMIT ? Buffer.alloc(LIMIT + 1) : Buffer.concat(parts), process.argv[2] || null);
    process.stdout.write(JSON.stringify(result) + '\n');
    process.exitCode = result.valid ? 0 : 1;
  });
}
module.exports = {auditBundle};
