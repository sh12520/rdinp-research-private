param(
    [Parameter(Mandatory = $false)]
    [string]$SchemaPath = "$PSScriptRoot\6g-rdinp-v0.3.schema.json",

    [Parameter(Mandatory = $false)]
    [string]$TracePath = "$PSScriptRoot\examples\trace-valid.json",

    [Parameter(Mandatory = $false)]
    [string]$TestPath = "$PSScriptRoot\semantic-tests.json"
)

$ErrorActionPreference = 'Stop'

function Copy-JsonObject {
    param([Parameter(Mandatory = $true)]$InputObject)
    return ($InputObject | ConvertTo-Json -Depth 100 | ConvertFrom-Json -DateKind String)
}

function Get-JsonPointerSegments {
    param([Parameter(Mandatory = $true)][string]$Pointer)
    if ([string]::IsNullOrEmpty($Pointer)) { return @() }
    if (-not $Pointer.StartsWith('/')) { throw "JSON pointer must start with '/': $Pointer" }
    return @($Pointer.Substring(1).Split('/') | ForEach-Object {
        $_.Replace('~1', '/').Replace('~0', '~')
    })
}

function Apply-JsonMutation {
    param(
        [Parameter(Mandatory = $true)]$Target,
        [Parameter(Mandatory = $true)]$Mutation
    )
    if ($Mutation.operation -eq 'none') { return }
    $segments = @(Get-JsonPointerSegments $Mutation.path)
    $container = $Target
    for ($i = 0; $i -lt $segments.Count - 1; $i++) {
        $property = $container.PSObject.Properties[$segments[$i]]
        if ($null -eq $property) { throw "Mutation path not found: $($Mutation.path)" }
        $container = $property.Value
    }
    $leaf = $segments[-1]
    switch ($Mutation.operation) {
        'remove' {
            if ($null -eq $container.PSObject.Properties[$leaf]) { throw "Remove path not found: $($Mutation.path)" }
            $container.PSObject.Properties.Remove($leaf)
        }
        'replace' {
            $property = $container.PSObject.Properties[$leaf]
            if ($null -eq $property) { throw "Replace path not found: $($Mutation.path)" }
            $property.Value = $Mutation.value
        }
        'add' {
            if ($null -ne $container.PSObject.Properties[$leaf]) { throw "Add path already exists: $($Mutation.path)" }
            $container | Add-Member -NotePropertyName $leaf -NotePropertyValue $Mutation.value
        }
        default { throw "Unsupported mutation operation: $($Mutation.operation)" }
    }
}

function ConvertTo-Time {
    param([Parameter(Mandatory = $true)][string]$Value)
    return [DateTimeOffset]::Parse(
        $Value,
        [Globalization.CultureInfo]::InvariantCulture,
        [Globalization.DateTimeStyles]::AssumeUniversal
    ).ToUniversalTime()
}

function Test-MessageSchema {
    param([Parameter(Mandatory = $true)]$Message)
    $json = $Message | ConvertTo-Json -Depth 100 -Compress
    try { return [bool]($json | Test-Json -SchemaFile $SchemaPath -ErrorAction SilentlyContinue) }
    catch { return $false }
}

function Get-DirectionalBoundMs {
    param(
        [Parameter(Mandatory = $true)]$Direction,
        [Parameter(Mandatory = $true)][long]$ClockSkewMs
    )
    return [long](
        $Direction.maxConsecutiveLosses * $Direction.retryIntervalMs +
        $Direction.maxOneWayDelayMs +
        $Direction.maxReceiverProcessingTimeMs +
        2 * $ClockSkewMs
    )
}

