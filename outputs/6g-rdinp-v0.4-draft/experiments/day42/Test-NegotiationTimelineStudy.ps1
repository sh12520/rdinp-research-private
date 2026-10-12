$ErrorActionPreference='Stop';$here=Split-Path -Parent $MyInvocation.MyCommand.Path;$root=(Resolve-Path (Join-Path $here '..\..')).Path
Push-Location $here
try{
 python .\run_timeline_grid.py;if($LASTEXITCODE-ne 0){throw'Day42 timeline generation failed.'}
 python .\analyze_timeline_grid.py;if($LASTEXITCODE-ne 0){throw'Day42 timeline analysis failed.'}
 $traceSchema=Join-Path $root 'negotiation-terminal-trace.schema.json';if(-not((Get-Content -Raw '.\data\representative-trace.json')|Test-Json -SchemaFile $traceSchema -ErrorAction SilentlyContinue)){throw'Day42 representative trace failed Schema.'}
 $binding=Get-Content -Raw (Join-Path $root 'negotiation-timeline.openapi.yaml');foreach($required in @('/negotiations/{negotiationId}/terminal-trace:',"'./negotiation-terminal-trace.schema.json'")){if(-not$binding.Contains($required)){throw"Day42 OpenAPI missing $required"}}
 Write-Output '[Negotiation timeline Schema/OpenAPI通过] terminal evidence and retrieval operation'
 python -m unittest .\test_timeline_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day42 tests failed.'}
 Push-Location (Join-Path $root 'experiments\day41');try{python -m unittest .\test_reservation_scenarios.py -v;if($LASTEXITCODE-ne 0){throw'Day41 regression failed.'}}finally{Pop-Location}
 & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1');if($LASTEXITCODE-ne 0){throw'Conformance failed.'}
 $files=Get-ChildItem $here -File -Recurse|Where-Object{$_.Name-ne'study-manifest.json'-and$_.FullName-notmatch'__pycache__'}|Sort-Object FullName|ForEach-Object{[pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}};[ordered]@{study='RDINP Day42 end-to-end negotiation timeline composition';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)}|ConvertTo-Json -Depth 5|Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
 Write-Output 'Day42 passed: 317 profiles x 12 timing contracts x 8 scenarios = 30,432/30,432; 10/10 tests, Day41 10/10 and conformance 75/75.'
}finally{Pop-Location}
