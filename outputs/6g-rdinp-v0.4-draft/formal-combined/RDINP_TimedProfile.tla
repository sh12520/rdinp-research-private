------------------------- MODULE RDINP_TimedProfile -------------------------
EXTENDS Naturals, TLC

CONSTANTS
    Deadline,
    BIR, BRI,
    RhoI, RhoR,
    DeltaIR, DeltaRI,
    PiR, PiI,
    Epsilon,
    CommitBy,
    ReservationUntil,
    ExpiryV1, ExpiryV2,
    MaxLogicalMessages,
    MaxTxIR, MaxTxRI,
    EnableUnsafeRepin,
    EnableUnsafeCancelInFlightCommit,
    EnableUnsafeRollbackCommitted,
    EnableUnsafeShortValidity

ASSUME /\ Deadline \in Nat \ {0}
       /\ BIR \in Nat
       /\ BRI \in Nat
       /\ RhoI \in Nat \ {0}
       /\ RhoR \in Nat \ {0}
       /\ DeltaIR \in Nat \ {0}
       /\ DeltaRI \in Nat \ {0}
       /\ PiR \in Nat
       /\ PiI \in Nat
       /\ Epsilon \in Nat
       /\ CommitBy \in 0..Deadline
       /\ ReservationUntil \in 0..Deadline
       /\ ExpiryV1 \in 0..Deadline
       /\ ExpiryV2 \in 0..Deadline
       /\ MaxLogicalMessages \in Nat
       /\ MaxTxIR \in Nat
       /\ MaxTxRI \in Nat
       /\ EnableUnsafeRepin \in BOOLEAN
       /\ EnableUnsafeCancelInFlightCommit \in BOOLEAN
       /\ EnableUnsafeRollbackCommitted \in BOOLEAN
       /\ EnableUnsafeShortValidity \in BOOLEAN

HIR == BIR * RhoI + DeltaIR + PiR + 2 * Epsilon
HRI == BRI * RhoR + DeltaRI + PiI + 2 * Epsilon

Versions == {1, 2}
ProfileExpiry(v) == IF v = 1 THEN ExpiryV1 ELSE ExpiryV2

P_ACTIVE     == "P_ACTIVE"
P_SUPERSEDED == "P_SUPERSEDED"
P_REVOKED    == "P_REVOKED"
ProfileStates == {P_ACTIVE, P_SUPERSEDED, P_REVOKED}

S_NONE         == "NO_REVOKE"
S_NEW_ONLY     == "NEW_ADMISSIONS_ONLY"
S_NONCOMMITTED == "ALL_NON_COMMITTED"
S_EMERGENCY    == "EMERGENCY_ALL"
RevokeScopes == {S_NEW_ONLY, S_NONCOMMITTED, S_EMERGENCY}

M_NONE   == "NONE"
M_PROPOSE == "PROPOSE"
M_OFFER   == "OFFER"
M_COMMIT  == "COMMIT"
M_ACK     == "COMMIT_ACK"
M_ABORT   == "ABORT_REQUEST"
M_TERM    == "TERMINATE"
MessageKinds == {M_NONE, M_PROPOSE, M_OFFER, M_COMMIT, M_ACK, M_ABORT, M_TERM}

I_CREATED       == "I_CREATED"
I_WAIT_RESPONSE == "I_WAIT_RESPONSE"
I_OFFERED       == "I_OFFERED"
I_COMMITTING    == "I_COMMITTING"
I_WAIT_TERMINAL == "I_WAIT_TERMINAL"
I_CONFIRMED     == "I_CONFIRMED"
I_REJECTED      == "I_REJECTED"
IStates == {
    I_CREATED, I_WAIT_RESPONSE, I_OFFERED, I_COMMITTING,
    I_WAIT_TERMINAL, I_CONFIRMED, I_REJECTED
}

R_IDLE       == "R_IDLE"
R_EVALUATING == "R_EVALUATING"
R_RESERVED   == "R_RESERVED"
R_CONFIRMED  == "R_CONFIRMED"
R_REJECTED   == "R_REJECTED"
R_RECOVERY   == "R_RECOVERY_REQUIRED"
RStates == {R_IDLE, R_EVALUATING, R_RESERVED, R_CONFIRMED, R_REJECTED, R_RECOVERY}

