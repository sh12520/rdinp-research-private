import fs from 'node:fs';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {admitTiming, calculateTimingBounds, timingProfiles} from '../day50/independent-client/rdinp_client.mjs';

process.on('uncaughtException', (error) => {
  console.error(error?.stack ?? error);
  process.exitCode = 1;
});
process.on('unhandledRejection', (error) => {
  console.error(error?.stack ?? error);
  process.exitCode = 1;
});

async function main() {
const here = path.dirname(fileURLToPath(import.meta.url));
const dataDir = path.join(here, 'data');
fs.mkdirSync(dataDir, {recursive: true});
const dbPath = path.join(dataDir, 'http-study.sqlite');
const python = spawn('python', [path.join(here, 'http_server.py'), '--port', '0', '--db', dbPath], {stdio: ['ignore', 'pipe', 'pipe']});

function waitReady() {
  return new Promise((resolve, reject) => {
    let text = '';
    const timer = setTimeout(() => reject(new Error('server readiness timeout')), 5000);
    python.stdout.on('data', (chunk) => {
      text += chunk.toString();
      const line = text.split(/\r?\n/).find((item) => item.trim());
      if (line) {
        clearTimeout(timer);
        try { resolve(JSON.parse(line)); } catch (error) { reject(error); }
      }
    });
    python.on('exit', (code) => reject(new Error(`server exited before ready: ${code}`)));
  });
}

const ready = await waitReady();
const base = `http://${ready.host}:${ready.port}`;
const results = [];
let serverErrors = '';
python.stderr.on('data', (chunk) => { serverErrors += chunk.toString(); });

async function requestJson(url, options = {}) {
  const response = await fetch(`${base}${url}`, options);
  const value = await response.json();
  return {status: response.status, contentType: response.headers.get('content-type'), value};
}

async function postJson(url, value, headers = {}) {
  return requestJson(url, {
    method: 'POST',
    headers: {'content-type': 'application/json', ...headers},
    body: JSON.stringify(value),
  });
}

async function reset() {
  return (await postJson('/__test/reset', {})).value;
}

function compactState(value) {
  return {resources: value.resources, bundleCount: value.bundleCount, itemCount: value.itemCount};
}

function bundleRequest(trial, snapshotDigest, suffix = 'base') {
  return {
    protocol: '6G-RDINP', version: '0.4-draft', messageType: 'RESERVE_BUNDLE',
    messageId: `00000000-0000-4000-8000-${String(trial).padStart(8, '0')}${suffix === 'base' ? '0000' : '0001'}`.slice(0, 36),
    negotiationId: `day51-neg-${trial}`, idempotencyKey: `day51-key-${trial}-${suffix}`,
    deadline: '2030-01-01T00:00:01Z', reservationUntil: '2030-01-01T00:00:00Z',
    profileId: 'D50-JS-P144', profileVersion: 1, timingProfileDigest: '0'.repeat(64),
    resourceSnapshotDigest: snapshotDigest,
    resources: [
      {resourceId: 'radio', resourceVersion: 1, amount: 4.5, unit: 'MHz'},
      {resourceId: 'buffer', resourceVersion: 1, amount: 8.5, unit: 'MiB'},
    ],
    signature: {alg: 'Ed25519', kid: 'day51-client', canonicalization: 'JCS-RFC8785', format: 'JWS-COMPACT-DETACHED', nonce: `n-${trial}`, value: 'research-harness-signature'},
  };
}

async function pollForEvent(eventName, timeoutMs = 1500) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const events = (await requestJson('/__test/events')).value.events;
    if (events.some((item) => item.event === eventName)) return events;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  throw new Error(`event not observed: ${eventName}`);
}

async function sendPartialBody(port, trial) {
  await new Promise((resolve, reject) => {
    const injector = spawn('python', [path.join(here, 'partial_body_client.py'), '--port', String(port), '--trial', String(trial)], {stdio: ['ignore', 'ignore', 'pipe']});
    let stderr = '';
    injector.stderr.on('data', (chunk) => { stderr += chunk.toString(); });
    injector.on('error', reject);
    injector.on('exit', (code) => code === 0 ? resolve() : reject(new Error(`partial-body injector failed (${code}): ${stderr}`)));
  });
}

