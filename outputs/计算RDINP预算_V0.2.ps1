param(
    [Parameter(Mandatory = $false)][double]$DeltaIRMs = 20,
    [Parameter(Mandatory = $false)][double]$DeltaRIMs = 25,
    [Parameter(Mandatory = $false)][int]$ConsecutiveLossIR = 2,
    [Parameter(Mandatory = $false)][int]$ConsecutiveLossRI = 1,
    [Parameter(Mandatory = $false)][double]$RetrySpacingIMs = 25,
    [Parameter(Mandatory = $false)][double]$RetrySpacingRMs = 30,
    [Parameter(Mandatory = $false)][double]$ProcessingRMs = 10,
    [Parameter(Mandatory = $false)][double]$ProcessingIMs = 12,
    [Parameter(Mandatory = $false)][double]$ClockSkewMs = 1,
    [Parameter(Mandatory = $false)][int]$MaxRounds = 3,
    [Parameter(Mandatory = $false)][int]$MaxRecoveryExchanges = 1,
    [Parameter(Mandatory = $false)][double]$DeadlineWindowMs = 1000
)

$numericInputs = @(
    $DeltaIRMs, $DeltaRIMs, $RetrySpacingIMs, $RetrySpacingRMs,
    $ProcessingRMs, $ProcessingIMs, $ClockSkewMs, $DeadlineWindowMs
)

if ($numericInputs | Where-Object { $_ -lt 0 }) {
    throw 'Time parameters must be non-negative.'
}
if ($ConsecutiveLossIR -lt 0 -or $ConsecutiveLossRI -lt 0) {
    throw 'Consecutive loss bounds must be non-negative.'
}
if ($RetrySpacingIMs -le 0 -or $RetrySpacingRMs -le 0) {
    throw 'Retry spacings must be positive.'
}
if ($MaxRounds -lt 1 -or $MaxRecoveryExchanges -lt 0) {
    throw 'MaxRounds must be at least 1 and MaxRecoveryExchanges cannot be negative.'
}

$hopIRMs = $ConsecutiveLossIR * $RetrySpacingIMs + $DeltaIRMs + $ProcessingRMs + 2 * $ClockSkewMs
$hopRIMs = $ConsecutiveLossRI * $RetrySpacingRMs + $DeltaRIMs + $ProcessingIMs + 2 * $ClockSkewMs
$pairMs = $hopIRMs + $hopRIMs
$directionalLogicalMessages = $MaxRounds + $MaxRecoveryExchanges + 1
$coreLogicalMessages = 2 * $MaxRounds + 2
$recoveryLogicalMessages = 2 * $MaxRecoveryExchanges
$guaranteedLogicalMessages = 2 * $directionalLogicalMessages
$coreDurationMs = ($MaxRounds + 1) * $pairMs
$guaranteedDurationMs = $directionalLogicalMessages * $pairMs
$transmissionsIR = $directionalLogicalMessages * ($ConsecutiveLossIR + 1)
$transmissionsRI = $directionalLogicalMessages * ($ConsecutiveLossRI + 1)
$totalTransmissions = $transmissionsIR + $transmissionsRI
$slackMs = $DeadlineWindowMs - $guaranteedDurationMs

$budgetResult = [ordered]@{
    H_IR_ms = $hopIRMs
    H_RI_ms = $hopRIMs
    Pair_ms = $pairMs
    CoreLogicalMessages = $coreLogicalMessages
    RecoveryLogicalMessages = $recoveryLogicalMessages
    GuaranteedLogicalMessages = $guaranteedLogicalMessages
    CoreDuration_ms = $coreDurationMs
    GuaranteedDuration_ms = $guaranteedDurationMs
    MaxTransmissionsIR = $transmissionsIR
    MaxTransmissionsRI = $transmissionsRI
    MaxTotalTransmissions = $totalTransmissions
    DeadlineWindow_ms = $DeadlineWindowMs
    AdmissionPass = ($slackMs -ge 0)
    AdmissionSlack_ms = $slackMs
    LatestCommitOffsetFromDeadline_ms = -$pairMs
    LatestInitiatorStopOffsetFromDeadline_ms = -$pairMs
    LatestResponderDecisionOffsetFromDeadline_ms = -$hopRIMs
    LatestOfferSendOffsetFromDeadline_ms = -($hopIRMs + 2 * $hopRIMs)
    MinimumReservationHoldAfterCommitBy_ms = $hopIRMs
    RecommendedReservationValidUntilOffsetFromDeadline_ms = -$hopRIMs
}

[pscustomobject]$budgetResult
