'use strict';

// Independent multi-phase semantics and joins. No Python process and no crypto verification.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const ROOT = path.resolve(__dirname, '../..');
const V05 = 'outputs/6g-rdinp-v0.5-reliability-candidate/';
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const assert = (ok, reason) => { if (!ok) throw new Error(reason); };
const Q = 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED';
const PLAN_PIN = 'c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb';
const SCHEMA_PATH = 'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation-flow.schema.json';
const SCHEMA_PIN = '2e0a77632b72d27934637b880c3fe6ed06d6c13a71884f6c2c74ce4d432b9214';
const PHASE_PY_PIN = '0978f7b882547c0d7b113e653bb38057be455be13ecea985c8d8521b2a5c25c4';
const MESSAGE_PY_PIN = '7434d478e9227af6356af430e1691421094fab0f3a3508be774c17e3ec40c370';
// Read-only common contract references; not sources executed by Node.
const CONTRACT_PINS = {
  [SCHEMA_PATH]: SCHEMA_PIN,
  'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation_flow_v1.py': '2abeb43b3e5bb5a7f3b20843aa515b8873a2e6c47606b01f133ceab71785c789',
  'outputs/rdinp-v05-phase-flow-link-candidate-v1/phase_flow_link_v1.py': PHASE_PY_PIN,
  [V05+'negotiation_message.py']: MESSAGE_PY_PIN,
  [V05+'negotiation-message.schema.json']: 'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd',
  [V05+'negotiation_phase_plan.py']: 'dce0a83e3601036bf7d68d4a90822dd20c59fb9893fb79285a5d30552d14ee01',
  [V05+'roundtrip_reliability.py']: 'b5afd990f2e3d3f6543332c4b096a82255b36407bb3f7e11e93eb10d3bc9e169',
  [V05+'jcs_integer_profile.py']: 'c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f',
};
const NODE_PINS = {
  'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js': '4a6be6e8142cbf0a7d5e87e32b1ef181c7bc96b6a572f03d8632502cae3a5b3b',
  [V05+'local_evidence_bundle_node_v1.js']: '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f',
  [V05+'negotiation_message_schema_node_v1.js']: 'd1079c4bcbb8d73f4fe911f42ef19a4d45f54505287da5148efcedf23547dba4',
  [V05+'tests/phase_plan_node_audit.js']: 'fb3fb08dd9a0fcfc4782bbbd0bffb4903ab3264d7176428c3a968e6ab4b635dc',
};
function checkPins() {
  let schemaRaw;
  for (const [file, pin] of Object.entries({...CONTRACT_PINS, ...NODE_PINS})) {
    const raw = fs.readFileSync(path.join(ROOT, file));
    assert(sha(raw) === pin, 'preserved dependency pin drift: ' + file);
    if (file === SCHEMA_PATH) schemaRaw = raw;
  }
  return schemaRaw;
}
checkPins(); // Before loading reused Node utilities.
const phase = require(path.join(ROOT, 'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js'));
const {parseUniqueIntegerJson: parse, canonicalize} = require(path.join(ROOT, V05+'local_evidence_bundle_node_v1.js'));
const FALSE = [...phase.FALSE, 'terminalKnowledgeVerified', 'resourceLedgerJoined',
  'networkLossBoundQualified', 'responseFreshnessAcrossAllMessagesVerified'];
const PHASES = ['INTENT_INITIAL', 'INTENT_REPLAY', 'COMMIT_INITIAL', 'COMMIT_REPLAY'];
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const equal = (a, b) => canonicalize(a).equals(canonicalize(b));
function closed(value, keys) {
  return object(value) && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}
function exactB64(value, max) {
  assert(typeof value === 'string' && value.length > 0 && value.length <= 4*Math.ceil(max/3), 'bounded canonical base64 required');
  const raw = Buffer.from(value, 'base64');
  assert(raw.length > 0 && raw.length <= max && raw.toString('base64') === value, 'exact canonical bounded bytes required');
  return raw;
}

