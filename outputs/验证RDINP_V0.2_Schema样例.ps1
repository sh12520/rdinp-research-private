param(
    [Parameter(Mandatory = $false)]
    [string]$SchemaPath = "$PSScriptRoot\6G-RDINP_V0.2.schema.json",

    [Parameter(Mandatory = $false)]
    [string]$ValidExamplesPath = "$PSScriptRoot\6G-RDINP_V0.2.valid-examples.json",

    [Parameter(Mandatory = $false)]
    [string]$InvalidCasesPath = "$PSScriptRoot\6G-RDINP_V0.2.invalid-cases.json"
)

$ErrorActionPreference = 'Stop'

function Copy-JsonObject {
    param([Parameter(Mandatory = $true)]$InputObject)
    return ($InputObject | ConvertTo-Json -Depth 100 | ConvertFrom-Json)
}

function Get-JsonPointerSegments {
    param([Parameter(Mandatory = $true)][string]$Pointer)
    if ([string]::IsNullOrEmpty($Pointer)) {
        return @()
    }
    if (-not $Pointer.StartsWith('/')) {
        throw "JSON pointer must start with '/': $Pointer"
    }
    return @($Pointer.Substring(1).Split('/') | ForEach-Object {
        $_.Replace('~1', '/').Replace('~0', '~')
    })
}

function Apply-JsonMutation {
    param(
        [Parameter(Mandatory = $true)]$Target,
        [Parameter(Mandatory = $true)]$Mutation
    )

    if ($Mutation.operation -eq 'none') {
        return
    }

    $segments = @(Get-JsonPointerSegments -Pointer $Mutation.path)
    if ($segments.Count -eq 0) {
        throw "Mutation $($Mutation.caseId) requires a non-empty path."
    }

    $container = $Target
    for ($index = 0; $index -lt $segments.Count - 1; $index++) {
        $segment = $segments[$index]
        if ($container -is [System.Collections.IList]) {
            $container = $container[[int]$segment]
        }
        else {
            $property = $container.PSObject.Properties[$segment]
            if ($null -eq $property) {
                throw "Path not found at '$segment' for $($Mutation.caseId)."
            }
            $container = $property.Value
        }
    }

    $leaf = $segments[-1]
    switch ($Mutation.operation) {
        'remove' {
            if ($container -is [System.Collections.IList]) {
                throw 'Array removal is not used by this conformance suite.'
            }
            if ($null -eq $container.PSObject.Properties[$leaf]) {
                throw "Remove path not found: $($Mutation.path)"
            }
            $container.PSObject.Properties.Remove($leaf)
        }
        'replace' {
            if ($container -is [System.Collections.IList]) {
                $container[[int]$leaf] = $Mutation.value
            }
            else {
                $property = $container.PSObject.Properties[$leaf]
                if ($null -eq $property) {
                    throw "Replace path not found: $($Mutation.path)"
                }
                $property.Value = $Mutation.value
            }
        }
        'add' {
            if ($container -is [System.Collections.IList]) {
                throw 'Array addition is not used by this conformance suite.'
            }
            if ($null -ne $container.PSObject.Properties[$leaf]) {
                throw "Add path already exists: $($Mutation.path)"
            }
            $container | Add-Member -NotePropertyName $leaf -NotePropertyValue $Mutation.value
        }
        default {
            throw "Unsupported mutation operation: $($Mutation.operation)"
        }
    }
}

function Test-MessageSchema {
    param([Parameter(Mandatory = $true)]$Message)
    $json = $Message | ConvertTo-Json -Depth 100 -Compress
    try {
        return [bool]($json | Test-Json -SchemaFile $SchemaPath -ErrorAction SilentlyContinue)
    }
    catch {
        return $false
    }
}

Get-Content -Raw $SchemaPath | ConvertFrom-Json | Out-Null
$validSuite = Get-Content -Raw $ValidExamplesPath | ConvertFrom-Json
$invalidSuite = Get-Content -Raw $InvalidCasesPath | ConvertFrom-Json

$validById = @{}
foreach ($case in $validSuite.cases) {
    $validById[$case.caseId] = $case.message
}

$results = [System.Collections.Generic.List[object]]::new()

foreach ($case in $validSuite.cases) {
    $actual = Test-MessageSchema -Message $case.message
    $results.Add([pscustomobject]@{
        caseId = $case.caseId
        category = 'valid-example'
        expectedSchemaValid = $true
        actualSchemaValid = $actual
        pass = $actual
        semanticExpectation = 'VALID'
        rule = 'N/A'
    })
}

foreach ($case in $invalidSuite.cases) {
    if (-not $validById.ContainsKey($case.baseCaseId)) {
        throw "Unknown baseCaseId: $($case.baseCaseId)"
    }
    $mutated = Copy-JsonObject -InputObject $validById[$case.baseCaseId]
    Apply-JsonMutation -Target $mutated -Mutation $case
    $actual = Test-MessageSchema -Message $mutated
    $expected = [bool]$case.expectedSchemaValid
    $results.Add([pscustomobject]@{
        caseId = $case.caseId
        category = if ($expected) { 'semantic-negative' } else { 'schema-negative' }
        expectedSchemaValid = $expected
        actualSchemaValid = $actual
        pass = ($actual -eq $expected)
        semanticExpectation = if ([bool]$case.expectedSemanticValid) { 'VALID' } else { 'INVALID' }
        rule = $case.rule
    })
}

$results | Sort-Object category, caseId | Format-Table -AutoSize

$failed = @($results | Where-Object { -not $_.pass })
$validCount = @($results | Where-Object category -eq 'valid-example').Count
$schemaNegativeCount = @($results | Where-Object category -eq 'schema-negative').Count
$semanticNegativeCount = @($results | Where-Object category -eq 'semantic-negative').Count

Write-Output ""
Write-Output "Valid examples: $validCount"
Write-Output "Schema-negative cases: $schemaNegativeCount"
Write-Output "Semantic-negative cases that structurally pass: $semanticNegativeCount"
Write-Output "Schema expectation mismatches: $($failed.Count)"

if ($failed.Count -gt 0) {
    exit 1
}
