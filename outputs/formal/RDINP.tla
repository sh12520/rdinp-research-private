------------------------------ MODULE RDINP ------------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS Negotiations, ResourceUnits, Copies, NoResource, NoOwner,
          EnableBadInjection, EnableUnsafeAllocation

ASSUME /\ Negotiations # {}
       /\ ResourceUnits # {}
       /\ Copies # {}
       /\ NoResource \notin ResourceUnits
       /\ NoOwner \notin Negotiations
       /\ EnableBadInjection \in BOOLEAN
       /\ EnableUnsafeAllocation \in BOOLEAN

PROPOSE   == "PROPOSE"
OFFER     == "OFFER"
COMMIT    == "COMMIT"
ACK       == "COMMIT_ACK"
ABORT_REQ == "ABORT_REQUEST"
ABORT_DEC == "ABORT_DECISION"

MessageKinds == {PROPOSE, OFFER, COMMIT, ACK, ABORT_REQ, ABORT_DEC}

I_CREATED       == "I_CREATED"
I_WAIT_RESPONSE == "I_WAIT_RESPONSE"
I_OFFERED       == "I_OFFERED"
I_COMMITTING    == "I_COMMITTING"
I_WAIT_TERMINAL == "I_WAIT_TERMINAL"
I_CONFIRMED     == "I_CONFIRMED"
I_ABORTED       == "I_ABORTED"

