'use strict';
// Closed stdin byte envelope; never a path, key, endpoint or resource argument.
const gate=require('./signed_intent_timeout_evidence_node_v1');
const {parseUniqueIntegerJson:parse,canonicalize}=require('./local_evidence_bundle_node_v1');
const LIMIT=116*1024*1024;
const FIELDS=['contract','planB64','traceB64','pairs','requestHistories','requestDrops',
  'arrivalHistories','responseDrops','bindingsB64','expectedNegotiationId','expectedInitiatorId','expectedResponderId'];
const assert=(ok,message)=>{if(!ok)throw new Error(message);};
let count=0,parts=[];
process.stdin.on('data',chunk=>{count+=chunk.length;if(count<=LIMIT)parts.push(chunk);else parts=[];});
process.stdin.on('end',()=>{
  try{
    assert(count<=LIMIT,'local timeout runner envelope exceeds byte cap');
    const input=parse(Buffer.concat(parts));canonicalize(input);
    assert(input&&typeof input==='object'&&!Array.isArray(input)&&
      canonicalize(Object.keys(input).sort()).equals(canonicalize([...FIELDS].sort())),
      'closed timeout runner input required');
    assert(input.contract==='RDINP-SIGNED-INTENT-TIMEOUT-RUNNER-V1-CANDIDATE','timeout runner contract differs');
    const decode=text=>{assert(typeof text==='string','base64 byte input required');
      const raw=Buffer.from(text,'base64');assert(raw.toString('base64')===text,'canonical base64 wrapper required');return raw;};
    const seq=(v,max)=>{assert(Array.isArray(v)&&v.length<=max,'bounded native array required');return v;};
    const pairs=seq(input.pairs,2).map(p=>{seq(p,2);assert(p.length===2,'two-item selected pair required');
      return [decode(p[0]),p[1]===null?null:decode(p[1])];});
    const histories=seq(input.requestHistories,2).map(h=>seq(h,289).map(decode));
    const arrivals=seq(input.arrivalHistories,2).map(h=>seq(h,289).map(e=>{seq(e,2);assert(e.length===2,'two-item arrival required');
      const replies=seq(e[1],1);assert(replies.length===1,'one reply per arrival required');return [decode(e[0]),replies.map(decode)];}));
    const labels=v=>seq(v,2).map(h=>{seq(h,289);assert(h.every(b=>typeof b==='boolean'),'strict boolean loss labels required');return h;});
    for(const name of ['expectedNegotiationId','expectedInitiatorId','expectedResponderId'])
      assert(typeof input[name]==='string','expected caller identity must be a string');
    const result=gate.auditSignedIntentTimeoutEvidence(decode(input.planB64),decode(input.traceB64),pairs,histories,
      labels(input.requestDrops),arrivals,labels(input.responseDrops),decode(input.bindingsB64),
      input.expectedNegotiationId,input.expectedInitiatorId,input.expectedResponderId);
    process.stdout.write(canonicalize(result).toString('utf8')+'\n');process.exitCode=result.valid?0:1;
  }catch(error){process.stdout.write(JSON.stringify({valid:false,errors:[error.message]})+'\n');process.exitCode=1;}
});