function Test-TraceSemantic {
    param([Parameter(Mandatory = $true)]$Trace)

    $errors = [System.Collections.Generic.List[string]]::new()
    $propose = $Trace.propose
    $offer = $Trace.offer
    $commit = $Trace.commit
    $profile = $propose.payload.guaranteeProfile

    $hir = Get-DirectionalBoundMs $profile.initiatorToResponder $profile.maxClockSkewMs
    $hri = Get-DirectionalBoundMs $profile.responderToInitiator $profile.maxClockSkewMs
    $pairs = [long]$profile.maxRounds + [long]$profile.maxRecoveryExchanges + 1
    $requiredTime = $pairs * ($hir + $hri)
    $requiredLogical = 2 * $pairs
    $requiredIR = $pairs * ([long]$profile.initiatorToResponder.maxConsecutiveLosses + 1)
    $requiredRI = $pairs * ([long]$profile.responderToInitiator.maxConsecutiveLosses + 1)

    $start = ConvertTo-Time $propose.createdAt
    $deadline = ConvertTo-Time $propose.deadline
    if (($deadline - $start).TotalMilliseconds -lt $requiredTime) { $errors.Add('TG01_DEADLINE_BUDGET') }
    if ([long]$profile.maxLogicalMessages -lt $requiredLogical) { $errors.Add('TG08_LOGICAL_BUDGET') }
    if ([long]$profile.maxTransmissionsIR -lt $requiredIR) { $errors.Add('TG08_IR_TX_BUDGET') }
    if ([long]$profile.maxTransmissionsRI -lt $requiredRI) { $errors.Add('TG08_RI_TX_BUDGET') }
    if ([long]$profile.maxTotalTransmissions -lt ($requiredIR + $requiredRI)) { $errors.Add('TG08_TOTAL_TX_BUDGET') }

    foreach ($name in @('propose', 'offer', 'commit')) {
        $message = $Trace.$name
        $created = ConvertTo-Time $message.createdAt
        $expires = ConvertTo-Time $message.expiresAt
        $messageDeadline = ConvertTo-Time $message.deadline
        if ($created -gt $expires -or $expires -gt $messageDeadline) { $errors.Add("TIME_ORDER_$($name.ToUpperInvariant())") }
        if ($message.negotiationId -ne $propose.negotiationId -or $message.intentId -ne $propose.intentId) {
            $errors.Add("NEGOTIATION_BINDING_$($name.ToUpperInvariant())")
        }
        if ($message.deadline -ne $propose.deadline) { $errors.Add("DEADLINE_BINDING_$($name.ToUpperInvariant())") }
    }

    if ($propose.sender.role -ne 'INITIATOR' -or $propose.recipient.role -ne 'RESPONDER') { $errors.Add('ROLE_DIRECTION_PROPOSE') }
    if ($offer.sender.role -ne 'RESPONDER' -or $offer.recipient.role -ne 'INITIATOR') { $errors.Add('ROLE_DIRECTION_OFFER') }
    if ($commit.sender.role -ne 'INITIATOR' -or $commit.recipient.role -ne 'RESPONDER') { $errors.Add('ROLE_DIRECTION_COMMIT') }

    $profileDigest = $propose.payload.timingProfileDigest
    if ($offer.payload.timingProfileDigest -ne $profileDigest) { $errors.Add('TIMING_PROFILE_OFFER_MISMATCH') }
    if ($commit.payload.timingProfileDigest -ne $profileDigest) { $errors.Add('TIMING_PROFILE_COMMIT_MISMATCH') }

    $commitBy = ConvertTo-Time $offer.payload.commitBy
    $reservationUntil = ConvertTo-Time $offer.payload.reservation.validUntil
    $latestCommitBy = $deadline.AddMilliseconds(-($hir + $hri))
    $latestReservationRelease = $deadline.AddMilliseconds(-$hri)
    if ($commitBy -gt $latestCommitBy) { $errors.Add('TG02_COMMIT_BY_TOO_LATE') }
    if (($reservationUntil - $commitBy).TotalMilliseconds -lt $hir) { $errors.Add('TG03_RESERVATION_WINDOW_TOO_SHORT') }
    if ($reservationUntil -gt $latestReservationRelease) { $errors.Add('TG06_RESERVATION_RELEASE_TOO_LATE') }
    if ((ConvertTo-Time $offer.expiresAt) -ne $commitBy) { $errors.Add('OFFER_EXPIRY_NOT_COMMIT_BY') }
    if ((ConvertTo-Time $offer.payload.resourceSnapshot.guaranteedUntil) -lt $reservationUntil) { $errors.Add('RESOURCE_GUARANTEE_TOO_SHORT') }
    if ($reservationUntil -gt (ConvertTo-Time $offer.payload.reservation.leaseValidUntil)) { $errors.Add('LEASE_BEFORE_RESERVATION_WINDOW') }

    if ($offer.previousMessageDigest -ne $propose.payloadDigest) { $errors.Add('PROPOSE_OFFER_DIGEST_CHAIN') }
    if ($offer.payload.acceptedProposalId -ne $propose.payload.proposal.proposalId) { $errors.Add('OFFER_PROPOSAL_MISMATCH') }
    if ($offer.payload.reservation.proposalId -ne $propose.payload.proposal.proposalId) { $errors.Add('RESERVATION_PROPOSAL_MISMATCH') }

    $signedAt = ConvertTo-Time $commit.payload.signedAt
    if ($signedAt -gt $commitBy) { $errors.Add('TG03_COMMIT_SIGNED_TOO_LATE') }
    if ($signedAt.AddMilliseconds($hir) -gt $reservationUntil) { $errors.Add('TG03_COMMIT_CANNOT_ARRIVE_IN_WINDOW') }
    if ((ConvertTo-Time $commit.createdAt) -ne $signedAt) { $errors.Add('COMMIT_SIGNED_AT_NOT_CREATED_AT') }
    if ((ConvertTo-Time $commit.expiresAt) -gt $reservationUntil) { $errors.Add('COMMIT_EXPIRES_AFTER_RESERVATION') }
    if ($commit.payload.offerMessageId -ne $offer.messageId) { $errors.Add('COMMIT_OFFER_ID_MISMATCH') }
    if ($commit.payload.offerDigest -ne $offer.payloadDigest) { $errors.Add('COMMIT_OFFER_DIGEST_MISMATCH') }
    if ($commit.previousMessageDigest -ne $offer.payloadDigest) { $errors.Add('COMMIT_PREVIOUS_DIGEST_MISMATCH') }
    if ($commit.payload.proposalId -ne $offer.payload.acceptedProposalId) { $errors.Add('COMMIT_PROPOSAL_MISMATCH') }
    if ($commit.payload.reservationId -ne $offer.payload.reservation.reservationId) { $errors.Add('COMMIT_RESERVATION_MISMATCH') }
    if ($commit.payload.fencingToken -ne $offer.payload.reservation.fencingToken) { $errors.Add('COMMIT_FENCING_TOKEN_MISMATCH') }
    if ($commit.payload.intentDigest -ne $offer.payload.intentDigest) { $errors.Add('COMMIT_INTENT_DIGEST_MISMATCH') }

    return $errors.ToArray()
}

