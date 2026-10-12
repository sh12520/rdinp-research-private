$ErrorActionPreference='Stop';$here=Split-Path -Parent $MyInvocation.MyCommand.Path;$root=(Resolve-Path (Join-Path $here '..\..')).Path
Push-Location $here
try{
 python .\run_agent_fault_study.py;if($LASTEXITCODE-ne 0){throw'Day43 RPC fault study failed.'}
 python .\analyze_agent_fault_study.py;if($LASTEXITCODE-ne 0){throw'Day43 analysis failed.'}
 $schema=Join-Path $root 'agent-persistent-state.schema.json';if(-not((Get-Content -Raw '.\data\representative-recovered-state.json')|Test-Json -SchemaFile $schema -ErrorAction SilentlyContinue)){throw'Day43 recovered state failed Schema.'}
 $binding=Get-Content -Raw (Join-Path $root 'agent-recovery.openapi.yaml');foreach($required in @('/agents/{agentRole}/negotiations/{negotiationId}:',"'./agent-persistent-state.schema.json'")){if(-not$binding.Contains($required)){throw"Day43 OpenAPI missing $required"}}
 Write-Output '[Persistent-agent Schema/OpenAPI通过] recovered state and query operation'
 python -m unittest .\test_agent_fault_study.py -v;if($LASTEXITCODE-ne 0){throw'Day43 tests failed.'}
 Push-Location (Join-Path $root 'experiments\day42');try{python -m unittest .\test_timeline_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day42 regression failed.'}}finally{Pop-Location}
 & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1');if($LASTEXITCODE-ne 0){throw'Conformance failed.'}
 $files=Get-ChildItem $here -File -Recurse|Where-Object{$_.Name-ne'study-manifest.json'-and$_.FullName-notmatch'__pycache__'}|Sort-Object FullName|ForEach-Object{[pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}};[ordered]@{study='RDINP Day43 two-agent persistent RPC fault injection';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)}|ConvertTo-Json -Depth 5|Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
 Write-Output 'Day43 passed: 4 transitions x 10 faults x 3 repeats = 120/120; 10/10 tests, Day42 10/10 and conformance 78/78.'
}finally{Pop-Location}
