--------------------------- MODULE RDINP_Timed ---------------------------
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
    MaxLogicalMessages,
    MaxTxIR,
    MaxTxRI,
    EnableUnsafeCommit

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
       /\ MaxLogicalMessages \in Nat
       /\ MaxTxIR \in Nat
       /\ MaxTxRI \in Nat
       /\ EnableUnsafeCommit \in BOOLEAN

HIR == BIR * RhoI + DeltaIR + PiR + 2 * Epsilon
HRI == BRI * RhoR + DeltaRI + PiI + 2 * Epsilon

NONE      == "NONE"
PROPOSE   == "PROPOSE"
OFFER     == "OFFER"
COMMIT    == "COMMIT"
ACK       == "COMMIT_ACK"
ABORT_REQ == "ABORT_REQUEST"
ABORT_DEC == "ABORT_DECISION"

MessageKinds == {NONE, PROPOSE, OFFER, COMMIT, ACK, ABORT_REQ, ABORT_DEC}

I_CREATED       == "I_CREATED"
I_WAIT_RESPONSE == "I_WAIT_RESPONSE"
I_OFFERED       == "I_OFFERED"
I_COMMITTING    == "I_COMMITTING"
I_WAIT_TERMINAL == "I_WAIT_TERMINAL"
I_CONFIRMED     == "I_CONFIRMED"
I_ABORTED       == "I_ABORTED"

IStates == {
    I_CREATED, I_WAIT_RESPONSE, I_OFFERED, I_COMMITTING,
    I_WAIT_TERMINAL, I_CONFIRMED, I_ABORTED
}

R_IDLE       == "R_IDLE"
R_EVALUATING == "R_EVALUATING"
R_RESERVED   == "R_RESERVED"
R_CONFIRMED  == "R_CONFIRMED"
R_ABORTED    == "R_ABORTED"

RStates == {R_IDLE, R_EVALUATING, R_RESERVED, R_CONFIRMED, R_ABORTED}

L_NONE      == "NONE"
L_TENTATIVE == "TENTATIVE"
L_COMMITTED == "COMMITTED"
L_RELEASED  == "RELEASED"

LedgerStates == {L_NONE, L_TENTATIVE, L_COMMITTED, L_RELEASED}

VARIABLES
    now,
    iState,
    rState,
    ledgerState,
    held,
    commitPersisted,
    commitStamp,
    successDecided,
    abortDecided,
    certificate,
    certificateKnown,
    inFlightKind,
    remainingDelay,
    logicalCount,
    txIR,
    txRI

vars == <<
    now, iState, rState, ledgerState, held,
    commitPersisted, commitStamp,
    successDecided, abortDecided,
    certificate, certificateKnown,
    inFlightKind, remainingDelay,
    logicalCount, txIR, txRI
>>

TerminalAgreement ==
    \/ /\ iState = I_CONFIRMED
       /\ rState = R_CONFIRMED
       /\ ledgerState = L_COMMITTED
       /\ held
       /\ successDecided
       /\ ~abortDecided
       /\ certificate
       /\ certificateKnown
    \/ /\ iState = I_ABORTED
       /\ rState = R_ABORTED
       /\ ledgerState = L_RELEASED
       /\ ~held
       /\ ~successDecided
       /\ abortDecided

LocalUrgent ==
    \/ iState = I_CREATED
    \/ rState = R_EVALUATING
    \/ iState = I_OFFERED
    \/ /\ rState = R_RESERVED
          /\ now >= ReservationUntil

Init ==
    /\ now                = 0
    /\ iState             = I_CREATED
    /\ rState             = R_IDLE
    /\ ledgerState        = L_NONE
    /\ held               = FALSE
    /\ commitPersisted    = FALSE
    /\ commitStamp        = 0
    /\ successDecided     = FALSE
    /\ abortDecided       = FALSE
    /\ certificate        = FALSE
    /\ certificateKnown   = FALSE
    /\ inFlightKind       = NONE
    /\ remainingDelay     = 0
    /\ logicalCount       = 0
    /\ txIR               = 0
    /\ txRI               = 0

IStart(d, a) ==
    /\ iState = I_CREATED
    /\ inFlightKind = NONE
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ now + d <= Deadline
    /\ iState'         = I_WAIT_RESPONSE
    /\ inFlightKind'   = PROPOSE
    /\ remainingDelay' = d
    /\ logicalCount'   = logicalCount + 1
    /\ txIR'           = txIR + a
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown, txRI
       >>

TickInFlight ==
    /\ inFlightKind # NONE
    /\ remainingDelay > 1
    /\ now < Deadline
    /\ now' = now + 1
    /\ remainingDelay' = remainingDelay - 1
    /\ UNCHANGED <<
        iState, rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown,
        inFlightKind, logicalCount, txIR, txRI
       >>