// Every keyword in the exact pinned candidate record Schema. Not a general Draft 2020-12 engine.
const KEYWORDS = new Set(['$schema', 'title', 'type', 'additionalProperties', 'required', 'properties',
  'const', 'enum', 'items', 'minItems', 'maxItems', 'minLength', 'maxLength', 'pattern', 'minimum', 'maximum']);
function inspectSchema(node) {
  for (const key of Object.keys(node)) assert(KEYWORDS.has(key), 'unsupported Schema keyword: ' + key);
  if (node.properties) Object.values(node.properties).forEach(inspectSchema);
  if (node.items) inspectSchema(node.items);
}
function validate(value, node, label = '$') {
  if (node.type) {
    const types = {object: object(value), array: Array.isArray(value), string: typeof value === 'string',
      integer: typeof value === 'number' && Number.isSafeInteger(value)};
    assert(types[node.type], label+' wrong type');
  }
  if (Object.hasOwn(node, 'const')) assert(equal(value, node.const), label+' wrong const');
  if (node.enum) assert(node.enum.some(item => equal(value, item)), label+' wrong enum');
  if (node.required) for (const key of node.required) assert(Object.hasOwn(value, key), label+' missing '+key);
  if (object(value)) {
    const properties = node.properties || {};
    for (const key of Object.keys(value)) {
      if (Object.hasOwn(properties, key)) validate(value[key], properties[key], label+'.'+key);
      else assert(node.additionalProperties !== false, label+' extra property');
    }
  }
  if (Array.isArray(value)) {
    if (node.minItems !== undefined) assert(value.length >= node.minItems, label+' minItems');
    if (node.maxItems !== undefined) assert(value.length <= node.maxItems, label+' maxItems');
    if (node.items) value.forEach((item, index) => validate(item, node.items, label+'['+index+']'));
  }
  if (typeof value === 'string') {
    const length = Array.from(value).length;
    if (node.minLength !== undefined) assert(length >= node.minLength, label+' minLength');
    if (node.maxLength !== undefined) assert(length <= node.maxLength, label+' maxLength');
    // Absolute end, without JS '$' accepting a trailing line terminator.
    if (node.pattern !== undefined) assert(new RegExp(node.pattern.replace(/\$$/, '(?![\\s\\S])'), 'u').test(value), label+' pattern');
  }
  if (typeof value === 'number') {
    if (node.minimum !== undefined) assert(value >= node.minimum, label+' minimum');
    if (node.maximum !== undefined) assert(value <= node.maximum, label+' maximum');
  }
}

