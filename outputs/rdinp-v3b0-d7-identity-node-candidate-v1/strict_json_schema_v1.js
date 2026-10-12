'use strict';
// Parser derived from the preserved pinned v3 Node verifier; stricter numeric/Unicode
// checks and a reviewed subset validator added for these exact candidate schemas.
// This is not a general JSON Schema implementation.
const crypto = require('node:crypto');
function assert(ok, msg) { if (!ok) throw new Error(msg); }
function sha(raw) { return crypto.createHash('sha256').update(raw).digest('hex'); }
function object(v) { return v !== null && typeof v === 'object' && !Array.isArray(v); }
function parseUniqueJson(raw, label) {
  const text = raw.toString('utf8');
  assert(Buffer.from(text, 'utf8').equals(raw), label + ' invalid UTF-8');
  let offset = 0;
  const whitespace = () => {
    while (offset < text.length && /[\u0009\u000a\u000d\u0020]/.test(text[offset])) offset += 1;
  };
  const string = () => {
    const start = offset;
    assert(text[offset] === '"', label + ' expected string');
    offset += 1;
    while (offset < text.length) {
      const code = text.charCodeAt(offset);
      if (code === 0x22) { offset += 1; return JSON.parse(text.slice(start, offset)); }
      if (code < 0x20) throw new Error(label + ' control character in string');
      if (code === 0x5c) {
        offset += 1;
        assert(offset < text.length, label + ' incomplete escape');
        if (text[offset] === 'u') {
          assert(/^[0-9a-fA-F]{4}$/.test(text.slice(offset + 1, offset + 5)), label + ' invalid unicode escape');
          offset += 5;
        } else {
          assert('"\\/bfnrt'.includes(text[offset]), label + ' invalid escape');
          offset += 1;
        }
      } else offset += 1;
    }
    throw new Error(label + ' unterminated string');
  };
  const value = () => {
    whitespace();
    const current = text[offset];
    if (current === '"') return string();
    if (current === '{') {
      offset += 1; whitespace();
      const out = Object.create(null); const keys = new Set();
      if (text[offset] === '}') { offset += 1; return out; }
      while (true) {
        whitespace(); const key = string();
        assert(!keys.has(key), label + ' duplicate JSON key: ' + key); keys.add(key);
        whitespace(); assert(text[offset] === ':', label + ' expected colon'); offset += 1;
        out[key] = value(); whitespace();
        if (text[offset] === '}') { offset += 1; return out; }
        assert(text[offset] === ',', label + ' expected object comma'); offset += 1;
      }
    }
    if (current === '[') {
      offset += 1; whitespace(); const out = [];
      if (text[offset] === ']') { offset += 1; return out; }
      while (true) {
        out.push(value()); whitespace();
        if (text[offset] === ']') { offset += 1; return out; }
        assert(text[offset] === ',', label + ' expected array comma'); offset += 1;
      }
    }
    for (const [token, result] of [['true', true], ['false', false], ['null', null]]) {
      if (text.startsWith(token, offset)) { offset += token.length; return result; }
    }
    const number = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/.exec(text.slice(offset));
    if (number) { assert(/^-?(?:0|[1-9][0-9]*)$/.test(number[0]), label + ' unsupported numeric token'); const n = Number(number[0]); assert(Number.isSafeInteger(n), label + ' unsafe integer'); offset += number[0].length; return n; }
    throw new Error(label + ' invalid JSON at offset ' + offset);
  };
  const parsed = value(); whitespace();
  assert(offset === text.length, label + ' trailing data');
  return parsed;
}

