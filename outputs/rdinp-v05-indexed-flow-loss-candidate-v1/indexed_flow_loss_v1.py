"""Join supplied flow indices and loss bits; neither network evidence nor a terminal latch."""
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FLOW_SOURCE = ROOT/'outputs/rdinp-v05-negotiation-flow-candidate-v1/negotiation_flow_v1.py'
FLOW_PIN = '2abeb43b3e5bb5a7f3b20843aa515b8873a2e6c47606b01f133ceab71785c789'
sys.path.insert(0, str(FLOW_SOURCE.parent))
flow_api = importlib.import_module('negotiation_flow_v1')
if Path(flow_api.__file__).resolve() != FLOW_SOURCE.resolve(): raise ValueError('unexpected flow module origin')
sha, decode = flow_api.sha, flow_api.decode
Q, PLAN_PIN = flow_api.Q, flow_api.PLAN_PIN
FALSE = flow_api.FALSE + ('lossObservationProvenanceVerified', 'futureLossBoundQualified')
V05 = flow_api.phase_link.V05
LOSS_PINS = {
    'bidirectional_exchange_loss_binding.py': '29ffa3181daf90d5fb75250802e480b366968e21678be78f995dff95b7e1fbd2',
    'request_loss_egress_binding.py': 'bdedb7a892f06732090a4b7d86ebf7b7ba20ad29be06deae789f3ec25cd2f591',
    'loss_stream_scope.py': '3b2362c086fe0ce17e6bcd178592394338f3d1a92bd94a46379362c41d77a819',
    'negotiation_trace_transcript.py': '1e1c1e1445cbfaf80727fcef3645cfbc17aab336bc11d8f4d7289a4836234465',
    'negotiation_terminal_trace.py': '4d4283ac797ab0a33cf7b89f8a77b7daf8dc3834585bd0a5e2b90f71ebc9d2b3'}


def check_dependencies():
    if sha(FLOW_SOURCE.read_bytes()) != FLOW_PIN: raise ValueError('negotiation-flow pin drift')
    flow_api.check_dependencies()
    for name, pin in LOSS_PINS.items():
        if sha((V05/name).read_bytes()) != pin: raise ValueError('loss dependency pin drift: '+name)


check_dependencies()
loss_api = importlib.import_module('bidirectional_exchange_loss_binding')
for name in LOSS_PINS:
    module = sys.modules[name[:-3]]
    if Path(module.__file__).resolve() != (V05/name).resolve(): raise ValueError('unexpected loss dependency origin')


def bits(value, size, label):
    if type(value) is not list or len(value) != size or any(type(x) is not bool for x in value):
        raise ValueError('one strict boolean '+label+' per supplied egress required')
    return value


