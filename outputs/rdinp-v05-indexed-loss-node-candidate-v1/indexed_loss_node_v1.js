'use strict';

// Independent finite indexed loss join. No Python process, crypto or runtime clocks.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const ROOT = path.resolve(__dirname, '../..'), V05 = 'outputs/6g-rdinp-v0.5-reliability-candidate/';
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');
const assert = (ok, reason) => { if (!ok) throw new Error(reason); };
const FLOW_PATH = 'outputs/rdinp-v05-negotiation-flow-node-candidate-v1/negotiation_flow_node_v1.js';
const FLOW_PY_PIN = '2abeb43b3e5bb5a7f3b20843aa515b8873a2e6c47606b01f133ceab71785c789';
const LOSS_PINS = {
  'bidirectional_exchange_loss_binding.py': '29ffa3181daf90d5fb75250802e480b366968e21678be78f995dff95b7e1fbd2',
  'request_loss_egress_binding.py': 'bdedb7a892f06732090a4b7d86ebf7b7ba20ad29be06deae789f3ec25cd2f591',
  'loss_stream_scope.py': '3b2362c086fe0ce17e6bcd178592394338f3d1a92bd94a46379362c41d77a819',
  'negotiation_trace_transcript.py': '1e1c1e1445cbfaf80727fcef3645cfbc17aab336bc11d8f4d7289a4836234465',
  'negotiation_terminal_trace.py': '4d4283ac797ab0a33cf7b89f8a77b7daf8dc3834585bd0a5e2b90f71ebc9d2b3',
};
// Python hashes are preserved common-contract references, not executable Node dependencies.
const PINS = {
  [FLOW_PATH]: '234656195357b0beaf92fbc61eeeb7490f36040aa61ffc8124fc7b819f865399',
  'outputs/rdinp-v05-indexed-flow-loss-candidate-v1/indexed_flow_loss_v1.py': '478b903b4f288b6a1ffaff1ac8a6130fa672ab562e4474e0e9fb1e654dc2c6d4',
  'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation_flow_v1.py': FLOW_PY_PIN,
  'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation-flow.schema.json': '2e0a77632b72d27934637b880c3fe6ed06d6c13a71884f6c2c74ce4d432b9214',
  'outputs/rdinp-v05-phase-flow-link-candidate-v1/phase_flow_link_v1.py': '0978f7b882547c0d7b113e653bb38057be455be13ecea985c8d8521b2a5c25c4',
  [V05+'negotiation_message.py']: '7434d478e9227af6356af430e1691421094fab0f3a3508be774c17e3ec40c370',
  [V05+'negotiation-message.schema.json']: 'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd',
  [V05+'negotiation_phase_plan.py']: 'dce0a83e3601036bf7d68d4a90822dd20c59fb9893fb79285a5d30552d14ee01',
  [V05+'roundtrip_reliability.py']: 'b5afd990f2e3d3f6543332c4b096a82255b36407bb3f7e11e93eb10d3bc9e169',
  [V05+'jcs_integer_profile.py']: 'c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f',
  'outputs/rdinp-v05-phase-flow-node-candidate-v1/phase_flow_node_v1.js': '4a6be6e8142cbf0a7d5e87e32b1ef181c7bc96b6a572f03d8632502cae3a5b3b',
  [V05+'local_evidence_bundle_node_v1.js']: '4888e751bb4206ec7f86364414d7f10a0b5fa3e7f93903330ab14d4984da4f6f',
  [V05+'negotiation_message_schema_node_v1.js']: 'd1079c4bcbb8d73f4fe911f42ef19a4d45f54505287da5148efcedf23547dba4',
  [V05+'tests/phase_plan_node_audit.js']: 'fb3fb08dd9a0fcfc4782bbbd0bffb4903ab3264d7176428c3a968e6ab4b635dc',
  ...Object.fromEntries(Object.entries(LOSS_PINS).map(([name,pin]) => [V05+name,pin])),
};
function checkPins() {
  for (const [file,pin] of Object.entries(PINS)) assert(sha(fs.readFileSync(path.join(ROOT,file))) === pin, 'preserved dependency pin drift: '+file);
}
checkPins(); // Before loading reused Node utilities.
const flowAPI = require(path.join(ROOT,FLOW_PATH));
const {parseUniqueIntegerJson: parse} = require(path.join(ROOT,V05+'local_evidence_bundle_node_v1.js'));
const Q = 'SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED';
const PLAN_PIN = 'c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb';
const FALSE = [...flowAPI.FALSE,'lossObservationProvenanceVerified','futureLossBoundQualified'];
function closed(value,keys) {
  return value !== null && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value,key));
}
function exactB64(value,max) {
  assert(typeof value === 'string' && value.length > 0 && value.length <= 4*Math.ceil(max/3),'bounded canonical base64 required');
  const raw = Buffer.from(value,'base64');
  assert(raw.length > 0 && raw.length <= max && raw.toString('base64') === value,'exact canonical bounded bytes required');
  return raw;
}
function bits(value,size,label) {
  assert(Array.isArray(value) && value.length === size && value.every(x => typeof x === 'boolean'),'one strict boolean '+label+' per supplied egress required');
  return value;
}
function maxRun(drops) {
  let current=0, maximum=0;
  for (const dropped of drops) { current=dropped ? current+1 : 0; maximum=Math.max(maximum,current); }
  return maximum;
}
// All messages are already validated by Node flow; these are one exact phase/operation/direction.
// Hence aggregate, operation and phase subsequences coincide in this supplied finite scope.
function scope(messages,drops,direction,policy) {
  const first=messages[0], run=maxRun(drops), distinct=new Set(messages.map(m => direction === 'REQUEST' ? m.messageAttempt : m.responseToAttempt)).size;
  const bound=policy[direction === 'REQUEST' ? 'requestLossBurstBound' : 'responseLossBurstBound'];
  return {candidateOnly:true,planTrustVerified:false,planSha256:PLAN_PIN,captureProvenanceVerified:false,
    requestResponseCorrelationVerified:false,futureLossBoundQualified:false,hostQualified:false,
    negotiationId:first.negotiationId,operationId:first.operationId,phaseId:first.phaseId,direction,
    registeredBurstBound:bound,registeredMaxAttempts:policy.maxAttempts,aggregateDirectionMaxConsecutiveLoss:run,
    operationDirectionMaxConsecutiveLoss:run,phaseDirectionMaxConsecutiveLoss:run,phaseDirectionBoundHeldInGivenTrace:run<=bound,
    actualSendCount:messages.length,distinctAttemptCount:distinct,additionalSameAttemptSends:messages.length-distinct,
    deliveredSendCount:drops.filter(x => !x).length};
}
// Preserved output shape generated independently here; never calls original Python loss helpers.
function phaseLoss(plan,requests,qdrops,responses,rdrops) {
  const qmessages=requests.map(parse), rmessages=responses.map(parse);
  const policy=plan.phases.find(p => p.phaseId === qmessages[0].phaseId);
  const requestScope=scope(qmessages,qdrops,'REQUEST',policy),responseScope=scope(rmessages,rdrops,'RESPONSE',policy);
  Object.assign(requestScope,{requestEgressBindingVerified:true,requestWireSha256:requests.map(sha),
    lossObservationProvenanceVerified:false,signatureVerified:false,fullProtocolQualified:false});
  return {valid:true,requestScope,responseScope,requestBoundHeldInGivenTrace:requestScope.phaseDirectionBoundHeldInGivenTrace,
    responseBoundHeldInGivenTrace:responseScope.phaseDirectionBoundHeldInGivenTrace,deliveredRequestCount:qdrops.filter(x => !x).length,
    generatedResponseCount:responses.length,observedLogicalDatagrams:requests.length+responses.length,
    withinRegistered2ABudget:requests.length+responses.length<=2*policy.maxAttempts,responseWireSha256:responses.map(sha),
    requestArrivalResponseBindingVerified:true,captureProvenanceVerified:false,lossObservationProvenanceVerified:false,
    signatureVerified:false,deadlineVerified:false,futureLossBoundQualified:false,fullProtocolQualified:false};
}
function auditIndexedFlowLossBytes(planRaw,flowRaw,lossRaw,expectedPlanSha256,expectedFlowSha256,expectedLossSha256) {
  const out=Object.fromEntries(FALSE.map(key => [key,false]));
  Object.assign(out,{recordVersion:'RDINP-V05-INDEXED-FLOW-LOSS-AUDIT-V1-CANDIDATE',qualificationStatus:Q,
    indexedFlowLossAuditValid:false,selectedEventDeliveryConsistent:false,suppliedNoDuplicationProfileConsistent:false,errors:[]});
  try {
    checkPins();
    for (const [raw,digest,limit] of [[planRaw,expectedPlanSha256,16777216],[flowRaw,expectedFlowSha256,67108864],[lossRaw,expectedLossSha256,1048576]]) {
      assert(Buffer.isBuffer(raw) && raw.length>0 && raw.length<=limit,'bounded exact source bytes required');
      assert(typeof digest === 'string' && sha(raw) === digest,'external source digest mismatch');
    }
    assert(expectedPlanSha256 === PLAN_PIN,'unreviewed phase-plan generation');
    const record=parse(lossRaw);
    assert(closed(record,['recordVersion','qualificationStatus','sourcePhasePlanSha256','negotiationFlowSha256','phases']),'exact closed loss-record fields required');
    assert(record.recordVersion === 'RDINP-V05-INDEXED-FLOW-LOSS-V1-CANDIDATE' && record.qualificationStatus === Q &&
      record.sourcePhasePlanSha256 === PLAN_PIN && record.negotiationFlowSha256 === expectedFlowSha256,'fixed candidate loss context required');
    const flowAudit=flowAPI.auditNegotiationFlowBytes(planRaw,flowRaw,expectedPlanSha256,expectedFlowSha256);
    assert(flowAudit.negotiationFlowAuditValid,'negotiation flow rejected: '+flowAudit.errors.join('; '));
    const flow=parse(flowRaw),plan=parse(planRaw);
    assert(Array.isArray(record.phases) && record.phases.length === flow.phases.length,'one ordered loss row per provided negotiation phase required');
    const audits=[],joined=[];
    for (const [ordinal,phaseRow] of flow.phases.entries()) {
      const lossRow=record.phases[ordinal],selected=flowAudit.selectedPairWireRows[ordinal];
      assert(closed(lossRow,['phaseId','requestDropped','responseDropped']),'exact closed phase-loss fields required');
      assert(lossRow.phaseId === phaseRow.phaseId,'loss phase order mismatch');
      const phase=parse(exactB64(phaseRow.flowBase64,16777216));
      const requests=phase.initiatorEgress.map(x => exactB64(x,131072)),mappings=phase.arrivalResponseMappings,sends=phase.responderEgress;
      const qdrops=bits(lossRow.requestDropped,requests.length,'requestDropped'),rdrops=bits(lossRow.responseDropped,sends.length,'responseDropped');
      const arrivalIndices=requests.map(() => []);
      mappings.forEach((arrival,index) => arrivalIndices[arrival.sourceEgressIndex].push(index));
      qdrops.forEach((dropped,index) => assert(arrivalIndices[index].length === (dropped?0:1),'request event index delivery differs from no-duplication arrival count'));
      const responses=[],responseRows=[];
      sends.forEach((send,index) => {
        const arrival=mappings[send.sourceArrivalIndex],response=exactB64(send.responseBase64,131072);
        responses.push(response);
        responseRows.push({responseEgressIndex:index,sourceArrivalIndex:send.sourceArrivalIndex,
          sourceRequestEgressIndex:arrival.sourceEgressIndex,responseWireSha256:sha(response),dropped:rdrops[index]});
      });
      const audit=phaseLoss(plan,requests,qdrops,responses,rdrops);
      assert(!rdrops[selected.selectedResponseEgressIndex],'selected response event index is reported dropped');
      audits.push(audit);
      joined.push({phaseIndex:ordinal,phaseId:phaseRow.phaseId,selectedArrivalIndex:selected.selectedArrivalIndex,
        selectedResponseEgressIndex:selected.selectedResponseEgressIndex,
        requestEventRows:requests.map((raw,index) => ({requestEgressIndex:index,requestWireSha256:sha(raw),dropped:qdrops[index],arrivalIndices:arrivalIndices[index]})),
        responseEventRows:responseRows});
    }
    Object.assign(out,{indexedFlowLossAuditValid:true,selectedEventDeliveryConsistent:true,suppliedNoDuplicationProfileConsistent:true,
      requestLossBoundsHeldInGivenTrace:audits.every(a => a.requestBoundHeldInGivenTrace),responseLossBoundsHeldInGivenTrace:audits.every(a => a.responseBoundHeldInGivenTrace),
      structuralTranscriptTerminal:flowAudit.structuralTranscriptTerminal,phaseEventJoins:joined,
      originalPhaseLossAudits:audits,originalNegotiationFlowAudit:flowAudit,
      sourceBindings:{phasePlanSha256:expectedPlanSha256,negotiationFlowSha256:expectedFlowSha256,indexedLossRecordSha256:expectedLossSha256,
        negotiationFlowAuditorSha256:FLOW_PY_PIN,originalLossDependencySha256:LOSS_PINS},finiteCallerObservationOnly:true});
  } catch (error) { out.errors=[String(error.message)]; }
  return out;
}
function cliBytes(raw) {
  assert(Buffer.isBuffer(raw) && raw.length<=134217728,'bounded CLI bytes required');
  const input=parse(raw);
  assert(closed(input,['planBase64','flowBase64','lossBase64','expectedPlanSha256','expectedFlowSha256','expectedLossSha256']),'closed six-field CLI input required');
  return auditIndexedFlowLossBytes(exactB64(input.planBase64,16777216),exactB64(input.flowBase64,67108864),exactB64(input.lossBase64,1048576),
    input.expectedPlanSha256,input.expectedFlowSha256,input.expectedLossSha256);
}
module.exports={auditIndexedFlowLossBytes,cliBytes,FALSE,PINS};
if (require.main === module) {
  try { process.stdout.write(JSON.stringify(cliBytes(fs.readFileSync(0)))+'\n'); }
  catch (error) { process.stderr.write(String(error.message)+'\n');process.exitCode=2; }
}
