import dgram from 'node:dgram';
import fs from 'node:fs';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {calculateTimingBounds} from '../day50/independent-client/rdinp_client.mjs';


async function main() {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const data = path.join(here, 'data');
  fs.mkdirSync(data, {recursive: true});
  const stderr = {backend: '', gateway: '', proxy: ''};

  function spawnReady(command, args, name) {
    const child = spawn(command, args, {stdio: ['ignore', 'pipe', 'pipe']});
    child.stderr.on('data', (chunk) => { stderr[name] += chunk.toString(); });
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

  async function jsonRequest(base, endpoint, options = {}) {
    const response = await fetch(`${base}${endpoint}`, options);
    return {status: response.status, value: await response.json()};
  }
  function post(base, endpoint, value) {
    return jsonRequest(base, endpoint, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(value)});
  }
  async function terminate(child) {
    if (!child || child.exitCode !== null) return;
    child.kill();
    await new Promise((resolve) => {
      const timer = setTimeout(resolve, 1500);
      child.once('exit', () => { clearTimeout(timer); resolve(); });
    });
  }

  function profile(id, B, D, R) {
    return {
      protocol: '6G-RDINP', version: '0.4-draft', messageType: 'REPLICATED_RESOURCE_TIMING_PROFILE', profileId: id,
      boundedConsecutiveLosses: B, retryIntervalMs: R, maxOneWayDelayMs: D, maxProcessingMs: 2,
      maxSecurityProcessingMs: 2, fragmentPayloadBytes: 1024, proofWireBytes: 3076, proofFragments: 4,
      certifiedEncodeMs: 2, maxReassemblyMs: 3, certifiedVerifyMs: 2, certifiedPersistMs: 3,
      clockErrorMs: 1, restartBoundMs: 20,
    };
  }
  function bundleBody(id, snapshotDigest) {
    return {
      protocol: '6G-RDINP', version: '0.4-draft', messageType: 'RESERVE_BUNDLE', messageId: `00000000-0000-4000-8000-${id.padEnd(12, '0').slice(0, 12)}`,
      negotiationId: id, idempotencyKey: `key-${id}`, deadline: '2030-01-01T00:00:01Z', reservationUntil: '2030-01-01T00:00:00Z',
      profileId: id, profileVersion: 1, timingProfileDigest: '0'.repeat(64), resourceSnapshotDigest: snapshotDigest,
      resources: [{resourceId: 'radio', resourceVersion: 1, amount: 4.5, unit: 'MHz'}, {resourceId: 'buffer', resourceVersion: 1, amount: 8.5, unit: 'MiB'}],
      signature: {alg: 'Ed25519', kid: 'd53', canonicalization: 'JCS-RFC8785', format: 'JWS-COMPACT-DETACHED', nonce: id, value: 'harness'},
    };
  }

  function udpAttempt(host, port, envelope, timeoutMs) {
    return new Promise((resolve, reject) => {
      const socket = dgram.createSocket('udp4');
      const raw = Buffer.from(JSON.stringify(envelope));
      let done = false;
      const finish = (fn, value) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        socket.close();
        fn(value);
      };
      const timer = setTimeout(() => finish(reject, Object.assign(new Error('UDP_RESPONSE_TIMEOUT'), {requestBytes: raw.length})), timeoutMs);
      socket.once('error', (error) => finish(reject, Object.assign(error, {requestBytes: raw.length})));
      socket.once('message', (response) => {
        try { finish(resolve, {value: JSON.parse(response.toString('utf8')), requestBytes: raw.length, responseBytes: response.length}); }
        catch (error) { finish(reject, Object.assign(error, {requestBytes: raw.length})); }
      });
      socket.send(raw, port, host, (error) => { if (error) finish(reject, Object.assign(error, {requestBytes: raw.length})); });
    });
  }

  let backendProcess, gatewayProcess, proxyProcess;
  const rows = [];
  try {
    backendProcess = spawnReady('python', [path.join(here, '..', 'day51', 'http_server.py'), '--port', '0', '--db', path.join(data, 'udp-study.sqlite')], 'backend');
    const backend = await backendProcess.ready;
    const backendBase = `http://${backend.host}:${backend.port}`;
    gatewayProcess = spawnReady('python', [path.join(here, 'udp_http_gateway.py'), '--backend-host', backend.host, '--backend-port', String(backend.port), '--port', '0'], 'gateway');
    const gateway = await gatewayProcess.ready;
    proxyProcess = spawnReady('python', [path.join(here, 'udp_datagram_proxy.py'), '--upstream-host', gateway.host, '--upstream-port', String(gateway.port), '--data-port', '0', '--control-port', '0'], 'proxy');
    const proxy = await proxyProcess.ready;
    const proxyControl = `http://${proxy.host}:${proxy.controlPort}`;
    let ordinal = 0;
    for (const B of [0, 1, 2]) for (const D of [2, 5]) for (const R of [4, 8])
      for (const dropPhase of ['REQUEST', 'RESPONSE']) for (const contractCase of ['IN_BOUND', 'B_PLUS_ONE'])
        for (let repeat = 1; repeat <= 3; repeat += 1) {
          ordinal += 1;
          const transmissionId = `U53-${String(ordinal).padStart(3, '0')}`;
          const currentProfile = profile(`U53-B${B}-D${D}-R${R}`, B, D, R);
          const bounds = calculateTimingBounds(currentProfile);
          const reset = await post(backendBase, '/__test/reset', {});
          const configuredDrops = contractCase === 'IN_BOUND' ? B : B + 1;
          await post(proxyControl, '/__udp_proxy/config', {transmissionId, dropPhase, dropAttempts: configuredDrops, oneWayDelayMs: D});
          const body = dropPhase === 'REQUEST' ? {profile: currentProfile, deadlineMs: bounds.certifiedDeadlineBoundMs} : bundleBody(transmissionId, reset.value.resourceSnapshotDigest);
          const endpoint = dropPhase === 'REQUEST' ? '/replicated-resource-timing/admit' : `/rdinp/v0.4/negotiations/${body.negotiationId}/bundle-reservations`;
          const maxAttempts = B + 1;
          const receiveTimeoutMs = 80;
          let response = null;
          let failures = 0;
          let requestBytes = 0;
          let responseBytes = 0;
          const started = performance.now();
          for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
            const envelope = {transmissionId, attempt, path: endpoint, body, headers: {'X-Request-ID': `${transmissionId}-${attempt}`}};
            try {
              const received = await udpAttempt(proxy.host, proxy.dataPort, envelope, receiveTimeoutMs);
              response = received.value;
              requestBytes = Math.max(requestBytes, received.requestBytes);
              responseBytes = Math.max(responseBytes, received.responseBytes);
              break;
            } catch (error) {
              failures += 1;
              requestBytes = Math.max(requestBytes, error.requestBytes ?? 0);
              if (attempt < maxAttempts) await new Promise((resolve) => setTimeout(resolve, R));
            }
          }
          const elapsedMs = Number((performance.now() - started).toFixed(3));
          const events = (await jsonRequest(proxyControl, `/__udp_proxy/events?transmissionId=${transmissionId}`)).value.events;
          const state = (await jsonRequest(backendBase, '/__test/state')).value;
          const eventCounts = Object.fromEntries([...new Set(events.map((event) => event.event))].sort().map((name) => [name, events.filter((event) => event.event === name).length]));
          const eventName = dropPhase === 'REQUEST' ? 'request_datagram_dropped' : 'response_datagram_dropped';
          const success = response !== null;
          const outcome = success ? (dropPhase === 'REQUEST' ? response.value.decision : response.value.messageType) : 'ASSUMPTION_BOUND_EXCEEDED';
          const expectedSuccess = contractCase === 'IN_BOUND';
          const stateSafe = dropPhase === 'REQUEST' ? state.bundleCount === 0 : state.bundleCount === 1 && state.resources[0].tentative === 8.5 && state.resources[1].tentative === 4.5;
          const eventsCorrect = (eventCounts[eventName] ?? 0) === configuredDrops && (expectedSuccess ? (eventCounts.response_datagram_delivered ?? 0) === 1 : (eventCounts.response_datagram_delivered ?? 0) === 0);
          const outcomeCorrect = expectedSuccess ? success && failures === B && ['ADMITTED', 'BUNDLE_RESERVED'].includes(outcome) : !success && failures === B + 1 && outcome === 'ASSUMPTION_BOUND_EXCEEDED';
          const observedDatagramBytes = Math.max(requestBytes, responseBytes, ...events.map((event) => event.bytes ?? 0));
          const singleDatagramPayload = observedDatagramBytes <= 1400;
          const modeledInBoundLossRecoveryMs = B * R;
          const observedSchedulerWaitBeforeFinalMs = contractCase === 'IN_BOUND' ? failures * (receiveTimeoutMs + R) : null;
          const inBoundTimerGapMs = contractCase === 'IN_BOUND' ? observedSchedulerWaitBeforeFinalMs - modeledInBoundLossRecoveryMs : null;
          const retryTimerSemanticsClosed = contractCase !== 'IN_BOUND' || B === 0;
          rows.push({trialId: transmissionId, profileId: currentProfile.profileId, repeat, B, D, R, dropPhase, contractCase, configuredDrops, attempts: success ? failures + 1 : failures, failures, success, outcome, requestBytes, responseBytes, maxObservedDatagramBytes: observedDatagramBytes, singleDatagramPayload, elapsedMs, receiveTimeoutMs, modeledInBoundLossRecoveryMs, observedSchedulerWaitBeforeFinalMs, inBoundTimerGapMs, retryTimerSemanticsClosed, stateSafe, eventsCorrect, noFalseCompletion: !(contractCase === 'B_PLUS_ONE' && success), serverBundleCount: state.bundleCount, eventCounts, semanticPassed: outcomeCorrect && stateSafe && eventsCorrect && singleDatagramPayload});
        }
    await post(proxyControl, '/__udp_proxy/shutdown', {});
    await post(backendBase, '/__test/shutdown', {});
  } finally {
    await terminate(proxyProcess?.child);
    await terminate(gatewayProcess?.child);
    await terminate(backendProcess?.child);
    fs.writeFileSync(path.join(data, 'backend-stderr.log'), stderr.backend);
    fs.writeFileSync(path.join(data, 'gateway-stderr.log'), stderr.gateway);
    fs.writeFileSync(path.join(data, 'proxy-stderr.log'), stderr.proxy);
  }
  fs.writeFileSync(path.join(data, 'udp-datagram-results.jsonl'), rows.map(JSON.stringify).join('\n') + '\n');
  const summary = {profiles: 12, matrixCells: 48, repeats: 3, trials: rows.length, semanticPassed: rows.filter((row) => row.semanticPassed).length, inBoundSucceeded: rows.filter((row) => row.contractCase === 'IN_BOUND' && row.success).length, breachesFailClosed: rows.filter((row) => row.contractCase === 'B_PLUS_ONE' && row.outcome === 'ASSUMPTION_BOUND_EXCEEDED' && row.noFalseCompletion).length, stateSafe: rows.filter((row) => row.stateSafe).length, eventsCorrect: rows.filter((row) => row.eventsCorrect).length, singleDatagramPayload: rows.filter((row) => row.singleDatagramPayload).length, maxObservedDatagramBytes: Math.max(...rows.map((row) => row.maxObservedDatagramBytes)), inBoundPositiveBLossRows: rows.filter((row) => row.contractCase === 'IN_BOUND' && row.B > 0).length, retryTimerSemanticsClosedRows: rows.filter((row) => row.retryTimerSemanticsClosed).length, timingIntegrationGate: 'BLOCKED_UNSPECIFIED_LOSS_DETECTION_TIMEOUT'};
  fs.writeFileSync(path.join(data, 'udp-datagram-run-summary.json'), JSON.stringify(summary, null, 2));
  console.log(JSON.stringify(summary));
  if (summary.semanticPassed !== summary.trials) process.exitCode = 1;
}

main().catch((error) => { console.error(error?.stack ?? error); process.exitCode = 1; });
