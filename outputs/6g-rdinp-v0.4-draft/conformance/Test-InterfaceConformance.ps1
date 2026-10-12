$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$controlSchema = Join-Path $here '..\profile-control.schema.json'
$errorSchema = Join-Path $here '..\profile-control-error.schema.json'
$bundleRequestSchema = Join-Path $here '..\resource-bundle-request.schema.json'
$bundleReceiptSchema = Join-Path $here '..\resource-bundle-receipt.schema.json'
$prepareVoteSchema = Join-Path $here '..\prepare-vote.schema.json'
$decisionQuerySchema = Join-Path $here '..\decision-query.schema.json'
$decisionCertificateSchema = Join-Path $here '..\decision-certificate.schema.json'
$acceptReceiptSchema = Join-Path $here '..\accept-receipt.schema.json'
$replicaRpcBinding = Join-Path $here '..\replica-rpc.openapi.yaml'
$acceptReceiptVector = Join-Path $here '..\experiments\day33\vectors\accept-receipt-vector.json'
$proofBudgetSchema = Join-Path $here '..\replica-proof-budget.schema.json'
$proofBudgetVector = Join-Path $here '..\experiments\day34\data\candidate-proof-budget.json'
$proofTimingSchema = Join-Path $here '..\replica-proof-timing.schema.json'
$proofTimingResultSchema = Join-Path $here '..\replica-proof-timing-result.schema.json'
$proofTimingVector = Join-Path $here '..\experiments\day36\data\timing-contract-vector.json'
$proofTimingResultVector = Join-Path $here '..\experiments\day36\data\timing-result-vector.json'
$fragmentTraceSchema = Join-Path $here '..\fragment-transport-trace.schema.json'
$fragmentTraceVector = Join-Path $here '..\experiments\day37\data\representative-trace.json'
$transportSelectionSchema = Join-Path $here '..\proof-transport-selection.schema.json'
$transportSelectionResultSchema = Join-Path $here '..\proof-transport-selection-result.schema.json'
$transportSelectionVector = Join-Path $here '..\experiments\day38\data\representative-request.json'
$transportSelectionResultVector = Join-Path $here '..\experiments\day38\data\representative-result.json'
$transportExecutionProfileSchema = Join-Path $here '..\proof-transport-execution-profile.schema.json'
$transportExecutionTraceSchema = Join-Path $here '..\proof-transport-execution-trace.schema.json'
$transportExecutionProfileVector = Join-Path $here '..\experiments\day39\data\representative-profile.json'
$transportExecutionTraceVector = Join-Path $here '..\experiments\day39\data\representative-trace.json'
$feedbackSelectionSchema = Join-Path $here '..\feedback-aware-transport-selection.schema.json'
$feedbackSelectionResultSchema = Join-Path $here '..\feedback-aware-transport-selection-result.schema.json'
$feedbackSelectionVector = Join-Path $here '..\experiments\day40\data\representative-request.json'
$feedbackSelectionResultVector = Join-Path $here '..\experiments\day40\data\representative-result.json'
$transportReservationSchema = Join-Path $here '..\transport-reservation-request.schema.json'
$transportReservationReceiptSchema = Join-Path $here '..\transport-reservation-receipt.schema.json'
$transportCommitSchema = Join-Path $here '..\transport-commit-request.schema.json'
$transportReservationVector = Join-Path $here '..\experiments\day41\data\representative-reselection-request.json'
$transportReservationReceiptVector = Join-Path $here '..\experiments\day41\data\representative-reservation-receipt.json'
$transportCommitVector = Join-Path $here '..\experiments\day41\data\representative-commit-request.json'
$negotiationTraceSchema = Join-Path $here '..\negotiation-terminal-trace.schema.json'
$negotiationTraceVector = Join-Path $here '..\experiments\day42\data\representative-trace.json'
$agentStateSchema = Join-Path $here '..\agent-persistent-state.schema.json'
$agentStateVector = Join-Path $here '..\experiments\day43\data\representative-recovered-state.json'
$multiResourceTerminalSchema = Join-Path $here '..\multi-resource-terminal-evidence.schema.json'
$multiResourceTerminalVector = Join-Path $here '..\experiments\day44\data\representative-terminal-evidence.json'
$replicatedResourceTerminalSchema = Join-Path $here '..\replicated-resource-terminal-evidence.schema.json'
$replicatedResourceTerminalVector = Join-Path $here '..\experiments\day45\data\representative-terminal-evidence.json'
$replicatedResourceTimingProfileSchema = Join-Path $here '..\replicated-resource-timing-profile.schema.json'
$replicatedResourceTimingResultSchema = Join-Path $here '..\replicated-resource-timing-result.schema.json'
$replicatedResourceTimingAdmissionSchema = Join-Path $here '..\replicated-resource-timing-admission.schema.json'
$replicatedResourceTimingProfileVector = Join-Path $here '..\experiments\day46\data\representative-profile.json'
$replicatedResourceTimingResultVector = Join-Path $here '..\experiments\day46\data\representative-result.json'
$replicatedResourceTimingAdmissionVector = Join-Path $here '..\experiments\day46\data\representative-admission.json'
$replicatedResourceEventTraceSchema = Join-Path $here '..\replicated-resource-event-trace.schema.json'
$replicatedResourceEventTraceVector = Join-Path $here '..\experiments\day47\data\representative-event-trace.json'
$protocolRegistrySchema = Join-Path $here '..\protocol-registry.schema.json'
$protocolRegistryVector = Join-Path $here '..\protocol-registry-v0.4-draft.json'

