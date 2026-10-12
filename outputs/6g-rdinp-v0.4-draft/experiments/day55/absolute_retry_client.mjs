import dgram from 'node:dgram';


export function executeAbsoluteRetry({host, port, transmissionId, envelopeFactory, boundedLosses, retryIntervalMs, successfulResponseBoundMs, deadlineMs, schedulerToleranceMs = 20}) {
  const guardMs = boundedLosses * retryIntervalMs + successfulResponseBoundMs;
  const maxAttempts = boundedLosses + 1;
  if (!Number.isInteger(deadlineMs) || deadlineMs < guardMs) {
    return Promise.resolve({
      outcome: 'REJECTED_TIME_BUDGET', attemptsSent: 0, acceptedResponseAttempt: null,
      plannedGuardMs: guardMs, terminalAtMs: 0, cancelledRetries: maxAttempts,
      retryTimesMs: Array.from({length: maxAttempts}, (_, index) => index * retryIntervalMs),
      events: [{event: 'PRE_ADMISSION_REJECT', atMs: 0, requiredDeadlineMs: guardMs, deadlineMs}],
      maxSendJitterMs: 0, schedulerToleranceMs, schedulerDiagnosticPass: true, unprofiledWaitMs: 0,
    });
  }
  return new Promise((resolve, reject) => {
    const socket = dgram.createSocket('udp4');
    const timers = [];
    const events = [];
    const retryTimesMs = Array.from({length: maxAttempts}, (_, index) => index * retryIntervalMs);
    let start = 0;
    let terminal = false;
    let attemptsSent = 0;
    let acceptedResponseAttempt = null;
    const jitters = [];

    function elapsed() { return performance.now() - start; }
    function finish(outcome, terminalAtMs, response = null) {
      if (terminal) return;
      terminal = true;
      for (const timer of timers) clearTimeout(timer);
      const cancelledRetries = maxAttempts - attemptsSent;
      events.push({event: 'TERMINAL', atMs: Number(terminalAtMs.toFixed(3)), outcome});
      socket.close();
      const maxSendJitterMs = jitters.length ? Math.max(...jitters.map(Math.abs)) : 0;
      resolve({
        outcome, attemptsSent, acceptedResponseAttempt, response,
        plannedGuardMs: guardMs, terminalAtMs: Number(terminalAtMs.toFixed(3)),
        cancelledRetries, retryTimesMs, events,
        maxSendJitterMs: Number(maxSendJitterMs.toFixed(3)), schedulerToleranceMs,
        schedulerDiagnosticPass: maxSendJitterMs <= schedulerToleranceMs,
        unprofiledWaitMs: 0,
      });
    }
    socket.on('error', (error) => {
      if (!terminal) {
        terminal = true;
        for (const timer of timers) clearTimeout(timer);
        socket.close();
        reject(error);
      }
    });
    socket.on('message', (raw) => {
      const receivedAt = elapsed();
      let value;
      try { value = JSON.parse(raw.toString('utf8')); }
      catch (_) { events.push({event: 'INVALID_RESPONSE', atMs: Number(receivedAt.toFixed(3)), reason: 'INVALID_JSON'}); return; }
      const matching = value.transmissionId === transmissionId && Number.isInteger(value.attempt)
        && value.attempt >= 1 && value.attempt <= maxAttempts && value.protocolVersion === '0.4-draft';
      events.push({event: matching ? 'MATCHING_RESPONSE' : 'UNMATCHED_RESPONSE', atMs: Number(receivedAt.toFixed(3)), responseAttempt: value.attempt ?? null});
      if (!matching) return;
      if (receivedAt <= guardMs) {
        acceptedResponseAttempt = value.attempt;
        finish('RESPONSE_ACCEPTED', receivedAt, value);
      } else {
        events.push({event: 'LATE_RESPONSE_IGNORED', atMs: Number(receivedAt.toFixed(3)), responseAttempt: value.attempt});
      }
    });
    socket.bind(0, '127.0.0.1', () => {
      start = performance.now();
      events.push({event: 'SCHEDULE_ARMED', atMs: 0, retryTimesMs, guardMs});
      retryTimesMs.forEach((plannedAtMs, index) => {
        const timer = setTimeout(() => {
          if (terminal) return;
          const actualAtMs = elapsed();
          if (actualAtMs > guardMs) {
            events.push({event: 'MISSED_SEND_DEADLINE', attempt: index + 1, plannedAtMs, actualAtMs: Number(actualAtMs.toFixed(3))});
            finish('LOCAL_SCHEDULER_OVERRUN', actualAtMs);
            return;
          }
          const jitterMs = actualAtMs - plannedAtMs;
          jitters.push(jitterMs);
          const attempt = index + 1;
          const raw = Buffer.from(JSON.stringify(envelopeFactory(attempt)));
          attemptsSent += 1;
          events.push({event: 'SEND', attempt, plannedAtMs, actualAtMs: Number(actualAtMs.toFixed(3)), jitterMs: Number(jitterMs.toFixed(3)), bytes: raw.length});
          socket.send(raw, port, host);
        }, plannedAtMs);
        timers.push(timer);
      });
      const guardTimer = setTimeout(() => {
        if (!terminal) {
          const actualAtMs = elapsed();
          finish(actualAtMs - guardMs > schedulerToleranceMs ? 'LOCAL_SCHEDULER_OVERRUN' : 'ASSUMPTION_BOUND_EXCEEDED', actualAtMs);
        }
      }, guardMs);
      timers.push(guardTimer);
    });
  });
}
