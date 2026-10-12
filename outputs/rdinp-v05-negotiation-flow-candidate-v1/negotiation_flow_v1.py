"""Compose supplied per-phase three streams with existing two/four-phase message semantics.

Not a terminal latch, capture attestor, crypto verifier, clock oracle or resource ledger.
"""
import base64
import importlib
import sys
from pathlib import Path
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PHASE_SOURCE = ROOT/'outputs/rdinp-v05-phase-flow-link-candidate-v1/phase_flow_link_v1.py'
PHASE_PIN = '0978f7b882547c0d7b113e653bb38057be455be13ecea985c8d8521b2a5c25c4'
SCHEMA_SOURCE = HERE/'negotiation-flow.schema.json'
SCHEMA_PIN = '2e0a77632b72d27934637b880c3fe6ed06d6c13a71884f6c2c74ce4d432b9214'
sys.path.insert(0, str(PHASE_SOURCE.parent))
phase_link = importlib.import_module('phase_flow_link_v1')
if Path(phase_link.__file__).resolve() != PHASE_SOURCE.resolve(): raise ValueError('unexpected phase-flow module origin')
PLAN_PIN = phase_link.PLAN_PIN
Q = phase_link.Q
FALSE = phase_link.FALSE + ('terminalKnowledgeVerified', 'resourceLedgerJoined',
    'networkLossBoundQualified', 'responseFreshnessAcrossAllMessagesVerified')
PHASES = ('INTENT_INITIAL', 'INTENT_REPLAY', 'COMMIT_INITIAL', 'COMMIT_REPLAY')
sha = phase_link.sha
decode = phase_link.decode


def check_dependencies():
    if sha(PHASE_SOURCE.read_bytes()) != PHASE_PIN: raise ValueError('phase-flow source pin drift')
    schema_raw = SCHEMA_SOURCE.read_bytes()
    if sha(schema_raw) != SCHEMA_PIN: raise ValueError('negotiation-flow Schema pin drift')
    phase_link.check_dependencies()
    return schema_raw


def flow_bytes(value):
    if type(value) is not str or not 0 < len(value) <= 22369624: raise ValueError('bounded canonical phase-flow base64 required')
    raw = base64.b64decode(value, validate=True)
    if not 0 < len(raw) <= 16777216 or base64.b64encode(raw).decode() != value:
        raise ValueError('exact canonical bounded phase-flow bytes required')
    return raw