DeliverPropose ==
    /\ inFlightKind = PROPOSE
    /\ remainingDelay = 1
    /\ rState = R_IDLE
    /\ now'            = now + 1
    /\ rState'         = R_EVALUATING
    /\ inFlightKind'   = NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        iState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown,
        logicalCount, txIR, txRI
       >>

RMakeOffer(d, a) ==
    /\ rState = R_EVALUATING
    /\ inFlightKind = NONE
    /\ now + HRI <= CommitBy
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ rState'         = R_RESERVED
    /\ ledgerState'    = L_TENTATIVE
    /\ held'           = TRUE
    /\ inFlightKind'   = OFFER
    /\ remainingDelay' = d
    /\ logicalCount'   = logicalCount + 1
    /\ txRI'           = txRI + a
    /\ UNCHANGED <<
        now, iState, commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown, txIR
       >>

DeliverOffer ==
    /\ inFlightKind = OFFER
    /\ remainingDelay = 1
    /\ iState = I_WAIT_RESPONSE
    /\ rState = R_RESERVED
    /\ now'            = now + 1
    /\ iState'         = I_OFFERED
    /\ inFlightKind'   = NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown,
        logicalCount, txIR, txRI
       >>

IChooseCommit(d, a) ==
    /\ iState = I_OFFERED
    /\ rState = R_RESERVED
    /\ inFlightKind = NONE
    /\ now <= CommitBy
    /\ now + HIR <= ReservationUntil
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ iState'          = I_COMMITTING
    /\ commitPersisted' = TRUE
    /\ commitStamp'     = now
    /\ inFlightKind'    = COMMIT
    /\ remainingDelay'  = d
    /\ logicalCount'    = logicalCount + 1
    /\ txIR'            = txIR + a
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        successDecided, abortDecided,
        certificate, certificateKnown, txRI
       >>

\* 仅供负向对照：允许 I 在无法保证 COMMIT 于租约内送达时仍然提交。
IChooseCommitUnsafe(d, a) ==
    /\ EnableUnsafeCommit
    /\ iState = I_OFFERED
    /\ rState = R_RESERVED
    /\ inFlightKind = NONE
    /\ now <= CommitBy
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ iState'          = I_COMMITTING
    /\ commitPersisted' = TRUE
    /\ commitStamp'     = now
    /\ inFlightKind'    = COMMIT
    /\ remainingDelay'  = d
    /\ logicalCount'    = logicalCount + 1
    /\ txIR'            = txIR + a
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        successDecided, abortDecided,
        certificate, certificateKnown, txRI
       >>

IChooseAbort(d, a) ==
    /\ iState = I_OFFERED
    /\ rState = R_RESERVED
    /\ inFlightKind = NONE
    /\ ~commitPersisted
    /\ now + HIR + HRI <= Deadline
    /\ d \in 1..HIR
    /\ a \in 1..(BIR + 1)
    /\ iState'         = I_WAIT_TERMINAL
    /\ inFlightKind'   = ABORT_REQ
    /\ remainingDelay' = d
    /\ logicalCount'   = logicalCount + 1
    /\ txIR'           = txIR + a
    /\ UNCHANGED <<
        now, rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown, txRI
       >>

DeliverCommit(d, a) ==
    /\ inFlightKind = COMMIT
    /\ remainingDelay = 1
    /\ rState = R_RESERVED
    /\ ledgerState = L_TENTATIVE
    /\ commitPersisted
    /\ commitStamp <= CommitBy
    /\ now + 1 <= ReservationUntil
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now'            = now + 1
    /\ rState'         = R_CONFIRMED
    /\ ledgerState'    = L_COMMITTED
    /\ successDecided' = TRUE
    /\ certificate'    = TRUE
    /\ inFlightKind'   = ACK
    /\ remainingDelay' = d
    /\ logicalCount'   = logicalCount + 1
    /\ txRI'           = txRI + a
    /\ UNCHANGED <<
        iState, held, commitPersisted, commitStamp,
        abortDecided, certificateKnown, txIR
       >>

DeliverAbortRequest(d, a) ==
    /\ inFlightKind = ABORT_REQ
    /\ remainingDelay = 1
    /\ rState = R_RESERVED
    /\ ledgerState = L_TENTATIVE
    /\ ~commitPersisted
    /\ now + 1 <= ReservationUntil
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now'            = now + 1
    /\ rState'         = R_ABORTED
    /\ ledgerState'    = L_RELEASED
    /\ held'           = FALSE
    /\ abortDecided'   = TRUE
    /\ inFlightKind'   = ABORT_DEC
    /\ remainingDelay' = d
    /\ logicalCount'   = logicalCount + 1
    /\ txRI'           = txRI + a
    /\ UNCHANGED <<
        iState, commitPersisted, commitStamp,
        successDecided, certificate, certificateKnown, txIR
       >>

