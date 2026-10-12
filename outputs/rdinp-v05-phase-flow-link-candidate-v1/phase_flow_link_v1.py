"""Caller-supplied one-operation phase byte flow; not endpoint or capture evidence."""
import base64
import hashlib
import importlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
V05=ROOT/'outputs/6g-rdinp-v0.5-reliability-candidate'
SOURCE=V05/'negotiation_message.py'
SOURCE_PIN='7434d478e9227af6356af430e1691421094fab0f3a3508be774c17e3ec40c370'
PLAN_PIN='c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb'
Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'
MAX_RAW=131072
FIELDS={'recordVersion','qualificationStatus','sourcePhasePlanSha256','initiatorEgress','arrivalResponseMappings','responderEgress'}
FALSE=('captureProvenanceVerified','captureCompletenessVerified','requestIngressVerified','requestEgressVerified',
    'responseEgressVerified','signatureVerified','deadlineVerified','resourceEffectsVerified','executionAuthenticated',
    'hostTimingQualified','fullProtocolQualified','parametersFrozen','formalHostRunAllowed')
DEPENDENCIES={
    'negotiation_message.py':SOURCE_PIN,
    'negotiation-message.schema.json':'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd',
    'negotiation_phase_plan.py':'dce0a83e3601036bf7d68d4a90822dd20c59fb9893fb79285a5d30552d14ee01',
    'roundtrip_reliability.py':'b5afd990f2e3d3f6543332c4b096a82255b36407bb3f7e11e93eb10d3bc9e169',
    'jcs_integer_profile.py':'c05fe9f150734213216743e096566fa0ac114034978be52b51d79bc8dce2841f'}


def sha(raw):return hashlib.sha256(raw).hexdigest()


def check_dependencies():
    for name,pin in DEPENDENCIES.items():
        if sha((V05/name).read_bytes())!=pin:raise ValueError('preserved auditor dependency pin drift: '+name)


check_dependencies()
sys.path.insert(0,str(V05))
message=importlib.import_module('negotiation_message')
if Path(message.__file__).resolve()!=SOURCE.resolve():raise ValueError('unexpected message auditor module origin')


def decode(raw):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,
        parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))


