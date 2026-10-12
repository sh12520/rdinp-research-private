[CmdletBinding()]
param(
    [switch]$Run
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$capabilityPath = Join-Path $here 'data\environment-capability.json'
$validationPath = Join-Path $here 'data\package-validation.json'

& pwsh -NoProfile -File (Join-Path $here 'probe_environment.ps1') | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Environment probe failed.' }
$capability = Get-Content -Raw -LiteralPath $capabilityPath | ConvertFrom-Json

if (-not $capability.environmentReady) {
    Write-Output "Kernel baseline blocked: $($capability.gate). Follow INSTALL-PREREQUISITES.md, then rerun this command."
    exit 2
}

if (-not $Run) {
    Write-Output 'Environment gate passed. Re-run with -Run to create the three WSL namespaces and execute the kernel baseline.'
    exit 0
}

$linuxPath = (& wsl.exe -u root -- wslpath -a -u $here | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or -not $linuxPath) { throw 'Could not translate the Day57 directory into a WSL path.' }

$baselineScript = @'
set -euo pipefail
cd "$1"
bash ./linux/setup-netns.sh
trap 'bash ./linux/cleanup-netns.sh' EXIT
bash ./linux/verify-empty-baseline.sh ./data/kernel-baseline
bash ./linux/cleanup-netns.sh
trap - EXIT
'@

& wsl.exe -u root -- bash -lc $baselineScript _ $linuxPath
if ($LASTEXITCODE -ne 0) { throw 'Kernel baseline failed; the scoped cleanup trap was invoked.' }

& pwsh -NoProfile -File (Join-Path $here 'Test-EnvironmentReadiness.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Post-baseline evidence validation failed.' }
$validation = Get-Content -Raw -LiteralPath $validationPath | ConvertFrom-Json
if ($validation.kernelEvidenceGate -ne 'PASS') {
    throw "Kernel baseline ended without the complete five-part evidence chain: $($validation.kernelEvidenceGate)."
}

Write-Output 'Day57 kernel baseline passed with pcap, qdisc, iptables, client and server evidence.'
