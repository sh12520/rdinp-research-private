'use strict';

// Local process bridge for byte inputs; no network, file arguments or private keys.
const {auditSignedBundle} = require('./signed_local_evidence_bundle_node_v1');
const {canonicalize, parseUniqueIntegerJson} = require('./local_evidence_bundle_node_v1');
const LIMIT = 24 * 1024 * 1024; // Base64-wrapped 16 MiB archive + 128 KiB bindings.
let size = 0, parts = [];
process.stdin.on('data', chunk => { size += chunk.length; if (size <= LIMIT) parts.push(chunk); });
process.stdin.on('end', () => {
  try {
    if (size > LIMIT) throw new Error('local runner input byte cap');
    const input = parseUniqueIntegerJson(Buffer.concat(parts));
    const fields = ['bundleB64', 'bindingsB64', 'expectedBundleJcsSha256', 'expectedBindingsWireSha256'];
    if (!input || typeof input !== 'object' || Array.isArray(input) ||
        !canonicalize(Object.keys(input).sort()).equals(canonicalize([...fields].sort())))
      throw new Error('closed local runner input required');
    const decode = text => {
      if (typeof text !== 'string') throw new Error('base64 byte input required');
      const raw = Buffer.from(text, 'base64');
      if (raw.toString('base64') !== text) throw new Error('canonical base64 wrapper required');
      return raw;
    };
    const result = auditSignedBundle(decode(input.bundleB64), decode(input.bindingsB64),
      input.expectedBundleJcsSha256, input.expectedBindingsWireSha256);
    process.stdout.write(canonicalize(result).toString('utf8') + '\n');
    process.exitCode = result.valid ? 0 : 1;
  } catch (error) {
    process.stdout.write(JSON.stringify({valid: false, errors: [error.message]}) + '\n');
    process.exitCode = 1;
  }
});
