#!/usr/bin/env node
'use strict';

// Independent arithmetic oracle for the local V0.5 lease-release candidate.
// It consumes six canonical decimal arguments, not an untrusted protocol plan.
const MAX_SAFE = BigInt(Number.MAX_SAFE_INTEGER);

function isSafeNonnegative(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function result(errors, fields = {}) {
  return {
    arithmeticallyConsistent: errors.length === 0,
    errors,
    resourceLeaseProofStatus: 'OPEN',
    schedulerBoundEvidenceStatus: 'UNVERIFIED_INPUT',
    qualificationStatus: 'SYNTHETIC_ONLY',
    fullProtocolQualified: false,
    ...fields,
  };
}

function auditReleaseSchedule(plan, leaseAnchorMs, wakeupLagMs, releaseTxMs) {
  const errors = [];
  if (!plan || typeof plan !== 'object' || Array.isArray(plan)) plan = {};
  const leaseMs = plan.resourceLeaseMs;
  const budgetMs = plan.resourceReleaseBudgetMs;
  const declaredDeadlineMs = plan.resourceReleaseDeadlineMs;

  const values = [
    ['leaseAnchorMs', leaseAnchorMs],
    ['resourceLeaseMs', leaseMs],
    ['resourceReleaseBudgetMs', budgetMs],
    ['maxExpiryToReleaseStartMs', wakeupLagMs],
    ['releaseTransactionBoundMs', releaseTxMs],
  ];
  for (const [name, value] of values) {
    if (!isSafeNonnegative(value)) errors.push(`${name} must be a nonnegative safe integer`);
  }
  if (isSafeNonnegative(leaseMs) && leaseMs === 0) errors.push('resourceLeaseMs must be positive');
  if (isSafeNonnegative(budgetMs) && budgetMs === 0) errors.push('resourceReleaseBudgetMs must be positive');
  if (!isSafeNonnegative(declaredDeadlineMs)) {
    errors.push('resourceReleaseDeadlineMs must be a nonnegative safe integer');
  }
  if (errors.length) return result(errors);

  const lease = BigInt(leaseMs);
  const budget = BigInt(budgetMs);
  const deadline = BigInt(declaredDeadlineMs);
  const start = BigInt(leaseAnchorMs);
  const wakeup = BigInt(wakeupLagMs);
  const transaction = BigInt(releaseTxMs);
  const relativeDeadline = lease + budget;
  if (relativeDeadline > MAX_SAFE) {
    errors.push('lease plus release budget exceeds the cross-runtime exact integer limit');
  } else if (deadline !== relativeDeadline) {
    errors.push('plan release deadline must equal lease plus release budget');
  }

  const expiry = start + lease;
  const absoluteDeadline = start + deadline;
  const work = wakeup + transaction;
  const worstCompletion = expiry + work;
  const checked = [
    ['absolute lease expiry', expiry],
    ['absolute release deadline', absoluteDeadline],
    ['expiry-to-release work', work],
    ['worst-case release completion', worstCompletion],
  ];
  for (const [label, value] of checked) {
    if (value > MAX_SAFE) errors.push(`${label} exceeds the cross-runtime exact integer limit`);
  }
  if (work > budget) {
    errors.push('scheduler wakeup plus release transaction must fit resourceReleaseBudgetMs');
  }

  const toSafeNumber = value => value <= MAX_SAFE ? Number(value) : null;
  return result(errors, {
    lease_expires_server_monotonic_ms: toSafeNumber(expiry),
    release_deadline_server_monotonic_ms: toSafeNumber(absoluteDeadline),
    worst_case_release_complete_server_monotonic_ms: toSafeNumber(worstCompletion),
    remaining_release_margin_ms: work <= budget ? Number(budget - work) : null,
  });
}

function parseSafeDecimal(text, name, errors) {
  if (typeof text !== 'string' || !/^(0|[1-9][0-9]*)$/.test(text)) {
    errors.push(`${name} must be a canonical nonnegative decimal integer`);
    return null;
  }
  const value = BigInt(text);
  if (value > MAX_SAFE) {
    errors.push(`${name} exceeds the cross-runtime exact integer limit`);
    return null;
  }
  return Number(value);
}

function main(argv) {
  if (argv.length !== 6) {
    process.stdout.write(JSON.stringify(result(['expected six integer arguments'])) + '\n');
    return 2;
  }
  const names = ['resourceLeaseMs', 'resourceReleaseBudgetMs',
    'resourceReleaseDeadlineMs', 'leaseAnchorMs',
    'maxExpiryToReleaseStartMs', 'releaseTransactionBoundMs'];
  const errors = [];
  const parsed = argv.map((value, index) => parseSafeDecimal(value, names[index], errors));
  if (errors.length) {
    process.stdout.write(JSON.stringify(result(errors)) + '\n');
    return 1;
  }
  const [lease, budget, deadline, start, wakeup, transaction] = parsed;
  const audited = auditReleaseSchedule({
    resourceLeaseMs: lease,
    resourceReleaseBudgetMs: budget,
    resourceReleaseDeadlineMs: deadline,
  }, start, wakeup, transaction);
  process.stdout.write(JSON.stringify(audited) + '\n');
  return audited.arithmeticallyConsistent ? 0 : 1;
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));

module.exports = { auditReleaseSchedule };
