"""Read-only preflight of preserved B0 and V0.5 source domains; not an adapter."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED'
INPUTS=(
 ('inventory','outputs/rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json','c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a'),
 ('phasePlan','outputs/6g-rdinp-v0.5-reliability-candidate/examples/b2-four-phase-shared-clock-candidate.json','c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb'),
 ('eventSchema','outputs/rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json','24a2485d2382fd917faa6af068d29a5f741e36a90b661d49a55f3911679909ff'))
PHASES=('INTENT_INITIAL','INTENT_REPLAY','COMMIT_INITIAL','COMMIT_REPLAY')
FALSE=('directJoinSupported','operationDomainApproved','executionAuthenticated','fullProtocolQualified',
       'hostEvidenceQualified','productionMigrationComplete','parametersFrozen','formalHostRunAllowed')
MAX_BYTES=2*1024*1024


def sha(raw):return hashlib.sha256(raw).hexdigest()


def parse(raw):
    def pairs(values):
        result={}
        for k,v in values:
            if k in result:raise ValueError('duplicate JSON key')
            result[k]=v
        return result
    return json.loads(raw.decode('utf-8',errors='strict'),object_pairs_hook=pairs,
        parse_constant=lambda x:(_ for _ in ()).throw(ValueError('nonfinite JSON')))


def audit_domain_inputs_bytes(inventory_raw,phase_plan_raw,event_schema_raw,
        expected_inventory_sha256,expected_phase_plan_sha256,expected_event_schema_sha256):
    """Six mandatory exact-byte/digest inputs. Only current pinned source generation."""
    result=dict({f:False for f in FALSE},sourceAuditValid=False,errors=[],qualificationStatus=Q,
        recordVersion='RDINP-B0-V05-DOMAIN-COMPATIBILITY-V1-CANDIDATE')
    try:
        raw_inputs=(inventory_raw,phase_plan_raw,event_schema_raw)
        expected=(expected_inventory_sha256,expected_phase_plan_sha256,expected_event_schema_sha256)
        for raw,digest,(_,_,pin) in zip(raw_inputs,expected,INPUTS):
            if type(raw) is not bytes or not 0<len(raw)<=MAX_BYTES:
                raise ValueError('bounded exact source bytes required')
            if type(digest) is not str or digest!=sha(raw):
                raise ValueError('external source digest mismatch')
            if digest!=pin:raise ValueError('unreviewed source generation; no relabelled inventory or schema')
        inventory,plan,schema=map(parse,raw_inputs)
        families=inventory['operationFamilies']; phases=plan['phases']
        if tuple(p['phaseId'] for p in phases)!=PHASES:raise ValueError('fixed four-phase order changed')
        classes=sorted(f['operationClassId'] for f in families)
        if classes!=sorted(schema['properties']['operationClassId']['enum']):
            raise ValueError('raw operation-class enum and inventory differ')
        rows=[]
        for phase in phases:
            matches=[f['operationClassId'] for f in families if
                (f['requestType'],f['responseType'])==(phase['requestType'],phase['responseType'])]
            rows.append(dict(phaseId=phase['phaseId'],requestType=phase['requestType'],responseType=phase['responseType'],
                exactMatchingOperationClasses=sorted(matches),hasDirectFamilyMatch=bool(matches)))
        if any(row['hasDirectFamilyMatch'] for row in rows):
            raise ValueError('new direct family match requires reviewed domain version')
        target=set(name for p in phases for name in (p['requestType'],p['responseType']))
        registered=set(name for f in families for name in (f['requestType'],f['responseType']))
        property_shape=schema['properties']['messageType']
        string_property_allows=property_shape.get('type')==['string','null'] and 'enum' not in property_shape and all(len(x)<=property_shape['maxLength'] for x in target)
        result.update(sourceAuditValid=True,sourceBindings={name:sha(raw) for (name,_,_),raw in zip(INPUTS,raw_inputs)},
            compatibilityStatus='BLOCKED_DIRECT_JOIN_NO_MATCHING_OPERATION_DOMAIN',
            registeredOperationFamilyCount=len(families),registeredWireMessageTypeCount=len(registered),
            registeredOperationClasses=classes,targetPhaseCount=len(phases),targetWireMessageTypes=sorted(target),
            commonWireMessageTypes=sorted(target&registered),phaseFamilyRows=rows,
            messageTypePropertyAllowsTargetNames=string_property_allows,
            messageTypePropertyAcceptanceIsNotSemanticFamilyAdmission=True,
            rawMissingRequiredPhaseContext=[f for f in ('phaseId','negotiationId','phasePlanSha256') if f not in schema['required']],
            rawHasSeparateWireAndJcsDigestFields=all(f in schema['required'] for f in ('requestWireSha256','requestJcsSha256')),
            aliasWouldChangeClaimDomain=True,ownerDecisionRequired=True,
            hashJoinCanAttestSamplingOrResourceEffect=False)
    except (ValueError,TypeError,KeyError,UnicodeError) as exc:
        result['errors']=[str(exc)]
    return result


def audit_current_sources():
    raw=[(ROOT/path).read_bytes() for _,path,_ in INPUTS]
    return audit_domain_inputs_bytes(*raw,*(pin for _,_,pin in INPUTS))


if __name__=='__main__':
    result=audit_current_sources();print(json.dumps(result,sort_keys=True,separators=(',',':')))
    raise SystemExit(0 if result['sourceAuditValid'] else 1)
