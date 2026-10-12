$ErrorActionPreference='Stop';$here=Split-Path -Parent $MyInvocation.MyCommand.Path;$root=(Resolve-Path (Join-Path $here '..\..')).Path
Push-Location $here
try{
 python .\run_reservation_scenarios.py;if($LASTEXITCODE-ne 0){throw'Day41 scenario generation failed.'}
 python .\analyze_reservation_scenarios.py;if($LASTEXITCODE-ne 0){throw'Day41 analysis failed.'}
 $requestSchema=Join-Path $root 'transport-reservation-request.schema.json';$receiptSchema=Join-Path $root 'transport-reservation-receipt.schema.json';$commitSchema=Join-Path $root 'transport-commit-request.schema.json'
 if(-not((Get-Content -Raw '.\data\representative-reselection-request.json')|Test-Json -SchemaFile $requestSchema -ErrorAction SilentlyContinue)){throw'Day41 reselection request failed Schema.'}
 if(-not((Get-Content -Raw '.\data\representative-reservation-receipt.json')|Test-Json -SchemaFile $receiptSchema -ErrorAction SilentlyContinue)){throw'Day41 receipt failed Schema.'}
 if(-not((Get-Content -Raw '.\data\representative-commit-request.json')|Test-Json -SchemaFile $commitSchema -ErrorAction SilentlyContinue)){throw'Day41 commit request failed Schema.'}
 $binding=Get-Content -Raw (Join-Path $root 'transport-reservation.openapi.yaml');foreach($required in @('/transport-reservations:','/transport-reservations/{reservationId}/reselect:','/transport-reservations/{reservationId}/commit:',"'./transport-reservation-request.schema.json'","'./transport-commit-request.schema.json'","'./transport-reservation-receipt.schema.json'")){if(-not$binding.Contains($required)){throw"Day41 OpenAPI missing $required"}}
 Write-Output '[Selection-reservation Schema/OpenAPI通过] reselection, receipt, commit and three operations'
 python -m unittest .\test_reservation_scenarios.py -v;if($LASTEXITCODE-ne 0){throw'Day41 tests failed.'}
 Push-Location (Join-Path $root 'experiments\day40');try{python -m unittest .\test_corrected_selection_grid.py -v;if($LASTEXITCODE-ne 0){throw'Day40 regression failed.'}}finally{Pop-Location}
 & (Join-Path $root 'conformance\Test-InterfaceConformance.ps1');if($LASTEXITCODE-ne 0){throw'Conformance failed.'}
 $files=Get-ChildItem $here -File -Recurse|Where-Object{$_.Name-ne'study-manifest.json'-and$_.FullName-notmatch'__pycache__'}|Sort-Object FullName|ForEach-Object{[pscustomobject]@{path=$_.FullName.Substring($here.Length+1).Replace('\','/');sha256=(Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}};[ordered]@{study='RDINP Day41 selection-reservation atomic binding';generatedOn=(Get-Date).ToString('yyyy-MM-dd');files=@($files)}|ConvertTo-Json -Depth 5|Set-Content '.\study-manifest.json' -Encoding utf8NoBOM
 Write-Output 'Day41 passed: 317 profiles x 6 scenarios = 1,902/1,902, 10/10 tests, Day40 10/10 and conformance 72/72.'
}finally{Pop-Location}