def audit_negotiation_flow_bytes(plan_raw, record_raw, expected_plan_sha256, expected_record_sha256):
    """Four mandatory byte/digest inputs. Successful structure is not actual terminal knowledge."""
    out = dict({field: False for field in FALSE}, recordVersion='RDINP-V05-NEGOTIATION-FLOW-AUDIT-V1-CANDIDATE',
        qualificationStatus=Q, negotiationFlowAuditValid=False, selectedArrivalPairsJoined=False,
        allSuppliedBusinessResponsesConsistent=False, errors=[])
    try:
        schema_raw = check_dependencies()
        for raw, digest, limit in ((plan_raw, expected_plan_sha256, 16777216),
            (record_raw, expected_record_sha256, 67108864)):
            if type(raw) is not bytes or not 0 < len(raw) <= limit: raise ValueError('bounded exact source bytes required')
            if type(digest) is not str or digest != sha(raw): raise ValueError('external source digest mismatch')
        if expected_plan_sha256 != PLAN_PIN: raise ValueError('unreviewed phase-plan generation')
        plan, record = decode(plan_raw), decode(record_raw)
        schema = decode(schema_raw); Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema).iter_errors(record))
        if errors: raise ValueError('closed negotiation-flow Schema rejected: '+errors[0].message)
        declared = record['declaredTranscriptTerminal']
        count = 2 if declared == 'RESOURCE_REJECTED' else 4
        if len(record['phases']) != count: raise ValueError('declared branch requires exactly two rejected or four committed phases')
        audits, pairs, rows = [], [], []
        for ordinal, row in enumerate(record['phases']):
            if row['phaseId'] != PHASES[ordinal]: raise ValueError('negotiation-flow phase order mismatch')
            raw = flow_bytes(row['flowBase64'])
            if row['flowSha256'] != sha(raw): raise ValueError('phase-flow exact source digest mismatch')
            audit = phase_link.audit_phase_flow_bytes(plan_raw, raw, PLAN_PIN, row['flowSha256'])
            if not audit['flowAuditValid']: raise ValueError('phase-flow rejected: '+'; '.join(audit['errors']))
            if audit['operationScope']['phaseId'] != row['phaseId']: raise ValueError('phase row differs from audited phase bytes')
            flow = decode(raw); selected = phase_link.index(row['selectedArrivalIndex'], len(flow['arrivalResponseMappings']), 'selectedArrivalIndex')
            mapped = flow['arrivalResponseMappings'][selected]
            request_raw = phase_link.exact_b64(mapped['requestBase64']); response_raw = phase_link.exact_b64(mapped['responseBase64'])
            expected_body = decode(response_raw)['body']
            for supplied in flow['arrivalResponseMappings']:
                if decode(phase_link.exact_b64(supplied['responseBase64']))['body'] != expected_body:
                    raise ValueError('phase contains conflicting supplied business response bodies')
            pairs.append((request_raw, response_raw)); audits.append(audit)
            # phase_link already proves the selected arrival has exactly one supplied matching egress.
            egress = next(index for index, item in enumerate(flow['responderEgress']) if item['sourceArrivalIndex'] == selected)
            rows.append(dict(phaseIndex=ordinal, phaseId=row['phaseId'], phaseFlowSha256=sha(raw),
                selectedArrivalIndex=selected, selectedResponseEgressIndex=egress,
                selectedRequestWireSha256=sha(request_raw), selectedResponseWireSha256=sha(response_raw)))
        transcript = phase_link.message.audit_complete_transcript_bytes(plan_raw, pairs)
        if not transcript['valid']: raise ValueError('original complete transcript rejected: '+'; '.join(transcript['errors']))
        if transcript['terminal'] != declared: raise ValueError('declared terminal differs from supplied transcript')
        requests = sum(item['requestEgressCount'] for item in audits)
        responses = sum(item['responseEgressCount'] for item in audits)
        arrivals = sum(item['suppliedArrivalCount'] for item in audits)
        budget = plan['rejectMaxWireDatagrams'] if count == 2 else plan['maxWireDatagrams']
        if requests + responses > budget: raise ValueError('supplied negotiation datagrams exceed bound branch budget')
        first = decode(pairs[0][0])
        scope = {key: first[key] for key in ('negotiationId', 'intentId', 'compositionProfileDigest', 'phasePlanSha256', 'sender', 'recipient')}
        operations = [dict(family='INTENT', requestId=first['requestId'], operationId=first['operationId'])]
        if count == 4:
            commit = decode(pairs[2][0]); operations.append(dict(family='COMMIT', requestId=commit['requestId'], operationId=commit['operationId']))
        out.update(negotiationFlowAuditValid=True, selectedArrivalPairsJoined=True,
            allSuppliedBusinessResponsesConsistent=True, structuralTranscriptTerminal=transcript['terminal'],
            negotiationScope=scope, logicalOperations=operations, selectedPairWireRows=rows,
            suppliedRequestEgressCount=requests, suppliedResponseEgressCount=responses, suppliedArrivalCount=arrivals,
            suppliedEndpointDatagrams=requests+responses, candidateBranchDatagramBudget=budget,
            candidateDeclaredTerminalDeadlineMs=plan['rejectTerminalDeadlineMs'] if count == 2 else plan['terminalDeadlineMs'],
            candidateDeclaredResourceLeaseMs=plan['resourceLeaseMs'], candidateTimingValuesAreNotMeasurements=True,
            sourceBindings=dict(phasePlanSha256=PLAN_PIN, negotiationFlowSha256=sha(record_raw), phaseFlowAuditorSha256=PHASE_PIN,
                negotiationFlowSchemaSha256=SCHEMA_PIN, originalMessageAuditorSha256=phase_link.SOURCE_PIN),
            phaseAudits=audits, originalCompleteTranscriptAudit=transcript)
    except (ValueError, TypeError, KeyError, UnicodeError, StopIteration, RecursionError, OSError) as exc:
        out['errors'] = [str(exc)]
    return out