IStates == {
    I_CREATED,
    I_WAIT_RESPONSE,
    I_OFFERED,
    I_COMMITTING,
    I_WAIT_TERMINAL,
    I_CONFIRMED,
    I_ABORTED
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

Message == [
    negotiation : Negotiations,
    kind          : MessageKinds,
    copy          : Copies,
    authenticated : BOOLEAN
]

LogicalKey == [negotiation : Negotiations, kind : MessageKinds]

Key(n, k) == [negotiation |-> n, kind |-> k]
KeyOf(m)  == Key(m.negotiation, m.kind)

HonestCopies(n, k) == {
    [negotiation |-> n,
     kind          |-> k,
     copy          |-> c,
     authenticated |-> TRUE] : c \in Copies
}

BadMessage(n, k, c) ==
    [negotiation |-> n,
     kind          |-> k,
     copy          |-> c,
     authenticated |-> FALSE]

VARIABLES
    iState,
    rState,
    ledgerState,
    reservation,
    heldBy,
    commitPersisted,
    successDecided,
    abortDecided,
    certificate,
    certificateKnown,
    commitCount,
    everCommitted,
    network,
    sentLogical,
    processedLogical,
    badInjected

vars == <<
    iState,
    rState,
    ledgerState,
    reservation,
    heldBy,
    commitPersisted,
    successDecided,
    abortDecided,
    certificate,
    certificateKnown,
    commitCount,
    everCommitted,
    network,
    sentLogical,
    processedLogical,
    badInjected
>>

Active(n) == ledgerState[n] \in {L_TENTATIVE, L_COMMITTED}

Init ==
    /\ iState           = [n \in Negotiations |-> I_CREATED]
    /\ rState           = [n \in Negotiations |-> R_IDLE]
    /\ ledgerState      = [n \in Negotiations |-> L_NONE]
    /\ reservation      = [n \in Negotiations |-> NoResource]
    /\ heldBy           = [u \in ResourceUnits |-> NoOwner]
    /\ commitPersisted  = [n \in Negotiations |-> FALSE]
    /\ successDecided   = [n \in Negotiations |-> FALSE]
    /\ abortDecided     = [n \in Negotiations |-> FALSE]
    /\ certificate      = [n \in Negotiations |-> FALSE]
    /\ certificateKnown = [n \in Negotiations |-> FALSE]
    /\ commitCount      = [n \in Negotiations |-> 0]
    /\ everCommitted    = [n \in Negotiations |-> FALSE]
    /\ network          = {}
    /\ sentLogical      = {}
    /\ processedLogical = {}
    /\ badInjected      = FALSE

IStart(n) ==
    /\ iState[n] = I_CREATED
    /\ Key(n, PROPOSE) \notin sentLogical
    /\ iState' = [iState EXCEPT ![n] = I_WAIT_RESPONSE]
    /\ network' = network \cup HonestCopies(n, PROPOSE)
    /\ sentLogical' = sentLogical \cup {Key(n, PROPOSE)}
    /\ UNCHANGED <<
        rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        processedLogical, badInjected
       >>

RReceivePropose(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = PROPOSE
    /\ m.authenticated
    /\ KeyOf(m) \notin processedLogical
    /\ rState[n] = R_IDLE
    /\ rState' = [rState EXCEPT ![n] = R_EVALUATING]
    /\ processedLogical' = processedLogical \cup {KeyOf(m)}
    /\ network' = network \ {m}
    /\ UNCHANGED <<
        iState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, badInjected
       >>

RMakeOffer(n, u) ==
    /\ rState[n] = R_EVALUATING
    /\ ledgerState[n] = L_NONE
    /\ heldBy[u] = NoOwner
    /\ ~successDecided[n]
    /\ ~abortDecided[n]
    /\ Key(n, OFFER) \notin sentLogical
    /\ rState'      = [rState EXCEPT ![n] = R_RESERVED]
    /\ ledgerState' = [ledgerState EXCEPT ![n] = L_TENTATIVE]
    /\ reservation' = [reservation EXCEPT ![n] = u]
    /\ heldBy'      = [heldBy EXCEPT ![u] = n]
    /\ network'     = network \cup HonestCopies(n, OFFER)
    /\ sentLogical' = sentLogical \cup {Key(n, OFFER)}
    /\ UNCHANGED <<
        iState, commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
       processedLogical, badInjected
       >>

\* 仅供负向对照：故意忽略 heldBy[u] = NoOwner，使后到协商覆盖占用者。
RMakeOfferUnsafe(n, u) ==
    /\ EnableUnsafeAllocation
    /\ rState[n] = R_EVALUATING
    /\ ledgerState[n] = L_NONE
    /\ ~successDecided[n]
    /\ ~abortDecided[n]
    /\ Key(n, OFFER) \notin sentLogical
    /\ rState'      = [rState EXCEPT ![n] = R_RESERVED]
    /\ ledgerState' = [ledgerState EXCEPT ![n] = L_TENTATIVE]
    /\ reservation' = [reservation EXCEPT ![n] = u]
    /\ heldBy'      = [heldBy EXCEPT ![u] = n]
    /\ network'     = network \cup HonestCopies(n, OFFER)
    /\ sentLogical' = sentLogical \cup {Key(n, OFFER)}
    /\ UNCHANGED <<
        iState, commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        processedLogical, badInjected
       >>

RAbortNoResource(n) ==
    /\ rState[n] = R_EVALUATING
    /\ \A u \in ResourceUnits : heldBy[u] # NoOwner
    /\ ~successDecided[n]
    /\ ~abortDecided[n]
    /\ Key(n, ABORT_DEC) \notin sentLogical
    /\ rState'       = [rState EXCEPT ![n] = R_ABORTED]
    /\ abortDecided' = [abortDecided EXCEPT ![n] = TRUE]
    /\ network'      = network \cup HonestCopies(n, ABORT_DEC)
    /\ sentLogical'  = sentLogical \cup {Key(n, ABORT_DEC)}
    /\ UNCHANGED <<
        iState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, certificate, certificateKnown,
        commitCount, everCommitted, processedLogical, badInjected
       >>

IReceiveOffer(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = OFFER
    /\ m.authenticated
    /\ KeyOf(m) \notin processedLogical
    /\ iState[n] = I_WAIT_RESPONSE
    /\ iState' = [iState EXCEPT ![n] = I_OFFERED]
    /\ processedLogical' = processedLogical \cup {KeyOf(m)}
    /\ network' = network \ {m}
    /\ UNCHANGED <<
        rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, badInjected
       >>

ICommit(n) ==
    /\ iState[n] = I_OFFERED
    /\ ~commitPersisted[n]
    /\ Key(n, COMMIT) \notin sentLogical
    /\ iState'          = [iState EXCEPT ![n] = I_COMMITTING]
    /\ commitPersisted' = [commitPersisted EXCEPT ![n] = TRUE]
    /\ network'         = network \cup HonestCopies(n, COMMIT)
    /\ sentLogical'     = sentLogical \cup {Key(n, COMMIT)}
    /\ UNCHANGED <<
        rState, ledgerState, reservation, heldBy,
        successDecided, abortDecided, certificate, certificateKnown,
        commitCount, everCommitted, processedLogical, badInjected
       >>

IAbort(n) ==
    /\ iState[n] \in {I_WAIT_RESPONSE, I_OFFERED}
    /\ ~commitPersisted[n]
    /\ Key(n, ABORT_REQ) \notin sentLogical
    /\ iState'      = [iState EXCEPT ![n] = I_WAIT_TERMINAL]
    /\ network'     = network \cup HonestCopies(n, ABORT_REQ)
    /\ sentLogical' = sentLogical \cup {Key(n, ABORT_REQ)}
    /\ UNCHANGED <<
        rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        processedLogical, badInjected
       >>

RReceiveCommit(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = COMMIT
    /\ m.authenticated
    /\ KeyOf(m) \notin processedLogical
    /\ rState[n] = R_RESERVED
    /\ ledgerState[n] = L_TENTATIVE
    /\ ~successDecided[n]
    /\ ~abortDecided[n]
    /\ commitCount[n] = 0
    /\ Key(n, ACK) \notin sentLogical
    /\ rState'          = [rState EXCEPT ![n] = R_CONFIRMED]
    /\ ledgerState'     = [ledgerState EXCEPT ![n] = L_COMMITTED]
    /\ successDecided'  = [successDecided EXCEPT ![n] = TRUE]
    /\ certificate'     = [certificate EXCEPT ![n] = TRUE]
    /\ commitCount'     = [commitCount EXCEPT ![n] = @ + 1]
    /\ everCommitted'   = [everCommitted EXCEPT ![n] = TRUE]
    /\ processedLogical' = processedLogical \cup {KeyOf(m)}
    /\ network'         = (network \ {m}) \cup HonestCopies(n, ACK)
    /\ sentLogical'     = sentLogical \cup {Key(n, ACK)}
    /\ UNCHANGED <<
        iState, reservation, heldBy, commitPersisted,
        abortDecided, certificateKnown, badInjected
       >>

RReceiveAbortRequest(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = ABORT_REQ
    /\ m.authenticated
    /\ KeyOf(m) \notin processedLogical
    /\ rState[n] \in {R_EVALUATING, R_RESERVED}
    /\ ~successDecided[n]
    /\ ~abortDecided[n]
    /\ commitCount[n] = 0
    /\ Key(n, ABORT_DEC) \notin sentLogical
    /\ rState'       = [rState EXCEPT ![n] = R_ABORTED]
    /\ ledgerState'  = [ledgerState EXCEPT
                            ![n] = IF @ = L_TENTATIVE THEN L_RELEASED ELSE @]
    /\ heldBy'       = IF ledgerState[n] = L_TENTATIVE
                       THEN [heldBy EXCEPT ![reservation[n]] = NoOwner]
                       ELSE heldBy
    /\ abortDecided' = [abortDecided EXCEPT ![n] = TRUE]
    /\ processedLogical' = processedLogical \cup {KeyOf(m)}
    /\ network'      = (network \ {m}) \cup HonestCopies(n, ABORT_DEC)
    /\ sentLogical'  = sentLogical \cup {Key(n, ABORT_DEC)}
    /\ UNCHANGED <<
        iState, reservation, commitPersisted, successDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        badInjected
       >>

RTimeoutAbort(n) ==
    /\ rState[n] \in {R_EVALUATING, R_RESERVED}
    /\ ~successDecided[n]
    /\ ~abortDecided[n]
    /\ commitCount[n] = 0
    /\ Key(n, ABORT_DEC) \notin sentLogical
    /\ rState'       = [rState EXCEPT ![n] = R_ABORTED]
    /\ ledgerState'  = [ledgerState EXCEPT
                            ![n] = IF @ = L_TENTATIVE THEN L_RELEASED ELSE @]
    /\ heldBy'       = IF ledgerState[n] = L_TENTATIVE
                       THEN [heldBy EXCEPT ![reservation[n]] = NoOwner]
                       ELSE heldBy
    /\ abortDecided' = [abortDecided EXCEPT ![n] = TRUE]
    /\ network'      = network \cup HonestCopies(n, ABORT_DEC)
    /\ sentLogical'  = sentLogical \cup {Key(n, ABORT_DEC)}
    /\ UNCHANGED <<
        iState, reservation, commitPersisted, successDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        processedLogical, badInjected
       >>

IReceiveAck(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = ACK
    /\ m.authenticated
    /\ KeyOf(m) \notin processedLogical
    /\ iState[n] = I_COMMITTING
    /\ certificate[n]
    /\ successDecided[n]
    /\ iState' = [iState EXCEPT ![n] = I_CONFIRMED]
    /\ certificateKnown' = [certificateKnown EXCEPT ![n] = TRUE]
    /\ processedLogical' = processedLogical \cup {KeyOf(m)}
    /\ network' = network \ {m}
    /\ UNCHANGED <<
        rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, commitCount, everCommitted, sentLogical, badInjected
       >>

IReceiveAbortDecision(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = ABORT_DEC
    /\ m.authenticated
    /\ KeyOf(m) \notin processedLogical
    /\ iState[n] \in {I_WAIT_RESPONSE, I_OFFERED, I_WAIT_TERMINAL}
    /\ ~commitPersisted[n]
    /\ abortDecided[n]
    /\ iState' = [iState EXCEPT ![n] = I_ABORTED]
    /\ processedLogical' = processedLogical \cup {KeyOf(m)}
    /\ network' = network \ {m}
    /\ UNCHANGED <<
        rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, badInjected
       >>

RReplayOffer(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = PROPOSE
    /\ m.authenticated
    /\ KeyOf(m) \in processedLogical
    /\ rState[n] = R_RESERVED
    /\ network' = (network \ {m}) \cup HonestCopies(n, OFFER)
    /\ UNCHANGED <<
        iState, rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, processedLogical, badInjected
       >>

RReplayAck(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = COMMIT
    /\ m.authenticated
    /\ KeyOf(m) \in processedLogical
    /\ rState[n] = R_CONFIRMED
    /\ successDecided[n]
    /\ certificate[n]
    /\ network' = (network \ {m}) \cup HonestCopies(n, ACK)
    /\ UNCHANGED <<
        iState, rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, processedLogical, badInjected
       >>

RReplayAbortDecision(m) ==
    LET n == m.negotiation IN
    /\ m \in network
    /\ m.kind = ABORT_REQ
    /\ m.authenticated
    /\ KeyOf(m) \in processedLogical
    /\ rState[n] = R_ABORTED
    /\ abortDecided[n]
    /\ network' = (network \ {m}) \cup HonestCopies(n, ABORT_DEC)
    /\ UNCHANGED <<
        iState, rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, processedLogical, badInjected
       >>

Discard(m) ==
    /\ m \in network
    /\ network' = network \ {m}
    /\ UNCHANGED <<
        iState, rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, processedLogical, badInjected
       >>

InjectOneUnauthenticated(n, k, c) ==
    LET bad == BadMessage(n, k, c) IN
    /\ EnableBadInjection
    /\ ~badInjected
    /\ bad \notin network
    /\ network' = network \cup {bad}
    /\ badInjected' = TRUE
    /\ UNCHANGED <<
        iState, rState, ledgerState, reservation, heldBy,
        commitPersisted, successDecided, abortDecided,
        certificate, certificateKnown, commitCount, everCommitted,
        sentLogical, processedLogical
       >>

Next ==
    \/ \E n \in Negotiations : IStart(n)
    \/ \E m \in network : RReceivePropose(m)
    \/ \E n \in Negotiations, u \in ResourceUnits : RMakeOffer(n, u)
    \/ \E n \in Negotiations, u \in ResourceUnits : RMakeOfferUnsafe(n, u)
    \/ \E n \in Negotiations : RAbortNoResource(n)
    \/ \E m \in network : IReceiveOffer(m)
    \/ \E n \in Negotiations : ICommit(n)
    \/ \E n \in Negotiations : IAbort(n)
    \/ \E m \in network : RReceiveCommit(m)
    \/ \E m \in network : RReceiveAbortRequest(m)
    \/ \E n \in Negotiations : RTimeoutAbort(n)
    \/ \E m \in network : IReceiveAck(m)
    \/ \E m \in network : IReceiveAbortDecision(m)
    \/ \E m \in network : RReplayOffer(m)
    \/ \E m \in network : RReplayAck(m)
    \/ \E m \in network : RReplayAbortDecision(m)
    \/ \E m \in network : Discard(m)
    \/ \E n \in Negotiations, k \in MessageKinds, c \in Copies :
           InjectOneUnauthenticated(n, k, c)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ iState           \in [Negotiations -> IStates]
    /\ rState           \in [Negotiations -> RStates]
    /\ ledgerState      \in [Negotiations -> LedgerStates]
    /\ reservation      \in [Negotiations -> ResourceUnits \cup {NoResource}]
    /\ heldBy           \in [ResourceUnits -> Negotiations \cup {NoOwner}]
    /\ commitPersisted  \in [Negotiations -> BOOLEAN]
    /\ successDecided   \in [Negotiations -> BOOLEAN]
    /\ abortDecided     \in [Negotiations -> BOOLEAN]
    /\ certificate      \in [Negotiations -> BOOLEAN]
    /\ certificateKnown \in [Negotiations -> BOOLEAN]
    /\ commitCount      \in [Negotiations -> 0..1]
    /\ everCommitted    \in [Negotiations -> BOOLEAN]
    /\ network          \subseteq Message
    /\ sentLogical      \subseteq LogicalKey
    /\ processedLogical \subseteq LogicalKey
    /\ badInjected      \in BOOLEAN

NoOverselling ==
    \A n1, n2 \in Negotiations :
        (n1 # n2 /\ Active(n1) /\ Active(n2))
        => reservation[n1] # reservation[n2]

OwnershipConsistent ==
    /\ \A n \in Negotiations :
           Active(n)
           => /\ reservation[n] \in ResourceUnits
              /\ heldBy[reservation[n]] = n
    /\ \A u \in ResourceUnits :
           heldBy[u] # NoOwner
           => /\ heldBy[u] \in Negotiations
              /\ Active(heldBy[u])
              /\ reservation[heldBy[u]] = u

OfferBackedByReservation ==
    \A n \in Negotiations :
        rState[n] = R_RESERVED
        => /\ ledgerState[n] = L_TENTATIVE
           /\ reservation[n] \in ResourceUnits
           /\ heldBy[reservation[n]] = n

CommitBackedByCertificate ==
    \A n \in Negotiations :
        rState[n] = R_CONFIRMED
        => /\ ledgerState[n] = L_COMMITTED
           /\ successDecided[n]
           /\ ~abortDecided[n]
           /\ certificate[n]
           /\ commitCount[n] = 1
           /\ everCommitted[n]

FailureHasNoCommittedResource ==
    \A n \in Negotiations :
        abortDecided[n]
        => /\ ~successDecided[n]
           /\ ledgerState[n] \in {L_NONE, L_RELEASED}
           /\ commitCount[n] = 0

UniqueTerminalDecision ==
    \A n \in Negotiations : ~(successDecided[n] /\ abortDecided[n])

CommitIsIrreversible ==
    \A n \in Negotiations :
        everCommitted[n]
        => /\ ledgerState[n] = L_COMMITTED
           /\ rState[n] = R_CONFIRMED
           /\ successDecided[n]
           /\ ~abortDecided[n]

InitiatorNeverAcceptsFailureAfterCommit ==
    \A n \in Negotiations :
        commitPersisted[n] => iState[n] # I_ABORTED

LocalTerminalConsistency ==
    \A n \in Negotiations :
        /\ (iState[n] = I_CONFIRMED => rState[n] = R_CONFIRMED)
        /\ (iState[n] = I_ABORTED => rState[n] = R_ABORTED)

CertificateKnowledgeIsSound ==
    \A n \in Negotiations :
        certificateKnown[n]
        => /\ certificate[n]
           /\ successDecided[n]
           /\ iState[n] = I_CONFIRMED

\* 目标性质（当前模型的诊断项）：一旦发起方持久化 COMMIT，响应方不能再失败裁决。
\* 该性质需要时钟、租约和最晚接收守卫；当前无时钟模型预期会给出反例。
NoAbortAfterPersistedCommit ==
    \A n \in Negotiations : commitPersisted[n] => ~abortDecided[n]

=============================================================================