L_NONE      == "L_NONE"
L_TENTATIVE == "L_TENTATIVE"
L_COMMITTED == "L_COMMITTED"
L_RELEASED  == "L_RELEASED"
LedgerStates == {L_NONE, L_TENTATIVE, L_COMMITTED, L_RELEASED}

VARIABLES
    now,
    iState, rState,
    ledgerState, held,
    commitPersisted,
    successDecided, failureDecided,
    certificate, certificateKnown,
    inFlightKind, remainingDelay,
    logicalCount, txIR, txRI,
    headVersion, profileStatus, admissionOpen,
    pinnedVersion, pinnedDigest,
    updateDone, revokeDone,
    revokedVersion, revokedScope, revokePending,
    controlCount, driftSeen,
    pinChanged, cancelledCommit, commitRolledBack, invalidPin

vars == <<
    now, iState, rState, ledgerState, held,
    commitPersisted, successDecided, failureDecided,
    certificate, certificateKnown,
    inFlightKind, remainingDelay, logicalCount, txIR, txRI,
    headVersion, profileStatus, admissionOpen,
    pinnedVersion, pinnedDigest,
    updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
    controlCount, driftSeen,
    pinChanged, cancelledCommit, commitRolledBack, invalidPin
>>

AffectsPinned == pinnedVersion \in Versions /\ pinnedVersion = headVersion

PinnedExecutionAllowed ==
    IF pinnedVersion \in Versions
       THEN \/ profileStatus[pinnedVersion] \in {P_ACTIVE, P_SUPERSEDED}
            \/ /\ revokedVersion = pinnedVersion
               /\ revokedScope = S_NEW_ONLY
            \/ revokePending
       ELSE FALSE

TerminalAgreement ==
    \/ /\ iState = I_CONFIRMED
       /\ rState \in {R_CONFIRMED, R_RECOVERY}
       /\ ledgerState = L_COMMITTED
       /\ held
       /\ commitPersisted
       /\ successDecided
       /\ ~failureDecided
       /\ certificate
       /\ certificateKnown
    \/ /\ iState = I_REJECTED
       /\ rState = R_REJECTED
       /\ ledgerState \in {L_NONE, L_RELEASED}
       /\ ~held
       /\ ~commitPersisted
       /\ ~successDecided
       /\ failureDecided

LocalUrgent ==
    \/ iState = I_CREATED
    \/ rState = R_EVALUATING
    \/ iState = I_OFFERED
    \/ /\ rState = R_RESERVED
       /\ now >= ReservationUntil
       /\ ~commitPersisted

Init ==
    /\ now = 0
    /\ iState = I_CREATED
    /\ rState = R_IDLE
    /\ ledgerState = L_NONE
    /\ held = FALSE
    /\ commitPersisted = FALSE
    /\ successDecided = FALSE
    /\ failureDecided = FALSE
    /\ certificate = FALSE
    /\ certificateKnown = FALSE
    /\ inFlightKind = M_NONE
    /\ remainingDelay = 0
    /\ logicalCount = 0
    /\ txIR = 0
    /\ txRI = 0
    /\ headVersion = 1
    /\ profileStatus = [v \in Versions |-> IF v = 1 THEN P_ACTIVE ELSE P_SUPERSEDED]
    /\ admissionOpen = TRUE
    /\ pinnedVersion = 0
    /\ pinnedDigest = 0
    /\ updateDone = FALSE
    /\ revokeDone = FALSE
    /\ revokedVersion = 0
    /\ revokedScope = S_NONE
    /\ revokePending = FALSE
    /\ controlCount = 0
    /\ driftSeen = FALSE
    /\ pinChanged = FALSE
    /\ cancelledCommit = FALSE
    /\ commitRolledBack = FALSE
    /\ invalidPin = FALSE

IStart(d, a) ==
    /\ iState = I_CREATED
    /\ admissionOpen
    /\ profileStatus[headVersion] = P_ACTIVE
    /\ inFlightKind = M_NONE
    /\ Deadline <= ProfileExpiry(headVersion) \/ EnableUnsafeShortValidity
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ now + d <= Deadline
    /\ iState' = I_WAIT_RESPONSE
    /\ inFlightKind' = M_PROPOSE
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txIR' = txIR + a
    /\ pinnedVersion' = headVersion
    /\ pinnedDigest' = headVersion
    /\ invalidPin' = (invalidPin \/ (Deadline > ProfileExpiry(headVersion)))
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown, txRI,
        headVersion, profileStatus, admissionOpen,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack
       >>

