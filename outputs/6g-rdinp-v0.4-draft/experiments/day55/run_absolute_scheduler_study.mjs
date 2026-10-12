import fs from 'node:fs';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {calculateTimingBounds} from '../day50/independent-client/rdinp_client.mjs';
import {executeAbsoluteRetry} from './absolute_retry_client.mjs';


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
        if (line) { clearTimeout(timer); try { resolve(JSON.parse(line)); } catch (error) { reject(error); } }
      });
      child.once('error', reject);
      child.once('exit', (code) => reject(new Error(`${name} exited before readiness: ${code}`)));
    });
    return {child, ready};
  }
  async function request(base, endpoint, options = {}) {
    const response = await fetch(`${base}${endpoint}`, options);
    return {status: response.status, value: await response.json()};
  }
  function post(base, endpoint, value) { return request(base, endpoint, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(value)}); }
  async function terminate(child) {
    if (!child || child.exitCode !== null) return;
    child.kill();
    await new Promise((resolve) => { const timer = setTimeout(resolve, 1500); child.once('exit', () => { clearTimeout(timer); resolve(); }); });
  }
  function profile(id, B, D, R) {
    return {protocol:'6G-RDINP',version:'0.4-draft',messageType:'REPLICATED_RESOURCE_TIMING_PROFILE',profileId:id,boundedConsecutiveLosses:B,retryIntervalMs:R,maxOneWayDelayMs:D,maxProcessingMs:2,maxSecurityProcessingMs:2,fragmentPayloadBytes:1024,proofWireBytes:3076,proofFragments:4,certifiedEncodeMs:2,maxReassemblyMs:3,certifiedVerifyMs:2,certifiedPersistMs:3,clockErrorMs:1,restartBoundMs:20};
  }
  function bundleBody(id, digest) {
    return {protocol:'6G-RDINP',version:'0.4-draft',messageType:'RESERVE_BUNDLE',messageId:`00000000-0000-4000-8000-${id.padEnd(12,'0').slice(0,12)}`,negotiationId:id,idempotencyKey:`key-${id}`,deadline:'2030-01-01T00:00:01Z',reservationUntil:'2030-01-01T00:00:00Z',profileId:id,profileVersion:1,timingProfileDigest:'0'.repeat(64),resourceSnapshotDigest:digest,resources:[{resourceId:'radio',resourceVersion:1,amount:4.5,unit:'MHz'},{resourceId:'buffer',resourceVersion:1,amount:8.5,unit:'MiB'}],signature:{alg:'Ed25519',kid:'d55',canonicalization:'JCS-RFC8785',format:'JWS-COMPACT-DETACHED',nonce:id,value:'harness'}};
  }
  function makeEnvelope(transmissionId, endpoint, body) {
    return (attempt) => ({transmissionId, attempt, path:endpoint, body, headers:{'X-Request-ID':`${transmissionId}-${attempt}`}});
  }
  function sleep(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

  let backendProcess, gatewayProcess, proxyProcess;
  const rows = [];
  try {
    backendProcess = spawnReady('python', [path.join(here, '..', 'day51', 'http_server.py'), '--port', '0', '--db', path.join(data, 'absolute-scheduler.sqlite')], 'backend');
    const backend = await backendProcess.ready;
    const backendBase = `http://${backend.host}:${backend.port}`;
    gatewayProcess = spawnReady('python', [path.join(here, '..', 'day53', 'udp_http_gateway.py'), '--backend-host', backend.host, '--backend-port', String(backend.port), '--port', '0'], 'gateway');
    const gateway = await gatewayProcess.ready;
    proxyProcess = spawnReady('python', [path.join(here, '..', 'day53', 'udp_datagram_proxy.py'), '--upstream-host', gateway.host, '--upstream-port', String(gateway.port), '--data-port', '0', '--control-port', '0'], 'proxy');
    const proxy = await proxyProcess.ready;
    const proxyControl = `http://${proxy.host}:${proxy.controlPort}`;
    let ordinal = 0;

    async function runTrial({scenario, B, R, D, dropPhase, configuredDrops, repeat, S = 80, deadlineDelta = 0, expectAttempts = null, expectAcceptedAttempt = null}) {
      ordinal += 1;
      const id = `A55-${String(ordinal).padStart(3,'0')}`;
      const currentProfile = profile(`A55-B${B}-D${D}-R${R}`, B, D, R);
      const reset = await post(backendBase, '/__test/reset', {});
      await post(proxyControl, '/__udp_proxy/config', {transmissionId:id,dropPhase,dropAttempts:configuredDrops,oneWayDelayMs:D});
      const bounds = calculateTimingBounds(currentProfile);
      const body = dropPhase === 'REQUEST' ? {profile:currentProfile,deadlineMs:bounds.certifiedDeadlineBoundMs} : bundleBody(id, reset.value.resourceSnapshotDigest);
      const endpoint = dropPhase === 'REQUEST' ? '/replicated-resource-timing/admit' : `/rdinp/v0.4/negotiations/${body.negotiationId}/bundle-reservations`;
      const result = await executeAbsoluteRetry({host:proxy.host,port:proxy.dataPort,transmissionId:id,envelopeFactory:makeEnvelope(id,endpoint,body),boundedLosses:B,retryIntervalMs:R,successfulResponseBoundMs:S,deadlineMs:B*R+S+deadlineDelta,schedulerToleranceMs:20});
      // A response can terminate the client while already-sent retries remain in
      // the user-space proxy. Drain them before observing state or resetting the
      // backend for the next trial, so trials remain causally isolated.
      if (deadlineDelta >= 0) await sleep((B + 1) * 2 * D + 50);
      const proxyEvents = (await request(proxyControl, `/__udp_proxy/events?transmissionId=${id}`)).value.events;
      const state = (await request(backendBase, '/__test/state')).value;
      const eventCounts = Object.fromEntries([...new Set(proxyEvents.map((event)=>event.event))].sort().map((name)=>[name,proxyEvents.filter((event)=>event.event===name).length]));
      const expectedOutcome = deadlineDelta < 0 ? 'REJECTED_TIME_BUDGET' : (scenario === 'B_PLUS_ONE' ? 'ASSUMPTION_BOUND_EXCEEDED' : 'RESPONSE_ACCEPTED');
      const outcomeCorrect = result.outcome === expectedOutcome;
      const stateSafe = dropPhase === 'REQUEST' || deadlineDelta < 0 ? state.bundleCount === 0 : state.bundleCount === 1 && state.resources[0].tentative === 8.5 && state.resources[1].tentative === 4.5;
      const attemptsCorrect = expectAttempts === null ? (deadlineDelta < 0 ? result.attemptsSent === 0 : result.attemptsSent === B+1) : result.attemptsSent === expectAttempts;
      const acceptedAttemptCorrect = expectAcceptedAttempt === null || result.acceptedResponseAttempt === expectAcceptedAttempt;
      const absoluteSchedule = result.events.filter((event)=>event.event==='SEND').every((event)=>event.plannedAtMs === (event.attempt-1)*R);
      const noUnprofiledWait = result.unprofiledWaitMs === 0;
      const lateSendCount = result.events.filter((event)=>event.event==='SEND' && event.actualAtMs > result.plannedGuardMs).length;
      const safetyPassed = stateSafe && lateSendCount === 0 && result.attemptsSent <= B+1 && (deadlineDelta >= 0 || result.attemptsSent === 0);
      rows.push({trialId:id,scenario,B,R,D,S,dropPhase,configuredDrops,repeat,deadlineDelta,outcome:result.outcome,attemptsSent:result.attemptsSent,acceptedResponseAttempt:result.acceptedResponseAttempt,plannedGuardMs:result.plannedGuardMs,terminalAtMs:result.terminalAtMs,cancelledRetries:result.cancelledRetries,retryTimesMs:result.retryTimesMs,maxSendJitterMs:result.maxSendJitterMs,schedulerToleranceMs:result.schedulerToleranceMs,schedulerDiagnosticPass:result.schedulerDiagnosticPass,unprofiledWaitMs:result.unprofiledWaitMs,absoluteSchedule,noUnprofiledWait,stateSafe,lateSendCount,safetyPassed,eventCounts,events:result.events,passed:outcomeCorrect&&stateSafe&&attemptsCorrect&&acceptedAttemptCorrect&&absoluteSchedule&&noUnprofiledWait});
    }

    for (const B of [0,1,2]) for (const R of [30,50]) for (const D of [2,5]) for (const dropPhase of ['REQUEST','RESPONSE']) for (const scenario of ['IN_BOUND','B_PLUS_ONE']) for (let repeat=1; repeat<=3; repeat+=1) {
      await runTrial({scenario,B,R,D,dropPhase,configuredDrops:scenario==='IN_BOUND'?B:B+1,repeat});
    }
    for (const dropPhase of ['REQUEST','RESPONSE']) for (let repeat=1; repeat<=10; repeat+=1) {
      await runTrial({scenario:'EARLY_RESPONSE_CANCELS',B:2,R:100,D:70,dropPhase,configuredDrops:0,repeat,S:300,expectAttempts:2,expectAcceptedAttempt:1});
    }
    for (const B of [0,1,2]) for (const R of [30,50]) for (const dropPhase of ['REQUEST','RESPONSE']) {
      await runTrial({scenario:'DEADLINE_MINUS_ONE',B,R,D:2,dropPhase,configuredDrops:0,repeat:1,deadlineDelta:-1,expectAttempts:0});
    }
    await post(proxyControl, '/__udp_proxy/shutdown', {});
    await post(backendBase, '/__test/shutdown', {});
  } finally {
    await terminate(proxyProcess?.child); await terminate(gatewayProcess?.child); await terminate(backendProcess?.child);
    fs.writeFileSync(path.join(data,'backend-stderr.log'),stderr.backend); fs.writeFileSync(path.join(data,'gateway-stderr.log'),stderr.gateway); fs.writeFileSync(path.join(data,'proxy-stderr.log'),stderr.proxy);
  }
  fs.writeFileSync(path.join(data,'absolute-scheduler-results.jsonl'),rows.map(JSON.stringify).join('\n')+'\n');
  const summary={trials:rows.length,expectedOutcomePassed:rows.filter((row)=>row.passed).length,safetyPassed:rows.filter((row)=>row.safetyPassed).length,coreTrials:rows.filter((row)=>['IN_BOUND','B_PLUS_ONE'].includes(row.scenario)).length,cancellationTrials:rows.filter((row)=>row.scenario==='EARLY_RESPONSE_CANCELS').length,preAdmissionTrials:rows.filter((row)=>row.scenario==='DEADLINE_MINUS_ONE').length,absoluteSchedule:rows.filter((row)=>row.absoluteSchedule).length,noUnprofiledWait:rows.filter((row)=>row.noUnprofiledWait).length,lateSends:rows.reduce((total,row)=>total+row.lateSendCount,0),schedulerDiagnosticPass:rows.filter((row)=>row.schedulerDiagnosticPass).length,maxObservedSendJitterMs:Math.max(...rows.map((row)=>row.maxSendJitterMs)),deterministicTimingGate:'BLOCKED_LOCAL_SCHEDULER_BOUND',productionSchemaChanged:false,nextGate:'DAY56_FORMAL_TIMER_REFINEMENT_WITH_LOCAL_DISPATCH_BOUND'};
  fs.writeFileSync(path.join(data,'absolute-scheduler-run-summary.json'),JSON.stringify(summary,null,2));
  console.log(JSON.stringify(summary));
  if(summary.safetyPassed!==summary.trials || summary.lateSends!==0)process.exitCode=1;
}

process.on('unhandledRejection',(error)=>{console.error(error?.stack??error);process.exitCode=1;});
main().catch((error)=>{console.error(error?.stack??error);process.exitCode=1;});
