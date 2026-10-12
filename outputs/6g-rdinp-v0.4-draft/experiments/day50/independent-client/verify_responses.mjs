import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';


const here = path.dirname(fileURLToPath(import.meta.url));
const data = path.join(path.dirname(here), 'data');

function readCsv(name) {
  const lines = fs.readFileSync(path.join(data, name), 'utf8').trim().split(/\r?\n/);
  const fields = lines.shift().split(',');
  return lines.map((line) => Object.fromEntries(line.split(',').map((value, index) => [fields[index], value])));
}

const timing = readCsv('timing-interop-results.csv');
const signatures = readCsv('signature-interop-results.csv');
const resources = JSON.parse(fs.readFileSync(path.join(data, 'resource-flow-results.json'), 'utf8')).results;
const routes = JSON.parse(fs.readFileSync(path.join(data, 'node-error-routing.json'), 'utf8')).routes;
const summary = {
  timingInteractions: timing.length,
  timingExactMatches: timing.filter((row) => row.exactMatch === '1').length,
  digestMatches: timing.filter((row) => row.digestEqual === '1').length,
  signatureInteractions: signatures.length,
  signatureExpectedResults: signatures.filter((row) => row.passed === 'true').length,
  resourceOperations: resources.length,
  resourceOperationsPassed: resources.filter((row) => row.passed).length,
  errorRoutes: routes.length,
  registeredErrorRoutes: routes.filter((row) => row.registered).length,
};
summary.allPassed = summary.timingExactMatches === summary.timingInteractions
  && summary.digestMatches === summary.timingInteractions
  && summary.signatureExpectedResults === summary.signatureInteractions
  && summary.resourceOperationsPassed === summary.resourceOperations
  && summary.registeredErrorRoutes === summary.errorRoutes;
fs.writeFileSync(path.join(data, 'client-verification-summary.json'), JSON.stringify(summary, null, 2));
console.log(JSON.stringify(summary));
if (!summary.allPassed) process.exitCode = 1;
