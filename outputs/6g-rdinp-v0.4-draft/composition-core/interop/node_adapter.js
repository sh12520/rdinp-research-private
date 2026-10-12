'use strict';

const fs = require('node:fs');
const path = require('node:path');

const HERE = __dirname;
const CORE = path.dirname(HERE);
const TERMINAL = new Map([
  ['RESOURCE_COMMITTED', ['COMPLETED', 'CONFIRMED', false]],
  ['RESOURCE_REJECTED', ['REJECTED', 'REJECTED', false]],
  ['ASSUMPTION_BOUND_EXCEEDED', ['FAILED', 'UNKNOWN', false]],
  ['RECOVERY_REQUIRED', ['WORKING', 'UNKNOWN', true]],
]);

function loadTerminalOperation() {
  const text = fs.readFileSync(path.join(CORE, 'rdinp-composition.openapi.yaml'), 'utf8');
  const pathMatch = text.match(/^  (\/rdinp\/v0\.4\/negotiations\/\{negotiationId\}\/terminal):\s*$/m);
  const operationMatch = text.match(/^\s+operationId:\s+(getNegotiationTerminalRecord)\s*$/m);
  if (!pathMatch || !operationMatch) throw new Error('terminal OpenAPI operation missing');
  return { operationId: operationMatch[1], method: 'GET', path: pathMatch[1] };
}

function adapt(item) {
  if (!TERMINAL.has(item.terminalState)) throw new Error('unknown terminal state');
  const [a2a, disposition, recovery] = TERMINAL.get(item.terminalState);
  const operation = loadTerminalOperation();
  return {
    caseId: item.caseId,
    terminalState: item.terminalState,
    mappedA2aState: a2a,
    resourceDisposition: disposition,
    recoveryRequired: recovery,
    terminalOperationId: operation.operationId,
    terminalMethod: operation.method,
    terminalPath: operation.path,
  };
}

const input = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(`${JSON.stringify(input.map(adapt))}\n`);

