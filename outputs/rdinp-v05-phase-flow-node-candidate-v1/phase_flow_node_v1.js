'use strict';

// Independent join/history/pair implementation. No Python process or signature check.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const V05 = path.resolve(__dirname, '../6g-rdinp-v0.5-reliability-candidate');
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const assert = (ok, reason) => { if (!ok) throw new Error(reason); };
const Q = 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED';
const PLAN_PIN = 'c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb';
// Preserved shared contract references, NOT sources executed by this implementation.
const CONTRACT_PINS = {
  'negotiation_message.py': '7434d478e9227af6356af430e1691421094fab0f3a3508be774c17e3ec40c370',
  'negotiation-message.schema.json': 'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd',
  'negotiation_phase_plan.py': 'dce0a83e3601036bf7d68d4a90822dd20c59fb9893fb79285a5d30552d14ee01',
  'roundtrip_reliability.py': 'b5afd990f2e3d3f6543332c4b096a82255b36407bb3f7e11e93eb10d3bc9e169',
  'jcs_integer_profile.py': 'c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f',
};
const NODE_PINS = {
  'local_evidence_bundle_node_v1.js': '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f',
  'negotiation_message_schema_node_v1.js': 'd1079c4bcbb8d73f4fe911f42ef19a4d45f54505287da5148efcedf23547dba4',
  'tests/phase_plan_node_audit.js': 'fb3fb08dd9a0fcfc4782bbbd0bffb4903ab3264d7176428c3a968e6ab4b635dc',
};
function checkPins() {
  for (const [file, pin] of Object.entries({...CONTRACT_PINS, ...NODE_PINS})) {
    assert(sha(fs.readFileSync(path.join(V05, file))) === pin, 'preserved dependency pin drift: ' + file);
  }
}
checkPins(); // Before loading reused implementation dependencies.
const {parseUniqueIntegerJson: parse, canonicalize} = require(path.join(V05, 'local_evidence_bundle_node_v1.js'));
const {auditMessageBytes} = require(path.join(V05, 'negotiation_message_schema_node_v1.js'));
const {validatePlan} = require(path.join(V05, 'tests/phase_plan_node_audit.js'));
const FALSE = ['captureProvenanceVerified', 'captureCompletenessVerified', 'requestIngressVerified',
  'requestEgressVerified', 'responseEgressVerified', 'signatureVerified', 'deadlineVerified',
  'resourceEffectsVerified', 'executionAuthenticated', 'hostTimingQualified', 'fullProtocolQualified',
  'parametersFrozen', 'formalHostRunAllowed'];
const STABLE = ['protocol', 'version', 'messageType', 'negotiationId', 'intentId', 'requestId',
  'operationId', 'compositionProfileDigest', 'phasePlanSha256', 'sender', 'recipient', 'body'];