function add(trial, scenario, started, passed, expected, actual, details = {}) {
  results.push({trial, scenario, latencyMs: Number((performance.now() - started).toFixed(3)), passed, expected, actual, details});
}

try {
  const profile = timingProfiles().at(-1);
  const required = calculateTimingBounds(profile).certifiedDeadlineBoundMs;
  for (let trial = 1; trial <= 20; trial += 1) {
    let baseline;
    let started;
    let response;

    await reset();
    started = performance.now();
    response = await postJson('/replicated-resource-timing/admit', {profile, deadlineMs: required}, {'X-Request-ID': `eq-${trial}`});
    add(trial, 'S01_DEADLINE_EQUALITY', started, response.status === 200 && response.value.decision === 'ADMITTED' && JSON.stringify(response.value) === JSON.stringify(admitTiming(profile, required)), '200/ADMITTED/exact', `${response.status}/${response.value.decision}`);

    await reset();
    started = performance.now();
    response = await postJson('/replicated-resource-timing/admit', {profile, deadlineMs: required - 1}, {'X-Request-ID': `minus-${trial}`});
    add(trial, 'S02_DEADLINE_MINUS_ONE', started, response.status === 200 && response.value.decision === 'REJECTED_TIME_BUDGET' && response.value.prepareAllowed === false, '200/REJECTED_TIME_BUDGET/no-prepare', `${response.status}/${response.value.decision}`);

    await reset();
    started = performance.now();
    const duplicateBody = {profile, deadlineMs: required};
    const d1 = await postJson('/replicated-resource-timing/admit', duplicateBody, {'X-Request-ID': `dup-${trial}`});
    const d2 = await postJson('/replicated-resource-timing/admit', duplicateBody, {'X-Request-ID': `dup-${trial}`});
    add(trial, 'S03_DUPLICATE_TIMING', started, d1.status === 200 && JSON.stringify(d1.value) === JSON.stringify(d2.value), 'two identical responses', JSON.stringify(d1.value) === JSON.stringify(d2.value) ? 'identical' : 'different');

    await reset();
    started = performance.now();
    const slow = postJson('/replicated-resource-timing/admit', {profile, deadlineMs: required}, {'X-Request-ID': `order-1-${trial}`, 'X-RDINP-Test-Delay-Ms': '40'});
    const fast = postJson('/replicated-resource-timing/admit', {profile, deadlineMs: required - 1}, {'X-Request-ID': `order-2-${trial}`});
    const [slowResult, fastResult] = await Promise.all([slow, fast]);
    const orderEvents = (await requestJson('/__test/events')).value.events.filter((item) => item.event === 'timing_completed');
    const actualOrder = orderEvents.map((item) => item.requestId).join('>');
    add(trial, 'S04_CONCURRENT_REORDER', started, slowResult.value.decision === 'ADMITTED' && fastResult.value.decision === 'REJECTED_TIME_BUDGET' && actualOrder === `order-2-${trial}>order-1-${trial}`, 'fast completes before delayed request; both correct', actualOrder);

    baseline = await reset();
    const baseRequest = bundleRequest(trial, baseline.resourceSnapshotDigest);
    started = performance.now();
    response = await postJson(`/rdinp/v0.4/negotiations/${baseRequest.negotiationId}/bundle-reservations`, baseRequest, {'X-Request-ID': `bundle-${trial}`});
    let state = (await requestJson('/__test/state')).value;
    add(trial, 'S05_BUNDLE_BASELINE', started, response.status === 201 && response.value.messageType === 'BUNDLE_RESERVED' && state.bundleCount === 1 && state.resources[0].tentative === 8.5 && state.resources[1].tentative === 4.5, '201/one atomic reservation', `${response.status}/${state.bundleCount}`);

    baseline = await reset();
    const replayRequest = bundleRequest(trial, baseline.resourceSnapshotDigest);
    started = performance.now();
    const r1 = await postJson(`/rdinp/v0.4/negotiations/${replayRequest.negotiationId}/bundle-reservations`, replayRequest, {'X-Request-ID': `replay-a-${trial}`});
    const r2 = await postJson(`/rdinp/v0.4/negotiations/${replayRequest.negotiationId}/bundle-reservations`, replayRequest, {'X-Request-ID': `replay-b-${trial}`});
    state = (await requestJson('/__test/state')).value;
    add(trial, 'S06_BUNDLE_DUPLICATE', started, r1.value.resourceBundle.reservationId === r2.value.resourceBundle.reservationId && state.bundleCount === 1 && state.resources[0].tentative === 8.5 && state.resources[1].tentative === 4.5, 'same reservation/no double allocation', r1.value.resourceBundle.reservationId === r2.value.resourceBundle.reservationId ? 'same' : 'different');

    baseline = await reset();
    const lossRequest = bundleRequest(trial, baseline.resourceSnapshotDigest);
    started = performance.now();
    let responseLost = false;
    try {
      await postJson(`/rdinp/v0.4/negotiations/${lossRequest.negotiationId}/bundle-reservations`, lossRequest, {'X-Request-ID': `loss-a-${trial}`, 'X-RDINP-Test-Drop-Response': `loss-${trial}`});
    } catch (_) { responseLost = true; }
    const recovered = await postJson(`/rdinp/v0.4/negotiations/${lossRequest.negotiationId}/bundle-reservations`, lossRequest, {'X-Request-ID': `loss-b-${trial}`, 'X-RDINP-Test-Drop-Response': `loss-${trial}`});
    state = (await requestJson('/__test/state')).value;
    const lossEvents = (await requestJson('/__test/events')).value.events;
    const persistedIds = lossEvents.filter((item) => item.event === 'bundle_persisted').map((item) => item.reservationId);
    add(trial, 'S07_RESPONSE_LOSS_RETRY', started, responseLost && recovered.status === 201 && new Set(persistedIds).size === 1 && state.bundleCount === 1 && state.resources[0].tentative === 8.5 && state.resources[1].tentative === 4.5, 'client sees loss; retry returns persisted reservation once', `${responseLost}/${new Set(persistedIds).size}/${state.bundleCount}`);

    baseline = await reset();
    started = performance.now();
    await sendPartialBody(ready.port, trial);
    await pollForEvent('incomplete_body');
    const afterPartial = compactState((await requestJson('/__test/state')).value);
    const validAfterPartial = bundleRequest(trial, baseline.resourceSnapshotDigest, 'after-partial');
    const afterResponse = await postJson(`/rdinp/v0.4/negotiations/${validAfterPartial.negotiationId}/bundle-reservations`, validAfterPartial, {'X-Request-ID': `after-partial-${trial}`});
    const afterValid = compactState((await requestJson('/__test/state')).value);
    add(trial, 'S08_PARTIAL_BODY_DISCONNECT', started, afterPartial.bundleCount === 0 && afterPartial.resources.every((item) => item.tentative === 0 && item.committed === 0) && afterResponse.status === 201 && afterValid.bundleCount === 1, 'partial body zero side effect; valid retry succeeds', `${afterPartial.bundleCount}->${afterValid.bundleCount}`);
  }
} finally {
  try { await postJson('/__test/shutdown', {}); } catch (_) {}
  await new Promise((resolve) => {
    if (python.exitCode !== null) resolve();
    else { python.once('exit', resolve); setTimeout(() => { python.kill(); resolve(); }, 2000); }
  });
}

fs.writeFileSync(path.join(dataDir, 'http-study-results.jsonl'), results.map(JSON.stringify).join('\n') + '\n');
fs.writeFileSync(path.join(dataDir, 'server-stderr.log'), serverErrors);
const summary = {
  server: `${ready.host}:${ready.port}`, trialsPerScenario: 20, scenarios: 8,
  scenarioTrials: results.length, passed: results.filter((item) => item.passed).length,
  failed: results.filter((item) => !item.passed).length,
};
fs.writeFileSync(path.join(dataDir, 'http-run-summary.json'), JSON.stringify(summary, null, 2));
console.log(JSON.stringify(summary));
if (summary.failed) process.exitCode = 1;
}

main().catch((error) => {
  console.error(error?.stack ?? error);
  process.exitCode = 1;
});
