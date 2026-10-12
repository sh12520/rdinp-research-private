[CmdletBinding()]
param(
    [string]$VectorsPath,
    [string]$LedgerPath,
    [string]$OutputPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if (-not $VectorsPath) {
    $VectorsPath = Join-Path $PSScriptRoot 'rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v2-20260923.json'
}
if (-not $LedgerPath) {
    $LedgerPath = Join-Path $PSScriptRoot 'rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json'
}

function Read-JsonFile([string]$Path) {
    return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
}

function Get-CanonicalValue($Value) {
    if ($null -eq $Value) { return $null }
    if ($Value -is [System.Collections.IDictionary]) {
        [string[]]$Names = @($Value.Keys | ForEach-Object { [string]$_ })
        [Array]::Sort($Names, [System.StringComparer]::Ordinal)
        $Sorted = [ordered]@{}
        foreach ($Name in $Names) { $Sorted[$Name] = Get-CanonicalValue $Value[$Name] }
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
        foreach ($Item in $Value) { $Items += ,(Get-CanonicalValue $Item) }
        return ,$Items
    }
    return $Value
}

function Get-Cjson([object]$Value) {
    return ConvertTo-Json -InputObject (Get-CanonicalValue $Value) -Compress -Depth 100
}

function Get-Sha256([byte[]]$Bytes) {
    $Algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([System.BitConverter]::ToString($Algorithm.ComputeHash($Bytes))).Replace('-', '').ToLowerInvariant()
    }
    finally { $Algorithm.Dispose() }
}

function Get-FileSha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

$Vectors = Read-JsonFile $VectorsPath
$Ledger = Read-JsonFile $LedgerPath
if ($Vectors.messageTypeCount -ne 24 -or $Vectors.instanceCount -ne 35) {
    throw 'Expected 24 message types and 35 maximum-field instances'
}
$LedgerByType = @{}
foreach ($Entry in $Ledger.messages) { $LedgerByType[$Entry.type] = [int]$Entry.maxBytes }
if ($LedgerByType.Count -ne 24) { throw 'Wire-size ledger does not contain 24 unique types' }

$ObservedByType = @{}
$InstanceCount = 0
foreach ($Instance in $Vectors.instances) {
    $Canonical = Get-Cjson $Instance.message
    if ($Canonical -cne $Instance.expectedCanonicalUtf8) {
        throw "Canonical string mismatch: $($Instance.type) / $($Instance.branch)"
    }
    if ($Canonical -match '[^\u0000-\u007F]') {
        throw "Non-ASCII character in fixed wire vector: $($Instance.type)"
    }
    $Bytes = [System.Text.Encoding]::UTF8.GetBytes($Canonical)
    if ($Bytes.Length -ne [int]$Instance.expectedByteLength) {
        throw "Byte length mismatch: $($Instance.type) / $($Instance.branch)"
    }
    if ((Get-Sha256 $Bytes) -cne $Instance.expectedSha256) {
        throw "SHA-256 mismatch: $($Instance.type) / $($Instance.branch)"
    }
    if ($Bytes.Length -gt [int]$Vectors.udpPayloadCapBytes) {
        throw "UDP payload cap exceeded: $($Instance.type)"
    }
    if (-not $ObservedByType.ContainsKey($Instance.type)) { $ObservedByType[$Instance.type] = @() }
    $ObservedByType[$Instance.type] += [pscustomobject]@{
        branch = [string]$Instance.branch
        byteLength = $Bytes.Length
        sha256 = [string]$Instance.expectedSha256
    }
    $InstanceCount++
}
if ($InstanceCount -ne 35 -or $ObservedByType.Count -ne 24) {
    throw 'Observed instance/type cardinality mismatch'
}

$TypeResults = @()
$MaxObservedBytes = 0
foreach ($MessageType in ($LedgerByType.Keys | Sort-Object)) {
    if (-not $ObservedByType.ContainsKey($MessageType)) { throw "No vectors for $MessageType" }
    $Branches = @($ObservedByType[$MessageType])
    $Maximum = [int](($Branches | Measure-Object -Property byteLength -Maximum).Maximum)
    if ($Maximum -ne $LedgerByType[$MessageType]) {
        throw "Ledger mismatch for ${MessageType}: ledger=$($LedgerByType[$MessageType]) observed=$Maximum"
    }
    $branchNames = @($Branches | ForEach-Object { $_.branch })
    if (($branchNames -contains 'accepted') -or ($branchNames -contains 'rejected')) {
        if (($branchNames -notcontains 'accepted') -or ($branchNames -notcontains 'rejected')) {
            throw "Missing accepted/rejected branch for $MessageType"
        }
    }
    elseif ($branchNames.Count -ne 1 -or $branchNames[0] -ne 'single') {
        throw "Unexpected branch selection for $MessageType"
    }
    $TypeResults += [pscustomobject]@{
        type = $MessageType
        maxBytes = $Maximum
        branches = $branchNames
    }
    if ($Maximum -gt $MaxObservedBytes) { $MaxObservedBytes = $Maximum }
}

$Result = [ordered]@{
    status = 'PASS_WINDOWS_POWERSHELL_WIRE_BOUND_VECTORS'
    runtime = 'Windows PowerShell ' + $PSVersionTable.PSVersion.ToString()
    canonicalization = 'RDINP-CJSON-1'
    verifierSha256 = Get-FileSha256 $PSCommandPath
    messageTypeCount = $ObservedByType.Count
    instanceCount = $InstanceCount
    udpPayloadCapBytes = [int]$Vectors.udpPayloadCapBytes
    maxObservedBytes = $MaxObservedBytes
    maxObservedTypes = @($TypeResults | Where-Object { $_.maxBytes -eq $MaxObservedBytes } | ForEach-Object { $_.type })
    ledgerComparisons = $TypeResults
    vectorsSha256 = Get-FileSha256 $VectorsPath
    ledgerSha256 = Get-FileSha256 $LedgerPath
}
$Json = ConvertTo-Json -InputObject $Result -Compress -Depth 100
if ($OutputPath) {
    $FullOutputPath = [System.IO.Path]::GetFullPath($OutputPath)
    $OutputBytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes($Json + "`n")
    $Stream = [System.IO.File]::Open($FullOutputPath, [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    try { $Stream.Write($OutputBytes, 0, $OutputBytes.Length) }
    finally { $Stream.Dispose() }
}
Write-Output $Json
