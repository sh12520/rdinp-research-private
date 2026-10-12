'use strict';

// Versioned full pinned wire-Schema gate over the existing local audit chain.
// Passing is not source authentication, trust authorization or host qualification.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const v3 = require('./local_evidence_bundle_node_v3');
const {parseUniqueIntegerJson} = require('./local_evidence_bundle_node_v1');
const wireSchema = require('./negotiation_message_schema_node_v1');
const V3_SHA = '7b3017d1779eedc670428f2ee13ee56cdaa8a3f7f85bc9c80b5beca280959417';
const SCHEMA_CHECKER_SHA = 'd1079c4bcbb8d73f4fe911f42ef19a4d45f54505287da5148efcedf23547dba4';
const LIMIT = 16 * 1024 * 1024;
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const assert = (ok, message) => { if (!ok) throw new Error(message); };

function auditBundle(raw, externalDigest = null) {
  const result = {...v3.auditBundle(raw, externalDigest),
    acceptanceScope: 'BUNDLE_FULL_PINNED_WIRE_SCHEMA_KNOWN_TERMINAL_LOCAL_AUDIT_V4',
    wireMessageSchemaValidated: false, fullPythonAuditEquivalent: false};
  if (!result.valid) return result;
  result.valid = false;
  try {
    assert(sha(fs.readFileSync(path.join(__dirname, 'local_evidence_bundle_node_v3.js'))) === V3_SHA,
      'unreviewed Node v3 dependency bytes');
    assert(sha(fs.readFileSync(path.join(__dirname, 'negotiation_message_schema_node_v1.js'))) === SCHEMA_CHECKER_SHA,
      'unreviewed message Schema checker bytes');
    const bundle = parseUniqueIntegerJson(raw);
    let uniqueWires = 0, keywords = null;
    for (const [digest, encoded] of Object.entries(bundle.wires)) {
      if (digest === bundle.planWireSha256 || digest === bundle.traceWireSha256) continue;
      const checked = wireSchema.auditMessageBytes(Buffer.from(encoded, 'base64'));
      assert(checked.valid, 'message ' + digest + ': ' + checked.errors.join('; '));
      uniqueWires += 1; keywords = checked.schemaKeywordsEvaluated;
    }
    result.wireSchemaSummary = {uniqueMessageWiresValidated: uniqueWires,
      schemaSha256: 'bbc14702237b51c5bf88c515944266bf6b4b1d3e453808f52b335473b71e3abd',
      schemaKeywordsEvaluated: keywords,
      formatProfile: 'LOCAL_PYTHON_FORMATCHECKER_COMPAT_CANDIDATE',
      genericDraft202012Validator: false};
    result.wireMessageSchemaValidated = true; result.valid = true;
  } catch (error) { result.errors.push(error.message); }
  return result;
}

if (require.main === module) {
  let size = 0, parts = [];
  process.stdin.on('data', chunk => { size += chunk.length; if (size <= LIMIT) parts.push(chunk); });
  process.stdin.on('end', () => {
    const result = auditBundle(size > LIMIT ? Buffer.alloc(LIMIT + 1) : Buffer.concat(parts), process.argv[2] || null);
    process.stdout.write(JSON.stringify(result) + '\n'); process.exitCode = result.valid ? 0 : 1;
  });
}
module.exports = {auditBundle};