// Inputs have passed independent Node phase/pair checks. This layer independently checks cross-phase semantics.
function completeTranscript(messages) {
  assert(messages.length === 2 || messages.length === 4, 'complete transcript shape');
  const first = messages[0][0], ids = [], nonces = [];
  messages.forEach(([req, res], index) => {
    assert(req.phaseId === PHASES[index], 'complete transcript phase order');
    for (const key of ['negotiationId', 'intentId', 'compositionProfileDigest', 'sender', 'recipient'])
      assert(equal(req[key], first[key]), 'cross-phase negotiation, profile or participant changed');
    ids.push(req.messageId, res.messageId); nonces.push(req.signature.nonce, res.signature.nonce);
  });
  assert(new Set(ids).size === ids.length && new Set(nonces).size === nonces.length, 'selected cross-phase messageId or nonce reused');
  for (const key of ['requestId', 'operationId', 'body']) assert(equal(first[key], messages[1][0][key]), 'INTENT replay changed request');
  const offer = messages[0][1].body;
  assert(equal(offer, messages[1][1].body), 'INTENT replay changed business response');
  let terminal;
  if (offer.status === 'RESOURCE_REJECTED') {
    assert(messages.length === 2, 'rejected intent must not enter COMMIT'); terminal = 'RESOURCE_REJECTED';
  } else {
    assert(offer.status === 'RESOURCE_OFFER' && messages.length === 4, 'OFFER requires two COMMIT exchanges');
    const [commit, receipt] = messages[2], [replay, replayReceipt] = messages[3];
    for (const key of ['requestId', 'operationId', 'body']) assert(equal(commit[key], replay[key]), 'COMMIT replay changed request');
    assert(commit.operationId !== first.operationId && commit.requestId !== first.requestId, 'COMMIT must use distinct operation and request');
    for (const key of ['reservationId', 'resourceEpoch', 'fencingToken', 'decisionDigest'])
      assert(equal(commit.body[key], offer[key]), 'COMMIT not bound to replay-confirmed OFFER');
    assert(equal(receipt.body, replayReceipt.body), 'COMMIT replay changed receipt');
    for (const key of ['reservationId', 'fencingToken', 'decisionDigest'])
      assert(equal(receipt.body[key], commit.body[key]), 'receipt not bound to request');
    assert(receipt.body.status !== 'COMMIT_NOT_APPLIED', 'non-application receipt is recovery evidence, not a timely terminal');
    assert(receipt.body.acceptedResourceEpoch === commit.body.resourceEpoch, 'receipt accepted different resource epoch');
    terminal = 'RESOURCE_COMMITTED';
  }
  // Common preserved output contract; this object is generated here, NOT by calling the Python original.
  return {valid: true, errors: [], terminal, signatureVerified: false, deadlineVerified: false,
    resourceEffectsVerified: false, fullProtocolQualified: false};
}
function auditNegotiationFlowBytes(planRaw, recordRaw, expectedPlanSha256, expectedRecordSha256) {
  const out = Object.fromEntries(FALSE.map(key => [key, false]));
  Object.assign(out, {recordVersion: 'RDINP-V05-NEGOTIATION-FLOW-AUDIT-V1-CANDIDATE', qualificationStatus: Q,
    negotiationFlowAuditValid: false, selectedArrivalPairsJoined: false, allSuppliedBusinessResponsesConsistent: false, errors: []});
  try {
    const schemaRaw = checkPins();
    for (const [raw, digest, limit] of [[planRaw, expectedPlanSha256, 16777216], [recordRaw, expectedRecordSha256, 67108864]]) {
      assert(Buffer.isBuffer(raw) && raw.length > 0 && raw.length <= limit, 'bounded exact source bytes required');
      assert(typeof digest === 'string' && sha(raw) === digest, 'external source digest mismatch');
    }
    assert(expectedPlanSha256 === PLAN_PIN, 'unreviewed phase-plan generation');
    const plan = parse(planRaw), record = parse(recordRaw), schema = parse(schemaRaw);
    inspectSchema(schema); validate(record, schema);
    const declared = record.declaredTranscriptTerminal, count = declared === 'RESOURCE_REJECTED' ? 2 : 4;
    assert(record.phases.length === count, 'declared branch requires two rejected or four committed phases');
    const audits = [], messages = [], rows = [];
    for (const [ordinal, row] of record.phases.entries()) {
      assert(row.phaseId === PHASES[ordinal], 'negotiation-flow phase order mismatch');
      const raw = exactB64(row.flowBase64, 16777216);
      assert(sha(raw) === row.flowSha256, 'phase-flow exact source digest mismatch');
      const audit = phase.auditPhaseFlowBytes(planRaw, raw, PLAN_PIN, row.flowSha256);
      assert(audit.flowAuditValid, 'phase-flow rejected: '+audit.errors.join('; '));
      assert(audit.operationScope.phaseId === row.phaseId, 'phase row differs from audited bytes');
      const flow = parse(raw), selected = row.selectedArrivalIndex;
      assert(Number.isSafeInteger(selected) && selected >= 0 && selected < flow.arrivalResponseMappings.length, 'selectedArrivalIndex must name existing event');
      const chosen = flow.arrivalResponseMappings[selected];
      const reqRaw = exactB64(chosen.requestBase64, 131072), resRaw = exactB64(chosen.responseBase64, 131072);
      const req = parse(reqRaw), res = parse(resRaw);
      for (const mapped of flow.arrivalResponseMappings)
        assert(equal(parse(exactB64(mapped.responseBase64, 131072)).body, res.body), 'phase contains conflicting supplied business response bodies');
      messages.push([req, res]); audits.push(audit);
      const egress = flow.responderEgress.findIndex(item => item.sourceArrivalIndex === selected);
      assert(egress >= 0, 'selected arrival has no supplied response egress');
      rows.push({phaseIndex: ordinal, phaseId: row.phaseId, phaseFlowSha256: sha(raw), selectedArrivalIndex: selected,
        selectedResponseEgressIndex: egress, selectedRequestWireSha256: sha(reqRaw), selectedResponseWireSha256: sha(resRaw)});
    }
    const transcript = completeTranscript(messages);
    assert(transcript.terminal === declared, 'declared terminal differs from supplied transcript');
    const requests = audits.reduce((sum, item) => sum+item.requestEgressCount, 0);
    const responses = audits.reduce((sum, item) => sum+item.responseEgressCount, 0);
    const arrivals = audits.reduce((sum, item) => sum+item.suppliedArrivalCount, 0);
    const budget = count === 2 ? plan.rejectMaxWireDatagrams : plan.maxWireDatagrams;
    assert(requests+responses <= budget, 'supplied datagrams exceed branch budget');
    const first = messages[0][0], scopeKeys = ['negotiationId', 'intentId', 'compositionProfileDigest', 'phasePlanSha256', 'sender', 'recipient'];
    const operations = [{family: 'INTENT', requestId: first.requestId, operationId: first.operationId}];
    if (count === 4) operations.push({family: 'COMMIT', requestId: messages[2][0].requestId, operationId: messages[2][0].operationId});
    Object.assign(out, {negotiationFlowAuditValid: true, selectedArrivalPairsJoined: true, allSuppliedBusinessResponsesConsistent: true,
      structuralTranscriptTerminal: transcript.terminal, negotiationScope: Object.fromEntries(scopeKeys.map(key => [key, first[key]])),
      logicalOperations: operations, selectedPairWireRows: rows, suppliedRequestEgressCount: requests, suppliedResponseEgressCount: responses,
      suppliedArrivalCount: arrivals, suppliedEndpointDatagrams: requests+responses, candidateBranchDatagramBudget: budget,
      candidateDeclaredTerminalDeadlineMs: count === 2 ? plan.rejectTerminalDeadlineMs : plan.terminalDeadlineMs,
      candidateDeclaredResourceLeaseMs: plan.resourceLeaseMs, candidateTimingValuesAreNotMeasurements: true,
      sourceBindings: {phasePlanSha256: PLAN_PIN, negotiationFlowSha256: sha(recordRaw), phaseFlowAuditorSha256: PHASE_PY_PIN,
        negotiationFlowSchemaSha256: SCHEMA_PIN, originalMessageAuditorSha256: MESSAGE_PY_PIN},
      phaseAudits: audits, originalCompleteTranscriptAudit: transcript});
  } catch (error) { out.errors = [String(error.message)]; }
  return out;
}
function cliBytes(raw) {
  assert(Buffer.isBuffer(raw) && raw.length <= 134217728, 'bounded CLI bytes required');
  const input = parse(raw);
  assert(closed(input, ['planBase64', 'recordBase64', 'expectedPlanSha256', 'expectedRecordSha256']), 'closed four-field CLI input required');
  return auditNegotiationFlowBytes(exactB64(input.planBase64, 16777216), exactB64(input.recordBase64, 67108864),
    input.expectedPlanSha256, input.expectedRecordSha256);
}
module.exports = {auditNegotiationFlowBytes, cliBytes, FALSE, CONTRACT_PINS, NODE_PINS};
if (require.main === module) {
  try { process.stdout.write(JSON.stringify(cliBytes(fs.readFileSync(0)))+'\n'); }
  catch (error) { process.stderr.write(String(error.message)+'\n'); process.exitCode = 2; }
}