Get-Content -Raw -LiteralPath $SchemaPath | ConvertFrom-Json | Out-Null
$baseTrace = Get-Content -Raw -LiteralPath $TracePath | ConvertFrom-Json -DateKind String
$suite = Get-Content -Raw -LiteralPath $TestPath | ConvertFrom-Json -DateKind String
$results = [System.Collections.Generic.List[object]]::new()

foreach ($case in $suite.cases) {
    $trace = Copy-JsonObject $baseTrace
    Apply-JsonMutation $trace $case
    $schemaValid = $true
    foreach ($name in @('propose', 'offer', 'commit')) {
        if (-not (Test-MessageSchema $trace.$name)) { $schemaValid = $false }
    }
    $semanticErrors = if ($schemaValid) { @(Test-TraceSemantic $trace) } else { @('SCHEMA_INVALID') }
    $semanticValid = $schemaValid -and $semanticErrors.Count -eq 0
    $pass = ($schemaValid -eq [bool]$case.expectedSchemaValid) -and
            ($semanticValid -eq [bool]$case.expectedSemanticValid)
    $results.Add([pscustomobject]@{
        caseId = $case.caseId
        expectedSchema = [bool]$case.expectedSchemaValid
        actualSchema = $schemaValid
        expectedSemantic = [bool]$case.expectedSemanticValid
        actualSemantic = $semanticValid
        pass = $pass
        detected = ($semanticErrors -join ';')
    })
}

$results | Format-Table caseId, actualSchema, actualSemantic, pass, detected -AutoSize
$failed = @($results | Where-Object { -not $_.pass })
Write-Output ""
Write-Output "Cases: $($results.Count)"
Write-Output "Passed: $($results.Count - $failed.Count)"
Write-Output "Failed: $($failed.Count)"

if ($failed.Count -gt 0) { exit 1 }