def audit_indexed_flow_loss_bytes(plan_raw, flow_raw, loss_raw, expected_plan_sha256,
                                  expected_flow_sha256, expected_loss_sha256):
    """Six mandatory bytes/digest arguments, no-duplication loss profile only."""
    out = dict({key: False for key in FALSE}, recordVersion='RDINP-V05-INDEXED-FLOW-LOSS-AUDIT-V1-CANDIDATE',
        qualificationStatus=Q, indexedFlowLossAuditValid=False, selectedEventDeliveryConsistent=False,
        suppliedNoDuplicationProfileConsistent=False, errors=[])
    try:
        check_dependencies()
        for raw, digest, limit in ((plan_raw, expected_plan_sha256, 16777216),
                (flow_raw, expected_flow_sha256, 67108864), (loss_raw, expected_loss_sha256, 1048576)):
            if type(raw) is not bytes or not 0 < len(raw) <= limit: raise ValueError('bounded exact source bytes required')
            if type(digest) is not str or digest != sha(raw): raise ValueError('external source digest mismatch')
        if expected_plan_sha256 != PLAN_PIN: raise ValueError('unreviewed phase-plan generation')
        record = decode(loss_raw)
        fields = {'recordVersion','qualificationStatus','sourcePhasePlanSha256','negotiationFlowSha256','phases'}
        if type(record) is not dict or set(record) != fields: raise ValueError('exact closed loss-record fields required')
        if (record['recordVersion'] != 'RDINP-V05-INDEXED-FLOW-LOSS-V1-CANDIDATE' or record['qualificationStatus'] != Q
                or record['sourcePhasePlanSha256'] != PLAN_PIN or record['negotiationFlowSha256'] != expected_flow_sha256):
            raise ValueError('fixed candidate loss context required')
        bound = flow_api.audit_negotiation_flow_bytes(plan_raw, flow_raw, expected_plan_sha256, expected_flow_sha256)
        if not bound['negotiationFlowAuditValid']: raise ValueError('negotiation flow rejected: '+'; '.join(bound['errors']))
        flow_record = decode(flow_raw)
        if type(record['phases']) is not list or len(record['phases']) != len(flow_record['phases']):
            raise ValueError('one ordered loss row per provided negotiation phase required')
        audits, joined = [], []
        for ordinal, (loss_row, phase_row, selected) in enumerate(zip(record['phases'], flow_record['phases'], bound['selectedPairWireRows'])):
            if type(loss_row) is not dict or set(loss_row) != {'phaseId','requestDropped','responseDropped'}:
                raise ValueError('exact closed phase-loss fields required')
            if loss_row['phaseId'] != phase_row['phaseId']: raise ValueError('loss phase order mismatch')
            phase = decode(flow_api.flow_bytes(phase_row['flowBase64']))
            requests = [flow_api.phase_link.exact_b64(x) for x in phase['initiatorEgress']]
            mappings, sends = phase['arrivalResponseMappings'], phase['responderEgress']
            qdrops = bits(loss_row['requestDropped'], len(requests), 'requestDropped')
            rdrops = bits(loss_row['responseDropped'], len(sends), 'responseDropped')
            # Byte multisets cannot distinguish identical bytes at separate send indices.
            arrivals_by_request = [[] for _ in requests]
            for index, arrival in enumerate(mappings): arrivals_by_request[arrival['sourceEgressIndex']].append(index)
            for index, dropped in enumerate(qdrops):
                if len(arrivals_by_request[index]) != (0 if dropped else 1):
                    raise ValueError('request event index delivery differs from no-duplication arrival count')
            # The original helper expects response send order, NOT arrival order.
            ordered_pairs, response_rows = [], []
            for index, send in enumerate(sends):
                arrival_index = send['sourceArrivalIndex']; arrival = mappings[arrival_index]
                request = flow_api.phase_link.exact_b64(arrival['requestBase64'])
                response = flow_api.phase_link.exact_b64(send['responseBase64'])
                ordered_pairs.append((request, [response]))
                response_rows.append(dict(responseEgressIndex=index, sourceArrivalIndex=arrival_index,
                    sourceRequestEgressIndex=arrival['sourceEgressIndex'], responseWireSha256=sha(response), dropped=rdrops[index]))
            audit = loss_api.audit_bidirectional_exchange_loss_bytes(plan_raw, requests, qdrops, ordered_pairs, rdrops)
            if not audit['valid']: raise ValueError('original bidirectional loss helper rejected')
            if audit['responseWireSha256'] != [r['responseWireSha256'] for r in response_rows]:
                raise ValueError('original loss helper response-send sequence mismatch')
            if rdrops[selected['selectedResponseEgressIndex']]:
                raise ValueError('selected response event index is reported dropped')
            audits.append(audit)
            joined.append(dict(phaseIndex=ordinal, phaseId=phase_row['phaseId'],
                selectedArrivalIndex=selected['selectedArrivalIndex'], selectedResponseEgressIndex=selected['selectedResponseEgressIndex'],
                requestEventRows=[dict(requestEgressIndex=i, requestWireSha256=sha(raw), dropped=qdrops[i],
                    arrivalIndices=arrivals_by_request[i]) for i, raw in enumerate(requests)], responseEventRows=response_rows))
        out.update(indexedFlowLossAuditValid=True, selectedEventDeliveryConsistent=True, suppliedNoDuplicationProfileConsistent=True,
            requestLossBoundsHeldInGivenTrace=all(a['requestBoundHeldInGivenTrace'] for a in audits),
            responseLossBoundsHeldInGivenTrace=all(a['responseBoundHeldInGivenTrace'] for a in audits),
            structuralTranscriptTerminal=bound['structuralTranscriptTerminal'], phaseEventJoins=joined,
            originalPhaseLossAudits=audits, originalNegotiationFlowAudit=bound,
            sourceBindings=dict(phasePlanSha256=expected_plan_sha256, negotiationFlowSha256=expected_flow_sha256,
                indexedLossRecordSha256=expected_loss_sha256, negotiationFlowAuditorSha256=FLOW_PIN,
                originalLossDependencySha256=LOSS_PINS), finiteCallerObservationOnly=True)
    except (ValueError, TypeError, KeyError, UnicodeError, IndexError, StopIteration, RecursionError, OSError) as exc:
        out['errors'] = [str(exc)]
    return out