RejectClosedAdmission ==
    /\ iState = I_CREATED
    /\ ~admissionOpen
    /\ iState' = I_REJECTED
    /\ rState' = R_REJECTED
    /\ failureDecided' = TRUE
    /\ ledgerState' = L_NONE
    /\ held' = FALSE
    /\ UNCHANGED <<
        now, commitPersisted, successDecided,
        certificate, certificateKnown,
        inFlightKind, remainingDelay, logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

TickInFlight ==
    /\ inFlightKind # M_NONE
    /\ remainingDelay > 1
    /\ now < Deadline
    /\ now' = now + 1
    /\ remainingDelay' = remainingDelay - 1
    /\ UNCHANGED <<
        iState, rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown,
        inFlightKind, logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

DeliverPropose ==
    /\ inFlightKind = M_PROPOSE
    /\ remainingDelay = 1
    /\ rState = R_IDLE
    /\ PinnedExecutionAllowed
    /\ now' = now + 1
    /\ rState' = R_EVALUATING
    /\ inFlightKind' = M_NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        iState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown, logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

RMakeOffer(d, a) ==
    /\ rState = R_EVALUATING
    /\ inFlightKind = M_NONE
    /\ PinnedExecutionAllowed
    /\ now + HRI <= CommitBy
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ rState' = R_RESERVED
    /\ ledgerState' = L_TENTATIVE
    /\ held' = TRUE
    /\ inFlightKind' = M_OFFER
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txRI' = txRI + a
    /\ UNCHANGED <<
        now, iState, commitPersisted,
        successDecided, failureDecided,
        certificate, certificateKnown, txIR,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

DeliverOffer ==
    /\ inFlightKind = M_OFFER
    /\ remainingDelay = 1
    /\ iState = I_WAIT_RESPONSE
    /\ rState = R_RESERVED
    /\ PinnedExecutionAllowed
    /\ now' = now + 1
    /\ iState' = I_OFFERED
    /\ inFlightKind' = M_NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown, logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

IChooseCommit(d, a) ==
    /\ iState = I_OFFERED
    /\ rState = R_RESERVED
    /\ inFlightKind = M_NONE
    /\ PinnedExecutionAllowed
    /\ now <= CommitBy
    /\ now + HIR <= ReservationUntil
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ iState' = I_COMMITTING
    /\ commitPersisted' = TRUE
    /\ inFlightKind' = M_COMMIT
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txIR' = txIR + a
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        successDecided, failureDecided,
        certificate, certificateKnown, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

IChooseAbort(d, a) ==
    /\ iState = I_OFFERED
    /\ rState = R_RESERVED
    /\ inFlightKind = M_NONE
    /\ ~commitPersisted
    /\ now + HIR + HRI <= Deadline
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ iState' = I_WAIT_TERMINAL
    /\ inFlightKind' = M_ABORT
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txIR' = txIR + a
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

DeliverCommit(d, a) ==
    /\ inFlightKind = M_COMMIT
    /\ remainingDelay = 1
    /\ rState = R_RESERVED
    /\ ledgerState = L_TENTATIVE
    /\ held
    /\ commitPersisted
    /\ PinnedExecutionAllowed
    /\ now + 1 <= ReservationUntil
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now' = now + 1
    /\ rState' = IF revokePending /\ revokedScope = S_EMERGENCY THEN R_RECOVERY ELSE R_CONFIRMED
    /\ ledgerState' = L_COMMITTED
    /\ successDecided' = TRUE
    /\ certificate' = TRUE
    /\ inFlightKind' = M_ACK
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txRI' = txRI + a
    /\ revokePending' = FALSE
    /\ UNCHANGED <<
        iState, held, commitPersisted, failureDecided,
        certificateKnown, txIR,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

DeliverAbort(d, a) ==
    /\ inFlightKind = M_ABORT
    /\ remainingDelay = 1
    /\ rState = R_RESERVED
    /\ ledgerState = L_TENTATIVE
    /\ ~commitPersisted
    /\ now + 1 <= ReservationUntil
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now' = now + 1
    /\ rState' = R_REJECTED
    /\ ledgerState' = L_RELEASED
    /\ held' = FALSE
    /\ failureDecided' = TRUE
    /\ inFlightKind' = M_TERM
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txRI' = txRI + a
    /\ UNCHANGED <<
        iState, commitPersisted, successDecided,
        certificate, certificateKnown, txIR,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

