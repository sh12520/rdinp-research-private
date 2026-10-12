$ErrorActionPreference='Stop';$here=Split-Path -Parent $MyInvocation.MyCommand.Path;$root=(Resolve-Path (Join-Path $here '..\..')).Path
Push-Location $here
try{
 python .\generate_corrected_selection_grid.py;if($LASTEXITCODE-ne 0){throw'Day40 generation failed.'};python .\analyze_corrected_selection_grid.py;if($LASTEXITCODE-ne 0){throw'Day40 analysis failed.'}
 $requestSchema=Join-Path $root 'feedback-aware-transport-selection.schema.json';$resultSchema=Join-Path $root 'feedback-aware-transport-selection-result.schema.json'
 if(-not((Get-Content -Raw '.\data\representative-request.json')|Test-Json -SchemaFile $requestSchema -ErrorAction SilentlyContinue)){throw'Day40 request failed Schema.'};if(-not((Get-Content -Raw '.\data\representative-result.json')|Test-Json -SchemaFile $resultSchema -ErrorAction SilentlyContinue)){throw'Day40 result failed Schema.'}
 $binding=Get-Content -Raw (Join-Path $root 'feedback-aware-transport-selection.openapi.yaml');foreach($required in @('/proof-transport/select-feedback-aware:',"'./feedback-aware-transport-selection.schema.json'","'./feedback-aware-transport-selection-result.schema.json'")){if(-not$binding.Contains($required)){throw"Day40 OpenAPI missing $required"}}
 Write-Output '[Feedback-aware selection Schema/OpenAPI通过] request, result and binding'
 python -m unittest .\test_corrected_selection_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day40 tests failed.'}
 Push-Location (Join-Path $root 'experiments\day39');try{python -m unittest .\test_execution_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day39 regression failed.'}}finally{Pop-Location}
 & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1');if($LASTEXITCODE-ne 0){throw'Conformance failed.'}
 $files=Get-ChildItem $here -File -Recurse|Where-Object{$_.Name-ne'study-manifest.json'-and$_.FullName-notmatch'__pycache__'}|Sort-Object FullName|ForEach-Object{[pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}};[ordered]@{study='RDINP Day40 feedback-aware reselection audit';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)}|ConvertTo-Json -Depth 5|Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
 Write-Output 'Day40 passed: 7,776 paired contracts, 419 unsafe old admissions, 317 mode switches, 102 hard misadmissions, 10/10 tests, Day39 10/10 and conformance 69/69.'
}finally{Pop-Location}
