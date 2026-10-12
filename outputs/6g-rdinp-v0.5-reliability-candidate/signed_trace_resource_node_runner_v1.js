'use strict';
// Closed local byte bridge. No file arguments, endpoint or source ledger.
const gate=require('./signed_trace_resource_evidence_node_v1');
const {parseUniqueIntegerJson:parse,canonicalize}=require('./local_evidence_bundle_node_v1');
const LIMIT=116*1024*1024; // Tool envelope cap, not protocol or process isolation.
const FIELDS=['contract','planB64','traceB64','pairs','requestHistories','requestDrops',
  'arrivalHistories','responseDrops','bindingsB64','expectedNegotiationId',
  'expectedInitiatorId','expectedResponderId','resourceBundleB64'];
const assert=(ok,msg)=>{if(!ok)throw new Error(msg);};
let count=0,parts=[];
process.stdin.on('data',chunk=>{count+=chunk.length;if(count<=LIMIT)parts.push(chunk);else parts=[];});
process.stdin.on('end',()=>{
  try{
    assert(count<=LIMIT,'local runner envelope exceeds byte cap');
    const raw=Buffer.concat(parts),input=parse(raw);canonicalize(input);
    assert(input&&typeof input==='object'&&!Array.isArray(input)&&
      canonicalize(Object.keys(input).sort()).equals(canonicalize([...FIELDS].sort())),
      'closed signed trace/resource runner input required');
    assert(input.contract==='RDINP-SIGNED-TRACE-RESOURCE-RUNNER-V1-CANDIDATE','runner contract differs');
    const decode=text=>{assert(typeof text==='string','base64 byte input required');
      const raw=Buffer.from(text,'base64');assert(raw.toString('base64')===text,'canonical base64 wrapper required');return raw;};
    const seq=(v,max)=>{assert(Array.isArray(v)&&v.length<=max,'bounded native array required');return v;};
    const pairs=seq(input.pairs,4).map(p=>{seq(p,2);assert(p.length===2,'two-item selected pair required');
      return [decode(p[0]),p[1]===null?null:decode(p[1])];});
    const histories=seq(input.requestHistories,4).map(h=>seq(h,289).map(decode));
    const arrivals=seq(input.arrivalHistories,4).map(h=>seq(h,289).map(e=>{seq(e,2);assert(e.length===2,'two-item arrival required');
      const s=seq(e[1],1);assert(s.length===1,'one reply required');return [decode(e[0]),s.map(decode)];}));
    const result=gate.auditSignedTraceResourceEvidence(decode(input.planB64),decode(input.traceB64),pairs,histories,
      input.requestDrops,arrivals,input.responseDrops,decode(input.bindingsB64),input.expectedNegotiationId,
      input.expectedInitiatorId,input.expectedResponderId,input.resourceBundleB64===null?null:decode(input.resourceBundleB64));
    process.stdout.write(canonicalize(result).toString('utf8')+'\n');process.exitCode=result.valid?0:1;
  }catch(error){
    process.stdout.write(JSON.stringify({valid:false,errors:[error.message]})+'\n');process.exitCode=1;
  }
});