DeliverAck ==
    /\ inFlightKind = M_ACK
    /\ remainingDelay = 1
    /\ iState = I_COMMITTING
    /\ rState \in {R_CONFIRMED, R_RECOVERY}
    /\ certificate
    /\ now' = now + 1
    /\ iState' = I_CONFIRMED
    /\ certificateKnown' = TRUE
    /\ inFlightKind' = M_NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided, certificate,
        logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

DeliverTerminate ==
    /\ inFlightKind = M_TERM
    /\ remainingDelay = 1
    /\ iState = I_WAIT_TERMINAL
    /\ rState = R_REJECTED
    /\ failureDecided
    /\ now' = now + 1
    /\ iState' = I_REJECTED
    /\ inFlightKind' = M_NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown,
        logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

RTimeoutReject(d, a) ==
    /\ rState = R_RESERVED
    /\ ledgerState = L_TENTATIVE
    /\ now >= ReservationUntil
    /\ ~commitPersisted
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now + d <= Deadline
    /\ iState' = I_WAIT_TERMINAL
    /\ rState' = R_REJECTED
    /\ ledgerState' = L_RELEASED
    /\ held' = FALSE
    /\ failureDecided' = TRUE
    /\ inFlightKind' = M_TERM
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txRI' = txRI + a
    /\ UNCHANGED <<
        now, commitPersisted, successDecided,
        certificate, certificateKnown, txIR,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

UpdateProfile ==
    /\ ~updateDone
    /\ headVersion = 1
    /\ headVersion' = 2
    /\ profileStatus' = [profileStatus EXCEPT ![1] = P_SUPERSEDED, ![2] = P_ACTIVE]
    /\ admissionOpen' = TRUE
    /\ updateDone' = TRUE
    /\ controlCount' = controlCount + 1
    /\ IF EnableUnsafeRepin /\ pinnedVersion \in Versions
          THEN /\ pinnedVersion' = 2
               /\ pinnedDigest' = 2
               /\ pinChanged' = TRUE
          ELSE /\ pinnedVersion' = pinnedVersion
               /\ pinnedDigest' = pinnedDigest
               /\ pinChanged' = pinChanged
    /\ UNCHANGED <<
        now, iState, rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown,
        inFlightKind, remainingDelay, logicalCount, txIR, txRI,
        revokeDone, revokedVersion, revokedScope, revokePending,
        driftSeen, cancelledCommit, commitRolledBack, invalidPin
       >>

RevokeMeta(scope) ==
    /\ ~revokeDone
    /\ scope \in RevokeScopes
    /\ profileStatus[headVersion] = P_ACTIVE
    /\ profileStatus' = [profileStatus EXCEPT ![headVersion] = P_REVOKED]
    /\ admissionOpen' = FALSE
    /\ revokeDone' = TRUE
    /\ revokedVersion' = headVersion
    /\ revokedScope' = scope
    /\ controlCount' = controlCount + 1

RevokeNoImpact(scope) ==
    /\ RevokeMeta(scope)
    /\ \/ ~AffectsPinned
       \/ scope = S_NEW_ONLY
       \/ successDecided
       \/ failureDecided
    /\ LET rollback == AffectsPinned /\ successDecided /\ scope = S_EMERGENCY /\ EnableUnsafeRollbackCommitted IN
       /\ iState' = iState
       /\ rState' = IF AffectsPinned /\ successDecided /\ scope = S_EMERGENCY
                        THEN IF rollback THEN R_REJECTED ELSE R_RECOVERY
                        ELSE rState
       /\ ledgerState' = IF rollback THEN L_RELEASED ELSE ledgerState
       /\ held' = IF rollback THEN FALSE ELSE held
       /\ commitPersisted' = commitPersisted
       /\ successDecided' = IF rollback THEN FALSE ELSE successDecided
       /\ failureDecided' = failureDecided
       /\ certificate' = IF rollback THEN FALSE ELSE certificate
       /\ certificateKnown' = IF rollback THEN FALSE ELSE certificateKnown
       /\ inFlightKind' = IF rollback THEN M_NONE ELSE inFlightKind
       /\ remainingDelay' = IF rollback THEN 0 ELSE remainingDelay
       /\ revokePending' = revokePending
       /\ commitRolledBack' = (commitRolledBack \/ rollback)
    /\ UNCHANGED <<
        now, logicalCount, txIR, txRI,
        headVersion, pinnedVersion, pinnedDigest, updateDone,
        driftSeen, pinChanged, cancelledCommit, invalidPin
       >>

