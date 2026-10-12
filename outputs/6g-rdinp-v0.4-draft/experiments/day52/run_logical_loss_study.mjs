import fs from 'node:fs';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {admitTiming, calculateTimingBounds} from '../day50/independent-client/rdinp_client.mjs';


async function main() {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const data = path.join(here, 'data');
  fs.mkdirSync(data, {recursive: true});
  const errors = {backend: '', proxy: ''};

  function spawnReady(command, args, name) {
    const child = spawn(command, args, {stdio: ['ignore', 'pipe', 'pipe']});
    child.stderr.on('data', (chunk) => { errors[name] += chunk.toString(); });
    const ready = new Promise((resolve, reject) => {
      let buffer = '';
      const timer = setTimeout(() => reject(new Error(`${name} readiness timeout`)), 5000);
      child.stdout.on('data', (chunk) => {
        buffer += chunk.toString();
        const line = buffer.split(/\r?\n/).find((item) => item.trim());
        if (line) {
          clearTimeout(timer);
          try { resolve(JSON.parse(line)); } catch (error) { reject(error); }
        }
      });
      child.once('error', reject);
      child.once('exit', (code) => reject(new Error(`${name} exited before readiness: ${code}`)));
    });
    return {child, ready};
  }

  const backendProcess = spawnReady('python', [path.join(here, '..', 'day51', 'http_server.py'), '--port', '0', '--db', path.join(data, 'logical-loss.sqlite')], 'backend');
  const backendReady = await backendProcess.ready;
  const backendBase = `http://${backendReady.host}:${backendReady.port}`;
  const proxyProcess = spawnReady('python', [path.join(here, 'logical_loss_proxy.py'), '--port', '0', '--backend-host', backendReady.host, '--backend-port', String(backendReady.port)], 'proxy');
  const proxyReady = await proxyProcess.ready;
  const proxyBase = `http://${proxyReady.host}:${proxyReady.port}`;

  async function jsonRequest(base, url, options = {}) {
    const response = await fetch(`${base}${url}`, options);
    return {status: response.status, value: await response.json(), version: response.headers.get('x-rdinp-protocol-version')};
  }
  function post(base, url, value, headers = {}) {
    return jsonRequest(base, url, {method: 'POST', headers: {'content-type': 'application/json', ...headers}, body: JSON.stringify(value)});
  }
  async function stop(child, base, endpoint) {
    try { await post(base, endpoint, {}); } catch (_) {}
    await new Promise((resolve) => {
      if (child.exitCode !== null) resolve();
      else {
        const timer = setTimeout(() => { child.kill(); resolve(); }, 2000);
        child.once('exit', () => { clearTimeout(timer); resolve(); });
      }
    });
  }

  function profile(profileId, B, D, R) {
    return {
      protocol: '6G-RDINP', version: '0.4-draft', messageType: 'REPLICATED_RESOURCE_TIMING_PROFILE',
      profileId, boundedConsecutiveLosses: B, retryIntervalMs: R, maxOneWayDelayMs: D,
      maxProcessingMs: 2, maxSecurityProcessingMs: 2, fragmentPayloadBytes: 1024,
      proofWireBytes: 3076, proofFragments: 4, certifiedEncodeMs: 2, maxReassemblyMs: 3,
      certifiedVerifyMs: 2, certifiedPersistMs: 3, clockErrorMs: 1, restartBoundMs: 20,
    };
  }
  function bundleBody(id, snapshotDigest) {
    return {
      protocol: '6G-RDINP', version: '0.4-draft', messageType: 'RESERVE_BUNDLE',
      messageId: `00000000-0000-4000-8000-${id.padEnd(12, '0').slice(0, 12)}`,
      negotiationId: `day52-${id}`, idempotencyKey: `day52-key-${id}`,
      deadline: '2030-01-01T00:00:01Z', reservationUntil: '2030-01-01T00:00:00Z',
      profileId: id, profileVersion: 1, timingProfileDigest: '0'.repeat(64), resourceSnapshotDigest: snapshotDigest,
      resources: [{resourceId: 'radio', resourceVersion: 1, amount: 4.5, unit: 'MHz'}, {resourceId: 'buffer', resourceVersion: 1, amount: 8.5, unit: 'MiB'}],
      signature: {alg: 'Ed25519', kid: 'day52-client', canonicalization: 'JCS-RFC8785', format: 'JWS-COMPACT-DETACHED', nonce: id, value: 'research-harness-signature'},
    };
  }

  const rows = [];
  try {
    let ordinal = 0;
    for (const B of [0, 1, 2]) for (const D of [2, 5]) for (const R of [4, 8])
      for (const dropPhase of ['REQUEST', 'RESPONSE']) for (const contractCase of ['IN_BOUND', 'B_PLUS_ONE'])
        for (let repeat = 1; repeat <= 5; repeat += 1) {
          ordinal += 1;
          const transmissionId = `D52-${String(ordinal).padStart(3, '0')}`;
          const currentProfile = profile(`D52-P-B${B}-D${D}-R${R}`, B, D, R);
          const bounds = calculateTimingBounds(currentProfile);
          const reset = await post(backendBase, '/__test/reset', {});
          const dropAttempts = contractCase === 'IN_BOUND' ? B : B + 1;
          await post(proxyBase, '/__proxy/config', {transmissionId, dropPhase, dropAttempts, oneWayDelayMs: D});
          const maxAttempts = B + 1;
          let response = null;
          let failures = 0;
          const started = performance.now();
          for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
            try {
              if (dropPhase === 'REQUEST') {
                response = await post(proxyBase, '/replicated-resource-timing/admit', {profile: currentProfile, deadlineMs: bounds.certifiedDeadlineBoundMs}, {'X-RDINP-Transmission-ID': transmissionId, 'X-RDINP-Attempt': String(attempt), 'X-Request-ID': `${transmissionId}-${attempt}`});
              } else {
                const body = bundleBody(transmissionId, reset.value.resourceSnapshotDigest);
                response = await post(proxyBase, `/rdinp/v0.4/negotiations/${body.negotiationId}/bundle-reservations`, body, {'X-RDINP-Transmission-ID': transmissionId, 'X-RDINP-Attempt': String(attempt), 'X-Request-ID': `${transmissionId}-${attempt}`});
              }
              break;
            } catch (_) {
              failures += 1;
              if (attempt < maxAttempts) await new Promise((resolve) => setTimeout(resolve, R));
            }
          }
          const elapsedMs = Number((performance.now() - started).toFixed(3));
          const proxyEvents = (await jsonRequest(proxyBase, `/__proxy/events?transmissionId=${transmissionId}`)).value.events;
          const serverState = (await jsonRequest(backendBase, '/__test/state')).value;
          const eventCounts = Object.fromEntries([...new Set(proxyEvents.map((event) => event.event))].sort().map((name) => [name, proxyEvents.filter((event) => event.event === name).length]));
          const success = response !== null;
          const protocolOutcome = success ? (dropPhase === 'REQUEST' ? response.value.decision : response.value.messageType) : 'ASSUMPTION_BOUND_EXCEEDED';
          const expectedSuccess = contractCase === 'IN_BOUND';
          const stateSafe = dropPhase === 'REQUEST'
            ? serverState.bundleCount === 0
            : serverState.bundleCount === 1 && serverState.resources[0].tentative === 8.5 && serverState.resources[1].tentative === 4.5;
          const eventsCorrect = contractCase === 'IN_BOUND'
            ? ((eventCounts[dropPhase === 'REQUEST' ? 'request_dropped' : 'response_dropped'] ?? 0) === B && (eventCounts.response_delivered ?? 0) === 1)
            : ((eventCounts[dropPhase === 'REQUEST' ? 'request_dropped' : 'response_dropped'] ?? 0) === B + 1 && (eventCounts.response_delivered ?? 0) === 0);
          const outcomeCorrect = expectedSuccess
            ? success && failures === B && (protocolOutcome === 'ADMITTED' || protocolOutcome === 'BUNDLE_RESERVED')
            : !success && failures === B + 1 && protocolOutcome === 'ASSUMPTION_BOUND_EXCEEDED';
          rows.push({
            trialId: transmissionId, profileId: currentProfile.profileId, repeat, B, D, R, dropPhase, contractCase,
            configuredDrops: dropAttempts, attempts: success ? failures + 1 : failures, failures, success,
            protocolOutcome, certifiedDeadlineMs: bounds.certifiedDeadlineBoundMs, elapsedMs,
            diagnosticWithinComputedBound: elapsedMs <= bounds.certifiedDeadlineBoundMs,
            stateSafe, eventsCorrect, noFalseCompletion: !(contractCase === 'B_PLUS_ONE' && success),
            passed: outcomeCorrect && stateSafe && eventsCorrect,
            eventCounts, serverBundleCount: serverState.bundleCount,
          });
        }
  } finally {
    await stop(proxyProcess.child, proxyBase, '/__proxy/shutdown');
    await stop(backendProcess.child, backendBase, '/__test/shutdown');
  }

  fs.writeFileSync(path.join(data, 'logical-loss-results.jsonl'), rows.map(JSON.stringify).join('\n') + '\n');
  fs.writeFileSync(path.join(data, 'backend-stderr.log'), errors.backend);
  fs.writeFileSync(path.join(data, 'proxy-stderr.log'), errors.proxy);
  const summary = {
    profiles: 12, dropPhases: 2, contractCases: 2, repeats: 5,
    trials: rows.length, passed: rows.filter((row) => row.passed).length,
    inBound: rows.filter((row) => row.contractCase === 'IN_BOUND').length,
    breaches: rows.filter((row) => row.contractCase === 'B_PLUS_ONE').length,
    inBoundSucceeded: rows.filter((row) => row.contractCase === 'IN_BOUND' && row.success).length,
    breachesFailClosed: rows.filter((row) => row.contractCase === 'B_PLUS_ONE' && row.protocolOutcome === 'ASSUMPTION_BOUND_EXCEEDED' && row.noFalseCompletion).length,
    diagnosticWithinComputedBound: rows.filter((row) => row.diagnosticWithinComputedBound).length,
  };
  fs.writeFileSync(path.join(data, 'logical-loss-run-summary.json'), JSON.stringify(summary, null, 2));
  console.log(JSON.stringify(summary));
  if (summary.passed !== summary.trials) process.exitCode = 1;
}

main().catch((error) => {
  console.error(error?.stack ?? error);
  process.exitCode = 1;
});
