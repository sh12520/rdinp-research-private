------------------------ MODULE RDINP_AbsoluteTimer ------------------------
EXTENDS Naturals, Integers, FiniteSets, TLC

CONSTANTS
    B, R, S,
    JSend, JRecv, JGuard,
    DropCount,
    EnableUnsafeOmitLocalBound,
    EnableUnsafeDuplicateResponse,
    EnableUnsafeOpenGuard

ASSUME /\ B \in Nat
       /\ R \in Nat \ {0}
       /\ S \in Nat \ {0}
       /\ JSend \in Nat
       /\ JRecv \in Nat
       /\ JGuard \in Nat
       /\ DropCount \in 0..(B + 1)
       /\ EnableUnsafeOmitLocalBound \in BOOLEAN
       /\ EnableUnsafeDuplicateResponse \in BOOLEAN
       /\ EnableUnsafeOpenGuard \in BOOLEAN

AttemptIndexes == 0..B
CertifiedGuard == B * R + JSend + S + JRecv
GuardTarget == IF EnableUnsafeOmitLocalBound THEN B * R + S ELSE CertifiedGuard
CertifiedDeadline == CertifiedGuard + JGuard

ACTIVE == "ACTIVE"
ACCEPTED == "RESPONSE_ACCEPTED"
REJECTED == "ASSUMPTION_BOUND_EXCEEDED"
TerminalStates == {ACTIVE, ACCEPTED, REJECTED}

VARIABLES
    now,
    released,
    pendingSends,
    attempts,
    dropped,
    responseArriveAt,
    responseAttempt,
    responseAtSocket,
    pendingReceiveDue,
    responseDispatched,
    resourceApplied,
    guardDue,
    terminal,
    acceptCount,
    lateSend,
    lastAction

vars == <<
    now, released, pendingSends, attempts, dropped,
    responseArriveAt, responseAttempt, responseAtSocket,
    pendingReceiveDue, responseDispatched, resourceApplied,
    guardDue, terminal, acceptCount, lateSend, lastAction
>>

UnreleasedDue == \E i \in AttemptIndexes : i \notin released /\ now = i * R
SendReady == \E item \in pendingSends : item.due <= now
NetworkReady == responseArriveAt # -1 /\ responseArriveAt <= now
ReceiveReady == pendingReceiveDue # -1 /\ pendingReceiveDue <= now
GuardReady == guardDue <= now

Init ==
    /\ now = 0
    /\ released = {}
    /\ pendingSends = {}
    /\ attempts = 0
    /\ dropped = 0
    /\ responseArriveAt = -1
    /\ responseAttempt = -1
    /\ responseAtSocket = FALSE
    /\ pendingReceiveDue = -1
    /\ responseDispatched = FALSE
    /\ resourceApplied = FALSE
    /\ guardDue \in GuardTarget..(GuardTarget + JGuard)
    /\ terminal = ACTIVE
    /\ acceptCount = 0
    /\ lateSend = FALSE
    /\ lastAction = "TIMER_ARMED"

ReleaseSend(i, jitter) ==
    /\ terminal = ACTIVE
    /\ i \in AttemptIndexes
    /\ i \notin released
    /\ now = i * R
    /\ jitter \in 0..JSend
    /\ released' = released \cup {i}
    /\ pendingSends' = pendingSends \cup {[idx |-> i, due |-> now + jitter]}
    /\ lastAction' = "TIMER_ARMED"
    /\ UNCHANGED <<
        now, attempts, dropped, responseArriveAt, responseAttempt,
        responseAtSocket, pendingReceiveDue, responseDispatched,
        resourceApplied, guardDue, terminal, acceptCount, lateSend
       >>

SendDispatch(item, networkDelay) ==
    /\ terminal = ACTIVE
    /\ item \in pendingSends
    /\ item.due <= now
    /\ networkDelay \in 1..S
    /\ pendingSends' = pendingSends \ {item}
    /\ attempts' = attempts + 1
    /\ lateSend' = lateSend \/ (now > CertifiedGuard)
    /\ IF item.idx < DropCount
          THEN /\ dropped' = dropped + 1
               /\ responseArriveAt' = responseArriveAt
               /\ responseAttempt' = responseAttempt
               /\ resourceApplied' = resourceApplied
          ELSE /\ dropped' = dropped
               /\ resourceApplied' = TRUE
               /\ IF responseArriveAt = -1 /\ ~responseAtSocket /\ ~responseDispatched
                     THEN /\ responseArriveAt' = now + networkDelay
                          /\ responseAttempt' = item.idx
                     ELSE /\ responseArriveAt' = responseArriveAt
                          /\ responseAttempt' = responseAttempt
    /\ lastAction' = IF item.idx = 0 THEN "INITIAL_SEND" ELSE "RETRY"
    /\ UNCHANGED <<
        now, released, responseAtSocket, pendingReceiveDue,
        responseDispatched, guardDue, terminal, acceptCount
       >>