def exact_b64(value):
    if type(value) is not str or not 0<len(value)<=4*((MAX_RAW+2)//3):raise ValueError('bounded canonical message base64 required')
    raw=base64.b64decode(value,validate=True)
    if base64.b64encode(raw).decode()!=value or not 0<len(raw)<=MAX_RAW:raise ValueError('exact canonical bounded message bytes required')
    return raw


def index(value,size,label):
    if type(value) is not int or not 0<=value<size:raise ValueError(label+' must be an existing event index')
    return value


def audit_phase_flow_bytes(plan_raw,flow_raw,expected_plan_sha256,expected_flow_sha256):
    """Four mandatory exact-byte/digest inputs; preserves original protocol implementation."""
    out=dict({f:False for f in FALSE},recordVersion='RDINP-V05-PHASE-FLOW-AUDIT-V1-CANDIDATE',
        qualificationStatus=Q,flowAuditValid=False,callerSuppliedThreeStreamBindingValid=False,errors=[])
    try:
        check_dependencies()
        for raw,digest in ((plan_raw,expected_plan_sha256),(flow_raw,expected_flow_sha256)):
            if type(raw) is not bytes or not 0<len(raw)<=16777216:raise ValueError('bounded exact flow/plan bytes required')
            if type(digest) is not str or digest!=sha(raw):raise ValueError('external source digest mismatch')
        if expected_plan_sha256!=PLAN_PIN:raise ValueError('unreviewed phase-plan generation')
        plan=decode(plan_raw);flow=decode(flow_raw)
        if type(flow) is not dict or set(flow)!=FIELDS:raise ValueError('exact closed flow fields required')
        if (flow['recordVersion']!='RDINP-V05-PHASE-FLOW-V1-CANDIDATE' or flow['qualificationStatus']!=Q
            or flow['sourcePhasePlanSha256']!=PLAN_PIN):raise ValueError('fixed candidate flow context required')
        for field in ('initiatorEgress','arrivalResponseMappings','responderEgress'):
            if type(flow[field]) is not list or not 1<=len(flow[field])<=289:raise ValueError('nonempty bounded '+field+' required')
        sends=[exact_b64(x) for x in flow['initiatorEgress']]
        history=message.audit_request_attempt_wire_history_bytes(plan_raw,sends)
        if not history['valid']:raise ValueError('original request history rejected: '+'; '.join(history['errors']))
        first=decode(sends[0]);phase=first['phaseId']
        policy=next(p for p in plan['phases'] if p['phaseId']==phase)
        arrivals=[];rows=[]
        for ordinal,row in enumerate(flow['arrivalResponseMappings']):
            if type(row) is not dict or set(row)!={'sourceEgressIndex','requestBase64','responseBase64'}:
                raise ValueError('closed arrival mapping required')
            source=index(row['sourceEgressIndex'],len(sends),'sourceEgressIndex')
            request=exact_b64(row['requestBase64']);response=exact_b64(row['responseBase64'])
            if request!=sends[source]:raise ValueError('arrival request bytes do not match indexed initiator egress')
            arrivals.append((request,[response]))
            rows.append(dict(arrivalIndex=ordinal,sourceEgressIndex=source,requestWireSha256=sha(request),responseWireSha256=sha(response)))
        mapping=message.audit_arrival_response_mapping_bytes(plan_raw,arrivals)
        if not mapping['valid']:raise ValueError('original arrival mapping rejected: '+'; '.join(mapping['errors']))
        response_sources=set();egress_rows=[]
        for ordinal,row in enumerate(flow['responderEgress']):
            if type(row) is not dict or set(row)!={'sourceArrivalIndex','responseBase64'}:raise ValueError('closed responder egress row required')
            source=index(row['sourceArrivalIndex'],len(arrivals),'sourceArrivalIndex')
            if source in response_sources:raise ValueError('more than one response egress for an arrival')
            raw=exact_b64(row['responseBase64'])
            if raw!=arrivals[source][1][0]:raise ValueError('response egress bytes do not match indexed arrival response')
            response_sources.add(source)
            egress_rows.append(dict(responseEgressIndex=ordinal,sourceArrivalIndex=source,responseWireSha256=sha(raw)))
        if response_sources!=set(range(len(arrivals))):raise ValueError('arrival response lacks supplied responder egress entry')
        datagrams=len(sends)+len(egress_rows)
        if datagrams>2*policy['maxAttempts']:raise ValueError('supplied endpoint datagram count exceeds candidate phase budget')
        scope={key:first[key] for key in ('negotiationId','intentId','requestId','operationId','phaseId',
            'compositionProfileDigest','phasePlanSha256','sender','recipient')}
        out.update(flowAuditValid=True,callerSuppliedThreeStreamBindingValid=True,
            sourceBindings=dict(phasePlanSha256=sha(plan_raw),flowSha256=sha(flow_raw),messageAuditorSha256=SOURCE_PIN),
            auditorDependencySha256=dict(DEPENDENCIES),
            operationScope=scope,requestEgressCount=len(sends),distinctAttempts=history['distinctAttempts'],
            suppliedArrivalCount=len(arrivals),responseEgressCount=len(egress_rows),
            suppliedEndpointDatagrams=datagrams,candidatePhaseDatagramBudget=2*policy['maxAttempts'],
            arrivalToRequestAndResponseWireRows=rows,responseEgressWireRows=egress_rows,
            requestEgressWireSha256=[sha(raw) for raw in sends],
            repeatedArrivalsAreDistinctEntries=True,wireBytesAreNotRequestJcsDigest=True)
    except (ValueError,UnicodeError,TypeError,KeyError,StopIteration,RecursionError,OSError) as exc:out['errors']=[str(exc)]
    return out
