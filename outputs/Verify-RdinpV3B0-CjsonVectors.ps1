[CmdletBinding()]
param(
    [string]$OutputPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

function Read-JsonFile([string]$Path) {
    return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
}

function Get-CanonicalValue($Value) {
    if ($null -eq $Value) {
        return $null
    }
    if ($Value -is [System.Collections.IDictionary]) {
        [string[]]$Names = @($Value.Keys | ForEach-Object { [string]$_ })
        [Array]::Sort($Names, [System.StringComparer]::Ordinal)
        $Sorted = [ordered]@{}
        foreach ($Name in $Names) {
            $Sorted[$Name] = Get-CanonicalValue $Value[$Name]
        }
        return $Sorted
    }
    if ($Value -is [System.Management.Automation.PSCustomObject]) {
        [string[]]$Names = @($Value.PSObject.Properties | ForEach-Object { $_.Name })
        [Array]::Sort($Names, [System.StringComparer]::Ordinal)
        $Sorted = [ordered]@{}
        foreach ($Name in $Names) {
            $Sorted[$Name] = Get-CanonicalValue $Value.PSObject.Properties[$Name].Value
        }
        return $Sorted
    }
    if ($Value -is [System.Array]) {
        $Items = @()
        foreach ($Item in $Value) {
            $Items += ,(Get-CanonicalValue $Item)
        }
        return ,$Items
    }
    return $Value
}

function Get-Cjson([object]$Value) {
    $CanonicalValue = Get-CanonicalValue $Value
    return ConvertTo-Json -InputObject $CanonicalValue -Compress -Depth 100
}

function Get-Sha256([byte[]]$Bytes) {
    $Algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $Digest = $Algorithm.ComputeHash($Bytes)
        return ([System.BitConverter]::ToString($Digest)).Replace('-', '').ToLowerInvariant()
    }
    finally {
        $Algorithm.Dispose()
    }
}

function Assert-Vector([string]$Name, [string]$Actual, [string]$Expected,
                       [int]$ExpectedByteLength, [string]$ExpectedSha256) {
    if ($Actual -cne $Expected) {
        throw "$Name canonical UTF-8 string mismatch"
    }
    $Bytes = [System.Text.Encoding]::UTF8.GetBytes($Actual)
    if ($Bytes.Length -ne $ExpectedByteLength) {
        throw "$Name byte length mismatch: expected $ExpectedByteLength got $($Bytes.Length)"
    }
    $Digest = Get-Sha256 $Bytes
    if ($Digest -cne $ExpectedSha256) {
        throw "$Name SHA-256 mismatch: expected $ExpectedSha256 got $Digest"
    }
    return [ordered]@{
        name = $Name
        byteLength = $Bytes.Length
        sha256 = $Digest
    }
}

$CanonicalVectorPath = Join-Path $Root 'rdinp-v3b0-clock-qualification-v3-canonical-json-vector.json'
$PlanVectorPath = Join-Path $Root 'rdinp-v3b0-clock-qualification-v3-plan-identity-vector.json'
$FinalizeVectorPath = Join-Path $Root 'rdinp-v3b0-clock-qualification-v3-finalize-sample-message-vector.json'
$CanonicalVector = Read-JsonFile $CanonicalVectorPath
$PlanVector = Read-JsonFile $PlanVectorPath
$FinalizeVector = Read-JsonFile $FinalizeVectorPath

$Checks = @()
$Checks += Assert-Vector 'sampleVector' (Get-Cjson $CanonicalVector.sampleVector) `
    $CanonicalVector.canonicalUtf8 $CanonicalVector.byteLength $CanonicalVector.sha256
$Checks += Assert-Vector 'planIdentity' (Get-Cjson $PlanVector.input) `
    $PlanVector.canonicalUtf8 $PlanVector.byteLength $PlanVector.sha256
$Checks += Assert-Vector 'finalizeSample' (Get-Cjson $FinalizeVector.sample) `
    $FinalizeVector.sampleCanonicalUtf8 $FinalizeVector.sampleByteLength $FinalizeVector.sampleSha256
$Checks += Assert-Vector 'finalizeMessage' (Get-Cjson $FinalizeVector.message) `
    $FinalizeVector.messageCanonicalUtf8 $FinalizeVector.messageByteLength $FinalizeVector.messageSha256

$Result = [ordered]@{
    status = 'PASS_WINDOWS_POWERSHELL_CJSON_GOLDEN_VECTORS'
    runtime = 'Windows PowerShell ' + $PSVersionTable.PSVersion.ToString()
    canonicalization = 'RDINP-CJSON-1'
    vectorCount = $Checks.Count
    checks = $Checks
    inputSha256 = [ordered]@{
        canonicalVector = (Get-FileHash -LiteralPath $CanonicalVectorPath -Algorithm SHA256).Hash.ToLowerInvariant()
        planIdentityVector = (Get-FileHash -LiteralPath $PlanVectorPath -Algorithm SHA256).Hash.ToLowerInvariant()
        finalizeMessageVector = (Get-FileHash -LiteralPath $FinalizeVectorPath -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    limitation = 'Confirms these fixed ASCII golden vectors on Windows PowerShell; it does not prove all JSON values, schema semantics, or a Linux/Python runtime implementation.'
}
$Json = ConvertTo-Json -InputObject $Result -Compress -Depth 100

if ($OutputPath) {
    if (Test-Path -LiteralPath $OutputPath) {
        throw "Refusing to overwrite output report: $OutputPath"
    }
    $Json | Set-Content -LiteralPath $OutputPath -Encoding UTF8 -NoNewline
}
Write-Output $Json