const fields = value => value !== null && typeof value === 'object' && !Array.isArray(value);
function closed(value, keys) {
  return fields(value) && Object.keys(value).length === keys.length &&
    keys.every(key => Object.prototype.hasOwnProperty.call(value, key));
}
function exactB64(value, max = 131072) {
  assert(typeof value === 'string' && value.length > 0 && value.length <= 4 * Math.ceil(max / 3),
    'bounded canonical base64 required');
  const raw = Buffer.from(value, 'base64');
  assert(raw.length > 0 && raw.length <= max && raw.toString('base64') === value,
    'exact canonical bounded bytes required');
  return raw;
}
function index(value, size, label) {
  assert(Number.isSafeInteger(value) && value >= 0 && value < size, label + ' must be an existing event index');
  return value;
}
const stable = value => Object.fromEntries(STABLE.map(key => [key, value[key]]));
function message(raw, schema) {
  const audit = auditMessageBytes(raw, schema);
  assert(audit.valid, 'message Schema rejected: ' + audit.errors.join('; '));
  return parse(raw);
}
function responseDigest(response) {
  const decision = response.messageType === 'INTENT_DECISION';
  assert(decision || response.messageType === 'COMMIT_RECEIPT', 'not a response message');
  const preimage = stable(response);
  preimage.body = {...response.body};
  delete preimage.body[decision ? 'decisionDigest' : 'receiptDigest'];
  return sha(Buffer.concat([Buffer.from(decision ? 'RDINP-DECISION-V0.5-CANDIDATE\0' :
    'RDINP-RECEIPT-V0.5-CANDIDATE\0', 'ascii'), canonicalize(preimage)]));
}
function history(sends, plan, schema) {
  const policies = new Map(plan.phases.map(p => [p.phaseId, p]));
  const attempts = new Map(), ids = new Set(), nonces = new Set(), signatures = new Set();
  let first = null, firstStable = null, previous = 0;
  for (const raw of sends) {
    const req = message(raw, schema), policy = policies.get(req.phaseId);
    assert(policy && req.messageType === policy.requestType, 'request family not in phase plan');
    assert(req.phasePlanSha256 === PLAN_PIN, 'request plan binding mismatch');
    assert(req.sender.agentId !== req.recipient.agentId, 'one agent in both roles');
    if (first === null) { first = req; firstStable = canonicalize(stable(req)); }
    assert(req.phaseId === first.phaseId, 'request history changes phase');
    assert(canonicalize(stable(req)).equals(firstStable), 'request history changes stable logical request');
    const attempt = req.messageAttempt;
    assert(attempt <= policy.maxAttempts, 'request exceeds attempt cap');
    assert(attempt >= previous, 'request history regresses attempt order'); previous = attempt;
    if (attempts.has(attempt)) {
      assert(raw.equals(attempts.get(attempt)), 'same attempt changes exact bytes');
      continue;
    }
    assert(attempt === attempts.size + 1, 'gap in request attempt history');
    for (const [value, seen] of [[req.messageId, ids], [req.signature.nonce, nonces], [req.signature.value, signatures]]) {
      assert(!seen.has(value), 'new attempt reuses messageId, nonce or signature'); seen.add(value);
    }
    attempts.set(attempt, raw);
  }
  const policy = policies.get(first.phaseId);
  assert(sends.length <= policy.maxAttempts, 'actual supplied request datagrams exceed phase cap');
  return {first, policy, distinctAttempts: attempts.size};
}
function pair(reqRaw, resRaw, policy, schema) {
  const req = message(reqRaw, schema), res = message(resRaw, schema);
  assert(req.messageType === policy.requestType && res.messageType === policy.responseType, 'pair family mismatch');
  assert(req.phaseId === policy.phaseId && res.phaseId === req.phaseId, 'pair phase mismatch');
  assert(req.messageAttempt <= policy.maxAttempts && res.responseToAttempt === req.messageAttempt, 'pair attempt binding mismatch');
  const digestField = res.messageType === 'INTENT_DECISION' ? 'decisionDigest' : 'receiptDigest';
  assert(res.body[digestField] === responseDigest(res), 'stable response digest mismatch');
  assert(res.requestPayloadSha256 === sha(canonicalize(req)), 'response does not bind signed request JCS');
  assert(req.phasePlanSha256 === PLAN_PIN, 'pair plan binding mismatch');
  for (const key of ['protocol', 'version', 'negotiationId', 'intentId', 'requestId', 'operationId',
    'compositionProfileDigest', 'phasePlanSha256']) assert(req[key] === res[key], 'pair identity mismatch: ' + key);
  // Identity objects currently have one closed agentId field in the pinned Schema.
  assert(canonicalize(req.sender).equals(canonicalize(res.recipient)) &&
    canonicalize(req.recipient).equals(canonicalize(res.sender)), 'pair roles not reversed');
  assert(req.sender.agentId !== req.recipient.agentId, 'one agent in both roles');
  assert(req.messageId !== res.messageId, 'pair reuses messageId');
  assert(req.signature.nonce !== res.signature.nonce, 'pair reuses nonce');
}
function auditPhaseFlowBytes(planRaw, flowRaw, expectedPlanSha256, expectedFlowSha256) {
  const out = Object.fromEntries(FALSE.map(key => [key, false]));
  Object.assign(out, {recordVersion: 'RDINP-V05-PHASE-FLOW-AUDIT-V1-CANDIDATE', qualificationStatus: Q,
    flowAuditValid: false, callerSuppliedThreeStreamBindingValid: false, errors: []});
  try {
    checkPins();
    for (const [raw, digest] of [[planRaw, expectedPlanSha256], [flowRaw, expectedFlowSha256]]) {
      assert(Buffer.isBuffer(raw) && raw.length > 0 && raw.length <= 16777216, 'bounded exact flow/plan bytes required');
      assert(typeof digest === 'string' && digest === sha(raw), 'external source digest mismatch');
    }
    assert(expectedPlanSha256 === PLAN_PIN, 'unreviewed phase-plan generation');
    const plan = parse(planRaw), flow = parse(flowRaw);
    const checked = validatePlan(plan); assert(checked.errors.length === 0, 'phase plan rejected');
    assert(closed(flow, ['recordVersion', 'qualificationStatus', 'sourcePhasePlanSha256', 'initiatorEgress',
      'arrivalResponseMappings', 'responderEgress']), 'exact closed flow fields required');
    assert(flow.recordVersion === 'RDINP-V05-PHASE-FLOW-V1-CANDIDATE' && flow.qualificationStatus === Q &&
      flow.sourcePhasePlanSha256 === PLAN_PIN, 'fixed candidate flow context required');
    for (const key of ['initiatorEgress', 'arrivalResponseMappings', 'responderEgress'])
      assert(Array.isArray(flow[key]) && flow[key].length >= 1 && flow[key].length <= 289, 'nonempty bounded ' + key + ' required');
    const schema = fs.readFileSync(path.join(V05, 'negotiation-message.schema.json'));
    const sends = flow.initiatorEgress.map(value => exactB64(value));
    const {first, policy, distinctAttempts} = history(sends, plan, schema);
    const arrivals = [], rows = [];
    for (const [ordinal, row] of flow.arrivalResponseMappings.entries()) {
      assert(closed(row, ['sourceEgressIndex', 'requestBase64', 'responseBase64']), 'closed arrival mapping required');
      const source = index(row.sourceEgressIndex, sends.length, 'sourceEgressIndex');
      const req = exactB64(row.requestBase64), res = exactB64(row.responseBase64);
      assert(req.equals(sends[source]), 'arrival bytes do not match indexed request egress');
      pair(req, res, policy, schema); arrivals.push(res);
      rows.push({arrivalIndex: ordinal, sourceEgressIndex: source, requestWireSha256: sha(req), responseWireSha256: sha(res)});
    }
    assert(arrivals.length <= policy.maxAttempts, 'arrived request count exceeds phase cap');
    const sources = new Set(), egressRows = [];
    for (const [ordinal, row] of flow.responderEgress.entries()) {
      assert(closed(row, ['sourceArrivalIndex', 'responseBase64']), 'closed responder egress row required');
      const source = index(row.sourceArrivalIndex, arrivals.length, 'sourceArrivalIndex');
      assert(!sources.has(source), 'more than one response egress for an arrival');
      const raw = exactB64(row.responseBase64);
      assert(raw.equals(arrivals[source]), 'response egress bytes do not match indexed arrival response');
      sources.add(source); egressRows.push({responseEgressIndex: ordinal, sourceArrivalIndex: source, responseWireSha256: sha(raw)});
    }
    assert(sources.size === arrivals.length, 'arrival lacks supplied responder egress');
    const datagrams = sends.length + egressRows.length;
    assert(datagrams <= 2 * policy.maxAttempts, 'supplied endpoint datagrams exceed phase budget');
    const scopeKeys = ['negotiationId', 'intentId', 'requestId', 'operationId', 'phaseId',
      'compositionProfileDigest', 'phasePlanSha256', 'sender', 'recipient'];
    Object.assign(out, {flowAuditValid: true, callerSuppliedThreeStreamBindingValid: true,
      sourceBindings: {phasePlanSha256: sha(planRaw), flowSha256: sha(flowRaw), messageAuditorSha256: CONTRACT_PINS['negotiation_message.py']},
      auditorDependencySha256: {...CONTRACT_PINS}, operationScope: Object.fromEntries(scopeKeys.map(key => [key, first[key]])),
      requestEgressCount: sends.length, distinctAttempts, suppliedArrivalCount: arrivals.length, responseEgressCount: egressRows.length,
      suppliedEndpointDatagrams: datagrams, candidatePhaseDatagramBudget: 2 * policy.maxAttempts,
      arrivalToRequestAndResponseWireRows: rows, responseEgressWireRows: egressRows, requestEgressWireSha256: sends.map(sha),
      repeatedArrivalsAreDistinctEntries: true, wireBytesAreNotRequestJcsDigest: true});
  } catch (error) { out.errors = [String(error.message)]; }
  return out;
}
function cliBytes(raw) {
  const input = parse(raw);
  assert(closed(input, ['planBase64', 'flowBase64', 'expectedPlanSha256', 'expectedFlowSha256']), 'closed four-field CLI input required');
  return auditPhaseFlowBytes(exactB64(input.planBase64, 16777216), exactB64(input.flowBase64, 16777216),
    input.expectedPlanSha256, input.expectedFlowSha256);
}
module.exports = {auditPhaseFlowBytes, cliBytes, FALSE, NODE_PINS, CONTRACT_PINS};
if (require.main === module) {
  try { process.stdout.write(JSON.stringify(cliBytes(fs.readFileSync(0))) + '\n'); }
  catch (error) { process.stderr.write(String(error.message) + '\n'); process.exitCode = 2; }
}