Push-Location $here
try {
    python .\generate_test_vectors.py
    if ($LASTEXITCODE -ne 0) { throw 'Conformance-vector generation failed.' }

    foreach ($name in @('profile_update.json', 'profile_revoke.json', 'profile_ack.json')) {
        $path = Join-Path $here "generated\valid\$name"
        if (-not ((Get-Content -Raw -LiteralPath $path) | Test-Json -SchemaFile $controlSchema -ErrorAction SilentlyContinue)) {
            throw "Valid control vector failed schema validation: $name"
        }
        Write-Output "[Schema正向通过] $name"
    }

    foreach ($name in @(
        'missing_signature.json',
        'wrong_sender_role.json',
        'empirical_deterministic_eligible.json',
        'invalid_revoke_scope.json',
        'unexpected_property.json',
        'ack_wrong_direction.json'
    )) {
        $path = Join-Path $here "generated\invalid\$name"
        if ((Get-Content -Raw -LiteralPath $path) | Test-Json -SchemaFile $controlSchema -ErrorAction SilentlyContinue) {
            throw "Invalid control vector was accepted by schema: $name"
        }
        Write-Output "[Schema负向通过] $name"
    }

    if (-not ((Get-Content -Raw -LiteralPath (Join-Path $here 'generated\valid\resource_bundle_request.json')) | Test-Json -SchemaFile $bundleRequestSchema -ErrorAction SilentlyContinue)) {
        throw 'Valid resource bundle request failed schema validation.'
    }
    Write-Output '[Bundle Schema正向通过] resource_bundle_request.json'
    if (-not ((Get-Content -Raw -LiteralPath (Join-Path $here 'generated\valid\resource_bundle_receipt.json')) | Test-Json -SchemaFile $bundleReceiptSchema -ErrorAction SilentlyContinue)) {
        throw 'Valid resource bundle receipt failed schema validation.'
    }
    Write-Output '[Bundle Schema正向通过] resource_bundle_receipt.json'
    if ((Get-Content -Raw -LiteralPath (Join-Path $here 'generated\invalid\resource_bundle_too_few_items.json')) | Test-Json -SchemaFile $bundleRequestSchema -ErrorAction SilentlyContinue) {
        throw 'Invalid one-item resource bundle was accepted by schema.'
    }
    Write-Output '[Bundle Schema负向通过] resource_bundle_too_few_items.json'

    foreach ($entry in @(
        @('prepare_vote.json', $prepareVoteSchema),
        @('decision_query.json', $decisionQuerySchema),
        @('decision_certificate.json', $decisionCertificateSchema)
    )) {
        $path = Join-Path $here "generated\valid\$($entry[0])"
        if (-not ((Get-Content -Raw -LiteralPath $path) | Test-Json -SchemaFile $entry[1] -ErrorAction SilentlyContinue)) {
            throw "Valid distributed-commit vector failed schema validation: $($entry[0])"
        }
        Write-Output "[Distributed Commit Schema正向通过] $($entry[0])"
    }
    if ((Get-Content -Raw -LiteralPath (Join-Path $here 'generated\invalid\prepare_vote_wrong_scope.json')) | Test-Json -SchemaFile $prepareVoteSchema -ErrorAction SilentlyContinue) {
        throw 'Prepare vote with the wrong signature scope was accepted by schema.'
    }
    Write-Output '[Distributed Commit Schema负向通过] prepare_vote_wrong_scope.json'

    $receiptDocument = Get-Content -Raw -LiteralPath $acceptReceiptVector | ConvertFrom-Json
    if (-not (($receiptDocument.receipt | ConvertTo-Json -Depth 10) | Test-Json -SchemaFile $acceptReceiptSchema -ErrorAction SilentlyContinue)) {
        throw 'Day33 signed ACCEPT_RECEIPT public vector failed schema validation.'
    }
    Write-Output '[ACCEPT Receipt Schema正向通过] accept-receipt-vector.json'

    $rpcText = Get-Content -Raw -LiteralPath $replicaRpcBinding
    foreach ($required in @('/accept:', '/learn:', 'receipt:', 'acceptReceipts:', "'./accept-receipt.schema.json'")) {
        if (-not $rpcText.Contains($required)) {
            throw "Replica RPC OpenAPI binding is missing: $required"
        }
    }
    Write-Output '[Replica RPC OpenAPI通过] ACCEPT receipt and LEARN receipt bundle'

    if (-not ((Get-Content -Raw -LiteralPath $proofBudgetVector) | Test-Json -SchemaFile $proofBudgetSchema -ErrorAction SilentlyContinue)) {
        throw 'Day34 replica proof budget failed schema validation.'
    }
    Write-Output '[Replica Proof Budget Schema正向通过] candidate-proof-budget.json'

    if (-not ((Get-Content -Raw -LiteralPath $proofTimingVector) | Test-Json -SchemaFile $proofTimingSchema -ErrorAction SilentlyContinue)) {
        throw 'Day36 proof timing contract failed schema validation.'
    }
    if (-not ((Get-Content -Raw -LiteralPath $proofTimingResultVector) | Test-Json -SchemaFile $proofTimingResultSchema -ErrorAction SilentlyContinue)) {
        throw 'Day36 proof timing result failed schema validation.'
    }
    Write-Output '[Replica Proof Timing Schema正向通过] contract and result vectors'

    if (-not ((Get-Content -Raw -LiteralPath $fragmentTraceVector) | Test-Json -SchemaFile $fragmentTraceSchema -ErrorAction SilentlyContinue)) {
        throw 'Day37 fragment transport trace failed schema validation.'
    }
    Write-Output '[Fragment Transport Trace Schema正向通过] representative execution trace'

    if (-not ((Get-Content -Raw -LiteralPath $transportSelectionVector) | Test-Json -SchemaFile $transportSelectionSchema -ErrorAction SilentlyContinue)) { throw 'Day38 transport selection request failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $transportSelectionResultVector) | Test-Json -SchemaFile $transportSelectionResultSchema -ErrorAction SilentlyContinue)) { throw 'Day38 transport selection result failed schema validation.' }
    $transportBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\proof-transport-selection.openapi.yaml')
    foreach ($required in @('/proof-transport/select:', "'./proof-transport-selection.schema.json'", "'./proof-transport-selection-result.schema.json'")) { if (-not $transportBinding.Contains($required)) { throw "Transport selection OpenAPI binding is missing: $required" } }
    Write-Output '[Proof Transport Selection Schema/OpenAPI通过] request, result and binding'

    if (-not ((Get-Content -Raw -LiteralPath $transportExecutionProfileVector) | Test-Json -SchemaFile $transportExecutionProfileSchema -ErrorAction SilentlyContinue)) { throw 'Day39 execution profile failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $transportExecutionTraceVector) | Test-Json -SchemaFile $transportExecutionTraceSchema -ErrorAction SilentlyContinue)) { throw 'Day39 execution trace failed schema validation.' }
    $runtimeBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\proof-transport-runtime.openapi.yaml')
    foreach ($required in @('/proof-transport/execute:', "'./proof-transport-execution-profile.schema.json'", "'./proof-transport-execution-trace.schema.json'")) { if (-not $runtimeBinding.Contains($required)) { throw "Transport runtime OpenAPI binding is missing: $required" } }
    Write-Output '[Proof Transport Runtime Schema/OpenAPI通过] profile, trace and binding'

    if (-not ((Get-Content -Raw -LiteralPath $feedbackSelectionVector) | Test-Json -SchemaFile $feedbackSelectionSchema -ErrorAction SilentlyContinue)) { throw 'Day40 feedback-aware request failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $feedbackSelectionResultVector) | Test-Json -SchemaFile $feedbackSelectionResultSchema -ErrorAction SilentlyContinue)) { throw 'Day40 feedback-aware result failed schema validation.' }
    $feedbackSelectionBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\feedback-aware-transport-selection.openapi.yaml')
    foreach ($required in @('/proof-transport/select-feedback-aware:', "'./feedback-aware-transport-selection.schema.json'", "'./feedback-aware-transport-selection-result.schema.json'")) { if (-not $feedbackSelectionBinding.Contains($required)) { throw "Feedback-aware selection binding is missing: $required" } }
    Write-Output '[Feedback-aware Selection Schema/OpenAPI通过] request, result and binding'

    if (-not ((Get-Content -Raw -LiteralPath $transportReservationVector) | Test-Json -SchemaFile $transportReservationSchema -ErrorAction SilentlyContinue)) { throw 'Day41 transport reselection request failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $transportReservationReceiptVector) | Test-Json -SchemaFile $transportReservationReceiptSchema -ErrorAction SilentlyContinue)) { throw 'Day41 transport reservation receipt failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $transportCommitVector) | Test-Json -SchemaFile $transportCommitSchema -ErrorAction SilentlyContinue)) { throw 'Day41 transport commit request failed schema validation.' }
    $transportReservationBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\transport-reservation.openapi.yaml')
    foreach ($required in @('/transport-reservations:', '/transport-reservations/{reservationId}/reselect:', '/transport-reservations/{reservationId}/commit:', "'./transport-reservation-request.schema.json'", "'./transport-commit-request.schema.json'", "'./transport-reservation-receipt.schema.json'")) { if (-not $transportReservationBinding.Contains($required)) { throw "Transport reservation binding is missing: $required" } }
    Write-Output '[Transport Selection Reservation Schema/OpenAPI通过] reselection, commit, receipt and binding'

    if (-not ((Get-Content -Raw -LiteralPath $negotiationTraceVector) | Test-Json -SchemaFile $negotiationTraceSchema -ErrorAction SilentlyContinue)) { throw 'Day42 terminal negotiation trace failed schema validation.' }
    $negotiationTimelineBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\negotiation-timeline.openapi.yaml')
    foreach ($required in @('/negotiations/{negotiationId}/terminal-trace:', "'./negotiation-terminal-trace.schema.json'")) { if (-not $negotiationTimelineBinding.Contains($required)) { throw "Negotiation timeline binding is missing: $required" } }
    Write-Output '[Negotiation Timeline Schema/OpenAPI通过] terminal trace and evidence endpoint'

    if (-not ((Get-Content -Raw -LiteralPath $agentStateVector) | Test-Json -SchemaFile $agentStateSchema -ErrorAction SilentlyContinue)) { throw 'Day43 recovered persistent agent state failed schema validation.' }
    $agentRecoveryBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\agent-recovery.openapi.yaml')
    foreach ($required in @('/agents/{agentRole}/negotiations/{negotiationId}:', "'./agent-persistent-state.schema.json'")) { if (-not $agentRecoveryBinding.Contains($required)) { throw "Agent recovery binding is missing: $required" } }
    Write-Output '[Persistent Agent Recovery Schema/OpenAPI通过] recovered state and query operation'

    if (-not ((Get-Content -Raw -LiteralPath $multiResourceTerminalVector) | Test-Json -SchemaFile $multiResourceTerminalSchema -ErrorAction SilentlyContinue)) { throw 'Day44 multi-resource terminal evidence failed schema validation.' }
    $multiResourceTerminalBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\multi-resource-terminal.openapi.yaml')
    foreach ($required in @('/resource-transactions/{transactionId}/terminal-evidence:', "'./multi-resource-terminal-evidence.schema.json'")) { if (-not $multiResourceTerminalBinding.Contains($required)) { throw "Multi-resource terminal binding is missing: $required" } }
    Write-Output '[Multi-resource Terminal Schema/OpenAPI通过] coordinator decision and two resource states'

    # Test-Json does not resolve external JSON Schema references. Build an
    # in-memory validation bundle from the canonical ACCEPT_RECEIPT schema;
    # the published terminal schema itself keeps a single external $ref.
    $terminalValidationSchema = Get-Content -Raw -LiteralPath $replicatedResourceTerminalSchema | ConvertFrom-Json
    $canonicalReceiptDefinition = Get-Content -Raw -LiteralPath $acceptReceiptSchema | ConvertFrom-Json
    $terminalValidationSchema.'$defs'.acceptReceipt = $canonicalReceiptDefinition
    $terminalValidationSchemaText = $terminalValidationSchema | ConvertTo-Json -Depth 100
    if (-not ((Get-Content -Raw -LiteralPath $replicatedResourceTerminalVector) | Test-Json -Schema $terminalValidationSchemaText -ErrorAction SilentlyContinue)) { throw 'Day45 replicated-resource terminal evidence failed schema validation.' }
    $replicatedResourceBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\replicated-resource.openapi.yaml')
    foreach ($required in @('/resource-participants/{participantId}/quorum-decisions:', '/resource-transactions/{transactionId}/replicated-terminal-evidence:', "'./replicated-resource-terminal-evidence.schema.json'")) { if (-not $replicatedResourceBinding.Contains($required)) { throw "Replicated-resource binding is missing: $required" } }
    Write-Output '[Replicated-resource Terminal Schema/OpenAPI通过] signed quorum proof and two resource states'

    if (-not ((Get-Content -Raw -LiteralPath $replicatedResourceTimingProfileVector) | Test-Json -SchemaFile $replicatedResourceTimingProfileSchema -ErrorAction SilentlyContinue)) { throw 'Day46 replicated-resource timing profile failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $replicatedResourceTimingResultVector) | Test-Json -SchemaFile $replicatedResourceTimingResultSchema -ErrorAction SilentlyContinue)) { throw 'Day46 replicated-resource timing result failed schema validation.' }
    if (-not ((Get-Content -Raw -LiteralPath $replicatedResourceTimingAdmissionVector) | Test-Json -SchemaFile $replicatedResourceTimingAdmissionSchema -ErrorAction SilentlyContinue)) { throw 'Day49 replicated-resource timing admission failed schema validation.' }
    $replicatedResourceTimingBinding = Get-Content -Raw -LiteralPath (Join-Path $here '..\replicated-resource-timing.openapi.yaml')
    foreach ($required in @('/replicated-resource-timing/admit:', '/resource-transactions/{transactionId}/timing-result:', "'./replicated-resource-timing-profile.schema.json'", "'./replicated-resource-timing-admission.schema.json'", "'./replicated-resource-timing-result.schema.json'", "'./profile-control-error.schema.json'")) { if (-not $replicatedResourceTimingBinding.Contains($required)) { throw "Replicated-resource timing binding is missing: $required" } }
    Write-Output '[Replicated-resource Timing Schema/OpenAPI通过] profile, result and deterministic admission binding'

    if (-not ((Get-Content -Raw -LiteralPath $replicatedResourceEventTraceVector) | Test-Json -SchemaFile $replicatedResourceEventTraceSchema -ErrorAction SilentlyContinue)) { throw 'Day47 replicated-resource event trace failed schema validation.' }
    foreach ($required in @('/resource-transactions/{transactionId}/event-trace:', "'./replicated-resource-event-trace.schema.json'")) { if (-not $replicatedResourceTimingBinding.Contains($required)) { throw "Replicated-resource event-trace binding is missing: $required" } }
    Write-Output '[Replicated-resource Event Trace Schema/OpenAPI通过] ordered primitive events and accounting invariants'

    if (-not ((Get-Content -Raw -LiteralPath $protocolRegistryVector) | Test-Json -SchemaFile $protocolRegistrySchema -ErrorAction SilentlyContinue)) { throw 'Day49 frozen protocol registry failed schema validation.' }
    Write-Output '[Protocol Registry Schema通过] first-stage message, endpoint, error, state, signature and binding freeze'

    foreach ($path in Get-ChildItem -LiteralPath (Join-Path $here 'generated\errors') -Filter '*.json') {
        if (-not ((Get-Content -Raw -LiteralPath $path.FullName) | Test-Json -SchemaFile $errorSchema -ErrorAction SilentlyContinue)) {
            throw "Error response failed schema validation: $($path.Name)"
        }
        Write-Output "[错误响应Schema通过] $($path.Name)"
    }

    python -m unittest discover -s . -p 'test_*conformance.py' -v
    if ($LASTEXITCODE -ne 0) { throw 'Interface conformance unit tests failed.' }
}
finally {
    Pop-Location
}

Write-Output 'RDINP V0.4 conformance passed: 21 generated vectors, 11 public extension vectors, one frozen registry and 125 executable API/semantic tests including 8 kernel-lab readiness tests.'