NetworkDelivery(recvJitter) ==
    /\ terminal = ACTIVE
    /\ responseArriveAt # -1
    /\ responseArriveAt <= now
    /\ recvJitter \in 0..JRecv
    /\ responseArriveAt' = -1
    /\ responseAtSocket' = TRUE
    /\ pendingReceiveDue' = now + recvJitter
    /\ lastAction' = IF attempts > responseAttempt + 1 THEN "LATE_RESPONSE" ELSE "RESPONSE_ARRIVED"
    /\ UNCHANGED <<
        now, released, pendingSends, attempts, dropped, responseAttempt,
        responseDispatched, resourceApplied, guardDue, terminal,
        acceptCount, lateSend
       >>

ReceiveDispatch ==
    /\ terminal = ACTIVE
    /\ responseAtSocket
    /\ pendingReceiveDue # -1
    /\ pendingReceiveDue <= now
    /\ IF EnableUnsafeOpenGuard THEN now < GuardTarget ELSE now <= GuardTarget
    /\ responseAtSocket' = FALSE
    /\ pendingReceiveDue' = -1
    /\ responseDispatched' = TRUE
    /\ terminal' = ACCEPTED
    /\ acceptCount' = acceptCount + 1
    /\ lastAction' = "STOP"
    /\ UNCHANGED <<
        now, released, pendingSends, attempts, dropped,
        responseArriveAt, responseAttempt, resourceApplied,
        guardDue, lateSend
       >>

GuardDispatch ==
    /\ terminal = ACTIVE
    /\ guardDue <= now
    /\ EnableUnsafeOpenGuard \/ (~ReceiveReady /\ ~NetworkReady)
    /\ terminal' = REJECTED
    /\ lastAction' = "TIMEOUT_STOP"
    /\ UNCHANGED <<
        now, released, pendingSends, attempts, dropped,
        responseArriveAt, responseAttempt, responseAtSocket,
        pendingReceiveDue, responseDispatched, resourceApplied,
        guardDue, acceptCount, lateSend
       >>

UnsafeDuplicateResponse ==
    /\ EnableUnsafeDuplicateResponse
    /\ terminal = ACCEPTED
    /\ responseDispatched
    /\ acceptCount = 1
    /\ acceptCount' = 2
    /\ lastAction' = "DUPLICATE_ACCEPT"
    /\ UNCHANGED <<
        now, released, pendingSends, attempts, dropped,
        responseArriveAt, responseAttempt, responseAtSocket,
        pendingReceiveDue, responseDispatched, resourceApplied,
        guardDue, terminal, lateSend
       >>

Tick ==
    /\ terminal = ACTIVE
    /\ now < CertifiedDeadline
    /\ ~UnreleasedDue
    /\ ~SendReady
    /\ ~NetworkReady
    /\ ~ReceiveReady
    /\ ~GuardReady
    /\ now' = now + 1
    /\ lastAction' = "TICK"
    /\ UNCHANGED <<
        released, pendingSends, attempts, dropped,
        responseArriveAt, responseAttempt, responseAtSocket,
        pendingReceiveDue, responseDispatched, resourceApplied,
        guardDue, terminal, acceptCount, lateSend
       >>

Next ==
    \/ \E i \in AttemptIndexes, jitter \in 0..JSend : ReleaseSend(i, jitter)
    \/ \E item \in pendingSends, networkDelay \in 1..S : SendDispatch(item, networkDelay)
    \/ \E recvJitter \in 0..JRecv : NetworkDelivery(recvJitter)
    \/ ReceiveDispatch
    \/ GuardDispatch
    \/ UnsafeDuplicateResponse
    \/ Tick

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

TypeOK ==
    /\ now \in 0..CertifiedDeadline
    /\ released \subseteq AttemptIndexes
    /\ \A item \in pendingSends : /\ item.idx \in AttemptIndexes
                                    /\ item.due \in 0..CertifiedDeadline
    /\ attempts \in 0..(B + 1)
    /\ dropped \in 0..(B + 1)
    /\ responseArriveAt \in {-1} \cup 0..CertifiedDeadline
    /\ responseAttempt \in {-1} \cup AttemptIndexes
    /\ responseAtSocket \in BOOLEAN
    /\ pendingReceiveDue \in {-1} \cup 0..CertifiedDeadline
    /\ responseDispatched \in BOOLEAN
    /\ resourceApplied \in BOOLEAN
    /\ guardDue \in GuardTarget..(GuardTarget + JGuard)
    /\ terminal \in TerminalStates
    /\ acceptCount \in 0..2
    /\ lateSend \in BOOLEAN

Agreement == terminal = ACCEPTED => resourceApplied
NoFalseCompletion == terminal = ACCEPTED => responseDispatched
AtMostBPlusOneAttempts == attempts <= B + 1
AtMostOneAcceptance == acceptCount <= 1
NoSendAfterCertifiedGuard == ~lateSend
NoPrematureBreachReject == terminal = REJECTED /\ DropCount = B + 1 => attempts = B + 1
ClosedBoundaryAccepted ==
    ~(terminal = REJECTED /\ responseAtSocket /\ pendingReceiveDue = GuardTarget /\ DropCount <= B)
BoundedTermination ==
    now = CertifiedDeadline /\ terminal = ACTIVE => (GuardReady \/ ReceiveReady \/ NetworkReady)
EventuallyStops == <> (terminal # ACTIVE)

=============================================================================