RevokePreCommit(scope, d, a) ==
    /\ RevokeMeta(scope)
    /\ AffectsPinned
    /\ scope \in {S_NONCOMMITTED, S_EMERGENCY}
    /\ ~commitPersisted
    /\ ~successDecided
    /\ ~failureDecided
    /\ rState # R_RESERVED
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now + d <= Deadline
    /\ iState' = I_WAIT_TERMINAL
    /\ rState' = R_REJECTED
    /\ ledgerState' = IF ledgerState = L_TENTATIVE THEN L_RELEASED ELSE ledgerState
    /\ held' = FALSE
    /\ failureDecided' = TRUE
    /\ inFlightKind' = M_TERM
    /\ remainingDelay' = d
    /\ logicalCount' = logicalCount + 1
    /\ txRI' = txRI + a
    /\ revokePending' = FALSE
    /\ UNCHANGED <<
        now, commitPersisted, successDecided,
        certificate, certificateKnown, txIR,
        headVersion, pinnedVersion, pinnedDigest, updateDone,
        driftSeen, pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

RevokeInFlightCommit(scope) ==
    /\ RevokeMeta(scope)
    /\ AffectsPinned
    /\ scope \in {S_NONCOMMITTED, S_EMERGENCY}
    /\ ~successDecided
    /\ ~failureDecided
    /\ rState = R_RESERVED
    /\ LET unsafeCancel == EnableUnsafeCancelInFlightCommit /\ commitPersisted IN
       /\ iState' = iState
       /\ rState' = IF unsafeCancel THEN R_RECOVERY ELSE rState
       /\ ledgerState' = IF unsafeCancel THEN L_RELEASED ELSE ledgerState
       /\ held' = IF unsafeCancel THEN FALSE ELSE held
       /\ inFlightKind' = IF unsafeCancel THEN M_NONE ELSE inFlightKind
       /\ remainingDelay' = IF unsafeCancel THEN 0 ELSE remainingDelay
       /\ revokePending' = ~unsafeCancel
       /\ cancelledCommit' = (cancelledCommit \/ unsafeCancel)
    /\ commitPersisted' = commitPersisted
    /\ successDecided' = successDecided
    /\ failureDecided' = failureDecided
    /\ certificate' = certificate
    /\ certificateKnown' = certificateKnown
    /\ UNCHANGED <<
        now, logicalCount, txIR, txRI,
        headVersion, pinnedVersion, pinnedDigest, updateDone,
        driftSeen, pinChanged, commitRolledBack, invalidPin
       >>

DriftAlert ==
    /\ ~driftSeen
    /\ driftSeen' = TRUE
    /\ UNCHANGED <<
        now, iState, rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown,
        inFlightKind, remainingDelay, logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

IdleTick ==
    /\ inFlightKind = M_NONE
    /\ ~LocalUrgent
    /\ now < Deadline
    /\ now' = now + 1
    /\ UNCHANGED <<
        iState, rState, ledgerState, held,
        commitPersisted, successDecided, failureDecided,
        certificate, certificateKnown,
        inFlightKind, remainingDelay, logicalCount, txIR, txRI,
        headVersion, profileStatus, admissionOpen,
        pinnedVersion, pinnedDigest,
        updateDone, revokeDone, revokedVersion, revokedScope, revokePending,
        controlCount, driftSeen,
        pinChanged, cancelledCommit, commitRolledBack, invalidPin
       >>

Next ==
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IStart(d, a)
    \/ RejectClosedAdmission
    \/ TickInFlight
    \/ DeliverPropose
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : RMakeOffer(d, a)
    \/ DeliverOffer
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IChooseCommit(d, a)
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IChooseAbort(d, a)
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : DeliverCommit(d, a)
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : DeliverAbort(d, a)
    \/ DeliverAck
    \/ DeliverTerminate
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : RTimeoutReject(d, a)
    \/ UpdateProfile
    \/ \E scope \in RevokeScopes : RevokeNoImpact(scope)
    \/ \E scope \in RevokeScopes, d \in 1..HRI, a \in 1..(BRI + 1) : RevokePreCommit(scope, d, a)
    \/ \E scope \in RevokeScopes : RevokeInFlightCommit(scope)
    \/ DriftAlert
    \/ IdleTick

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

