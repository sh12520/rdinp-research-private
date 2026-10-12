'use strict';
// Independent read-only preflight, never a wire/claim alias or Python child.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const uPath=path.resolve(__dirname,'../rdinp-v3b0-d7-identity-node-candidate-v1/strict_json_schema_v1.js');
const sha=raw=>crypto.createHash('sha256').update(raw).digest('hex');
if(sha(fs.readFileSync(uPath))!=='90294044cd8602b9104c8afac6ec88cc36eeef1e8c3ab9946b328bc5d98bc00b')throw new Error('strict parser byte pin drift');
const U=require(uPath),Q='SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED',MAX=2*1024*1024;
const INPUTS=[['inventory','c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a'],
 ['phasePlan','c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb'],
 ['eventSchema','24a2485d2382fd917faa6af068d29a5f741e36a90b661d49a55f3911679909ff']];
const PHASES=['INTENT_INITIAL','INTENT_REPLAY','COMMIT_INITIAL','COMMIT_REPLAY'];
const FALSE=['directJoinSupported','operationDomainApproved','executionAuthenticated','fullProtocolQualified',
 'hostEvidenceQualified','productionMigrationComplete','parametersFrozen','formalHostRunAllowed'];
function audit(input){
 const out=Object.fromEntries(FALSE.map(f=>[f,false]));Object.assign(out,{sourceAuditValid:false,errors:[],qualificationStatus:Q,
  recordVersion:'RDINP-B0-V05-DOMAIN-COMPATIBILITY-V1-CANDIDATE'});
 try{
  U.assert(U.object(input),'closed transport object required');
  const fields=INPUTS.flatMap(([name])=>[name+'Base64',name+'Sha256']).sort();
  U.assert(U.canonical(Object.keys(input).sort())===U.canonical(fields),'exact six transport fields required');
  const decoded=INPUTS.map(([name,pin])=>{
   const b64=input[name+'Base64'];U.assert(typeof b64==='string' && b64.length<=Math.ceil(MAX/3)*4,'bounded canonical base64');
   const raw=Buffer.from(b64,'base64');U.assert(raw.toString('base64')===b64 && raw.length>0 && raw.length<=MAX,'exact bounded source bytes');
   U.assert(input[name+'Sha256']===sha(raw),'external source digest mismatch');
   U.assert(input[name+'Sha256']===pin,'unreviewed source generation; no alias');return raw;});
  const [inventory,plan,schema]=decoded.map(raw=>U.parse(raw,'fixed source'));
  const families=inventory.operationFamilies,phases=plan.phases;
  U.assert(U.canonical(phases.map(p=>p.phaseId))===U.canonical(PHASES),'fixed phase order');
  const classes=families.map(f=>f.operationClassId).sort();
  U.assert(U.canonical(classes)===U.canonical([...schema.properties.operationClassId.enum].sort()),'inventory/enum mismatch');
  const rows=phases.map(p=>{const matches=families.filter(f=>f.requestType===p.requestType&&f.responseType===p.responseType).map(f=>f.operationClassId).sort();
   return {phaseId:p.phaseId,requestType:p.requestType,responseType:p.responseType,exactMatchingOperationClasses:matches,hasDirectFamilyMatch:matches.length>0};});
  U.assert(rows.every(r=>!r.hasDirectFamilyMatch),'new family requires reviewed version');
  const target=[...new Set(phases.flatMap(p=>[p.requestType,p.responseType]))].sort();
  const registered=new Set(families.flatMap(f=>[f.requestType,f.responseType]));
  const shape=schema.properties.messageType;
  Object.assign(out,{sourceAuditValid:true,sourceBindings:Object.fromEntries(INPUTS.map(([name],i)=>[name,sha(decoded[i])])),
   compatibilityStatus:'BLOCKED_DIRECT_JOIN_NO_MATCHING_OPERATION_DOMAIN',registeredOperationFamilyCount:families.length,
   registeredWireMessageTypeCount:registered.size,registeredOperationClasses:classes,targetPhaseCount:phases.length,
   targetWireMessageTypes:target,commonWireMessageTypes:target.filter(x=>registered.has(x)),phaseFamilyRows:rows,
   messageTypePropertyAllowsTargetNames:U.canonical(shape.type)===U.canonical(['string','null'])&&!Object.hasOwn(shape,'enum')&&target.every(x=>x.length<=shape.maxLength),
   messageTypePropertyAcceptanceIsNotSemanticFamilyAdmission:true,
   rawMissingRequiredPhaseContext:['phaseId','negotiationId','phasePlanSha256'].filter(f=>!schema.required.includes(f)),
   rawHasSeparateWireAndJcsDigestFields:['requestWireSha256','requestJcsSha256'].every(f=>schema.required.includes(f)),
   aliasWouldChangeClaimDomain:true,ownerDecisionRequired:true,hashJoinCanAttestSamplingOrResourceEffect:false});
 }catch(e){out.errors=[e.message];}return out;
}
module.exports={audit};
if(require.main===module){
 let result;try{const raw=fs.readFileSync(0);U.assert(raw.length<=16*1024*1024,'bounded transport');result=audit(U.parse(raw,'transport'));}
 catch(e){result=audit(null);result.errors=[e.message];}
 process.stdout.write(U.encode(result));process.exitCode=result.sourceAuditValid?0:1;
}