RTimeoutAbort(d, a) ==
    /\ rState = R_RESERVED
    /\ ledgerState = L_TENTATIVE
    /\ now >= ReservationUntil
    /\ ~successDecided
    /\ ~abortDecided
    /\ d \in 1..HRI
    /\ a \in 1..(BRI + 1)
    /\ now + d <= Deadline
    /\ rState'         = R_ABORTED
    /\ ledgerState'    = L_RELEASED
    /\ held'           = FALSE
    /\ abortDecided'   = TRUE
    /\ inFlightKind'   = ABORT_DEC
    /\ remainingDelay' = d
    /\ logicalCount'   = logicalCount + 1
    /\ txRI'           = txRI + a
    /\ UNCHANGED <<
        now, iState, commitPersisted, commitStamp,
        successDecided, certificate, certificateKnown, txIR
       >>

DeliverAck ==
    /\ inFlightKind = ACK
    /\ remainingDelay = 1
    /\ iState = I_COMMITTING
    /\ rState = R_CONFIRMED
    /\ certificate
    /\ now'              = now + 1
    /\ iState'           = I_CONFIRMED
    /\ certificateKnown' = TRUE
    /\ inFlightKind'     = NONE
    /\ remainingDelay'   = 0
    /\ UNCHANGED <<
        rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided, certificate,
        logicalCount, txIR, txRI
       >>

DeliverAbortDecision ==
    /\ inFlightKind = ABORT_DEC
    /\ remainingDelay = 1
    /\ iState = I_WAIT_TERMINAL
    /\ rState = R_ABORTED
    /\ abortDecided
    /\ now'            = now + 1
    /\ iState'         = I_ABORTED
    /\ inFlightKind'   = NONE
    /\ remainingDelay' = 0
    /\ UNCHANGED <<
        rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown,
        logicalCount, txIR, txRI
       >>

IdleTick ==
    /\ inFlightKind = NONE
    /\ ~LocalUrgent
    /\ now < Deadline
    /\ now' = now + 1
    /\ UNCHANGED <<
        iState, rState, ledgerState, held,
        commitPersisted, commitStamp,
        successDecided, abortDecided,
        certificate, certificateKnown,
        inFlightKind, remainingDelay,
        logicalCount, txIR, txRI
       >>

Next ==
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IStart(d, a)
    \/ TickInFlight
    \/ DeliverPropose
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : RMakeOffer(d, a)
    \/ DeliverOffer
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IChooseCommit(d, a)
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IChooseCommitUnsafe(d, a)
    \/ \E d \in 1..HIR, a \in 1..(BIR + 1) : IChooseAbort(d, a)
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : DeliverCommit(d, a)
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : DeliverAbortRequest(d, a)
    \/ \E d \in 1..HRI, a \in 1..(BRI + 1) : RTimeoutAbort(d, a)
    \/ DeliverAck
    \/ DeliverAbortDecision
    \/ IdleTick

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

TimingProfileOK ==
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
    /\ commitStamp \in 0..Deadline
    /\ successDecided \in BOOLEAN
    /\ abortDecided \in BOOLEAN
    /\ certificate \in BOOLEAN
    /\ certificateKnown \in BOOLEAN
    /\ inFlightKind \in MessageKinds
    /\ remainingDelay \in 0..Deadline
    /\ logicalCount \in Nat
    /\ txIR \in Nat
    /\ txRI \in Nat

FlightIsBounded ==
    /\ (inFlightKind = NONE) = (remainingDelay = 0)
    /\ now + remainingDelay <= Deadline

ResourceStateConsistent ==
    /\ (rState = R_RESERVED => ledgerState = L_TENTATIVE /\ held)
    /\ (rState = R_CONFIRMED => ledgerState = L_COMMITTED /\ held)
    /\ (rState = R_ABORTED => ledgerState = L_RELEASED /\ ~held)

UniqueTerminalDecision == ~(successDecided /\ abortDecided)

CommitIsIrreversible ==
    successDecided =>
        /\ rState = R_CONFIRMED
        /\ ledgerState = L_COMMITTED
        /\ held
        /\ certificate
        /\ ~abortDecided

NoAbortAfterPersistedCommit == commitPersisted => ~abortDecided

CommitWindowSound ==
    commitPersisted =>
        /\ commitStamp <= CommitBy
        /\ CommitBy + HIR <= ReservationUntil

MessageBudgetOK ==
    /\ logicalCount <= MaxLogicalMessages
    /\ txIR <= MaxTxIR
    /\ txRI <= MaxTxRI

DeadlineAgreement == now = Deadline => TerminalAgreement

EventuallyDeadlineAgreement == <> (now = Deadline /\ TerminalAgreement)

=============================================================================