function checkUnicode(s) {
  for (let i=0;i<s.length;i++) {
    const x=s.charCodeAt(i);
    if (x>=0xD800 && x<=0xDBFF) {
      const y=s.charCodeAt(++i); assert(y>=0xDC00 && y<=0xDFFF,'unpaired high surrogate');
    } else assert(!(x>=0xDC00 && x<=0xDFFF),'unpaired low surrogate');
  }
}
function safeTree(v, depth=0) {
  assert(depth<=128,'JSON nesting capacity exceeded');
  if (typeof v==='string') checkUnicode(v);
  else if (typeof v==='number') assert(Number.isSafeInteger(v),'unsafe JSON number');
  else if (Array.isArray(v)) v.forEach(x=>safeTree(x,depth+1));
  else if (object(v)) for (const [k,x] of Object.entries(v)) { checkUnicode(k); safeTree(x,depth+1); }
}
function parse(raw,label,max=16*1024*1024) {
  assert(Buffer.isBuffer(raw) && raw.length>0 && raw.length<=max,label+' bounded bytes required');
  const v=parseUniqueJson(raw,label); safeTree(v); return v;
}
function cmp(a,b) {
  const x=[...a].map(c=>c.codePointAt(0)),y=[...b].map(c=>c.codePointAt(0));
  for(let i=0;i<Math.min(x.length,y.length);i++) if(x[i]!==y[i])return x[i]-y[i];
  return x.length-y.length;
}
function canonical(v) {
  if (Array.isArray(v)) return '['+v.map(canonical).join(',')+']';
  if (object(v)) return '{'+Object.keys(v).sort(cmp).map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
  return JSON.stringify(v);
}
function encode(v) { safeTree(v); return Buffer.from(canonical(v),'utf8'); }
const KEYWORDS=new Set(['$schema','$id','$comment','title','description','format','$defs','$ref',
'type','const','enum','required','properties','additionalProperties','items','minLength','maxLength',
'pattern','minItems','maxItems','uniqueItems','anyOf','oneOf','allOf','if','then','else','minimum','maximum']);
function schemaCheck(s) {
  assert(object(s),'Schema object required');
  for (const k of Object.keys(s)) assert(KEYWORDS.has(k),'unsupported Schema keyword: '+k);
  for (const k of ['$defs','properties']) if(s[k])Object.values(s[k]).forEach(schemaCheck);
  for (const k of ['items','if','then','else']) if(s[k])schemaCheck(s[k]);
  for (const k of ['anyOf','oneOf','allOf']) if(s[k])s[k].forEach(schemaCheck);
}
function validate(v,s,root=s,label='value') {
  if(s.$ref) {
    assert(/^#\/\$defs\/[A-Za-z0-9]+$/.test(s.$ref),'unsupported Schema ref');
    const target=root.$defs[s.$ref.slice(8)];assert(target,'missing Schema ref');
    validate(v,target,root,label);
  }
  const matches=b=>{try{validate(v,b,root,label);return true;}catch(_){return false;}};
  if(s.anyOf) assert(s.anyOf.some(matches),label+' anyOf');
  if(s.oneOf) assert(s.oneOf.filter(matches).length===1,label+' oneOf');
  if(s.allOf) s.allOf.forEach(b=>validate(v,b,root,label));
  if(s.if) { const b=matches(s.if)?s.then:s.else;if(b)validate(v,b,root,label); }
  if(s.type) {
    const m={object:object(v),array:Array.isArray(v),string:typeof v==='string',
      null:v===null,integer:Number.isSafeInteger(v),boolean:typeof v==='boolean'};
    assert((Array.isArray(s.type)?s.type:[s.type]).some(t=>m[t]===true),label+' type');
  }
  if(Object.hasOwn(s,'const')) assert(canonical(v)===canonical(s.const),label+' const');
  if(s.enum) assert(s.enum.some(x=>canonical(v)===canonical(x)),label+' enum');
  if(object(v)) {
    for(const k of s.required||[])assert(Object.hasOwn(v,k),label+' missing '+k);
    if(s.properties) for(const [k,x] of Object.entries(v)) {
      if(Object.hasOwn(s.properties,k))validate(x,s.properties[k],root,label+'/'+k);
      else assert(s.additionalProperties!==false,label+' extra '+k);
    }
  }
  if(Array.isArray(v)) {
    if(s.items)v.forEach((x,i)=>validate(x,s.items,root,label+'/'+i));
    if(s.minItems!==undefined)assert(v.length>=s.minItems,label+' minItems');
    if(s.maxItems!==undefined)assert(v.length<=s.maxItems,label+' maxItems');
    if(s.uniqueItems)assert(new Set(v.map(canonical)).size===v.length,label+' uniqueItems');
  }
  if(typeof v==='string') {
    if(s.minLength!==undefined)assert([...v].length>=s.minLength,label+' minLength');
    if(s.maxLength!==undefined)assert([...v].length<=s.maxLength,label+' maxLength');
    if(s.pattern)assert(new RegExp(s.pattern,'u').test(v),label+' pattern');
  }
  if(typeof v==='number') {
    if(s.minimum!==undefined)assert(v>=s.minimum,label+' minimum');
    if(s.maximum!==undefined)assert(v<=s.maximum,label+' maximum');
  }
  // format remains an annotation, matching Python Draft202012Validator without FormatChecker.
}
module.exports={assert,sha,object,parse,encode,canonical,schemaCheck,validate};