TimingConstantsOK ==
    /\ CommitBy = Deadline - HIR - HRI
    /\ ReservationUntil = Deadline - HRI
    /\ ReservationUntil - CommitBy = HIR
    /\ MaxLogicalMessages = 4
    /\ MaxTxIR = 2 * (BIR + 1)
    /\ MaxTxRI = 2 * (BRI + 1)

TypeOK ==
    /\ now \in 0..Deadline
    /\ iState \in IStates
    /\ rState \in RStates
    /\ ledgerState \in LedgerStates
    /\ held \in BOOLEAN
    /\ commitPersisted \in BOOLEAN
    /\ successDecided \in BOOLEAN
    /\ failureDecided \in BOOLEAN
    /\ certificate \in BOOLEAN
    /\ certificateKnown \in BOOLEAN
    /\ inFlightKind \in MessageKinds
    /\ remainingDelay \in 0..Deadline
    /\ logicalCount \in Nat
    /\ txIR \in Nat
    /\ txRI \in Nat
    /\ headVersion \in Versions
    /\ profileStatus \in [Versions -> ProfileStates]
    /\ admissionOpen \in BOOLEAN
    /\ pinnedVersion \in {0, 1, 2}
    /\ pinnedDigest \in {0, 1, 2}
    /\ updateDone \in BOOLEAN
    /\ revokeDone \in BOOLEAN
    /\ revokedVersion \in {0, 1, 2}
    /\ revokedScope \in RevokeScopes \cup {S_NONE}
    /\ revokePending \in BOOLEAN
    /\ controlCount \in 0..2
    /\ driftSeen \in BOOLEAN
    /\ pinChanged \in BOOLEAN
    /\ cancelledCommit \in BOOLEAN
    /\ commitRolledBack \in BOOLEAN
    /\ invalidPin \in BOOLEAN

FlightIsBounded ==
    /\ (inFlightKind = M_NONE) = (remainingDelay = 0)
    /\ now + remainingDelay <= Deadline

ProfileHeadConsistent ==
    /\ (admissionOpen => profileStatus[headVersion] = P_ACTIVE)
    /\ (~admissionOpen => profileStatus[headVersion] = P_REVOKED)

PinnedProfileWellFormed ==
    /\ pinnedVersion = pinnedDigest
    /\ (pinnedVersion = 0 => iState \in {I_CREATED, I_REJECTED})
    /\ (pinnedVersion \in Versions => iState # I_CREATED)

PinnedProfileImmutable == ~pinChanged

PinnedValidityCoversDeadline == ~invalidPin

ResourceStateConsistent ==
    /\ (rState = R_RESERVED => ledgerState = L_TENTATIVE /\ held)
    /\ (rState = R_CONFIRMED => ledgerState = L_COMMITTED /\ held)
    /\ (rState = R_REJECTED => ledgerState \in {L_NONE, L_RELEASED} /\ ~held)
    /\ (rState = R_RECOVERY /\ successDecided => ledgerState = L_COMMITTED /\ held)

UniqueTerminalDecision == ~(successDecided /\ failureDecided)

CommitIsIrreversible ==
    successDecided =>
        /\ rState \in {R_CONFIRMED, R_RECOVERY}
        /\ ledgerState = L_COMMITTED
        /\ held
        /\ commitPersisted
        /\ certificate
        /\ ~failureDecided

NoAbortAfterPersistedCommit == commitPersisted => ~failureDecided

InFlightCommitSurvivesRevoke == ~cancelledCommit

CommittedResourceNeverRolledBack == ~commitRolledBack

MessageBudgetOK ==
    /\ logicalCount <= MaxLogicalMessages
    /\ txIR <= MaxTxIR
    /\ txRI <= MaxTxRI
    /\ controlCount <= 2

DeadlineAgreement == now = Deadline => TerminalAgreement

EventuallyDeadlineAgreement == <> (now = Deadline /\ TerminalAgreement)

=============================================================================
