--------------------------- MODULE RDINP_DBC2PC ---------------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS
    Participants,
    Replicas,
    Available,
    Quorum,
    RecoveryBound,
    AllPrepared,
    EnableUnsafeCarryForward,
    EnableUnsafeCommitWithoutAllPrepared,
    EnableUnsafeLocalTimeoutAbort,
    EnableUnsafeStaleAccept

ASSUME /\ Participants # {}
       /\ Cardinality(Replicas) = 3
       /\ Available \subseteq Replicas
       /\ Available # {}
       /\ Quorum = 2
       /\ RecoveryBound = 5
       /\ AllPrepared \in BOOLEAN
       /\ EnableUnsafeCarryForward \in BOOLEAN
       /\ EnableUnsafeCommitWithoutAllPrepared \in BOOLEAN
       /\ EnableUnsafeLocalTimeoutAbort \in BOOLEAN
       /\ EnableUnsafeStaleAccept \in BOOLEAN

NONE == "NONE"
COMMIT == "COMMIT"
ABORT == "ABORT"
Decisions == {COMMIT, ABORT}
Values == Decisions \cup {NONE}

P_PREPARED == "PREPARED"
P_NO == "NO"
P_COMMITTED == "COMMITTED"
P_ABORTED == "ABORTED"
ParticipantStates == {P_PREPARED, P_NO, P_COMMITTED, P_ABORTED}
TerminalStates == {P_COMMITTED, P_ABORTED}

PH_BEFORE == "BEFORE_CUTOFF"
PH_PROMISE == "RECOVERY_PROMISE"
PH_CHOOSE == "RECOVERY_CHOOSE"
PH_ACCEPT == "RECOVERY_ACCEPT"
PH_LEARN == "RECOVERY_LEARN"
PH_APPLY == "RECOVERY_APPLY"
PH_DONE == "DONE"
Phases == {PH_BEFORE, PH_PROMISE, PH_CHOOSE, PH_ACCEPT, PH_LEARN, PH_APPLY, PH_DONE}

NoParticipant == CHOOSE p \in Participants : TRUE

VARIABLES
    participantState,
    promised,
    acceptedBallot,
    acceptedValue,
    learned,
    oldPromises,
    oldAccepted,
    proposal1,
    proposal2,
    chosen,
    chosenEvidence,
    cutoff,
    recoveryPhase,
    recoveryTick,
    carryForwardViolation,
    unilateralAbortOccurred,
    staleAcceptOccurred

vars == <<
    participantState, promised, acceptedBallot, acceptedValue, learned,
    oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
    cutoff, recoveryPhase, recoveryTick, carryForwardViolation,
    unilateralAbortOccurred, staleAcceptOccurred
>>

AllVotesPrepared == \A p \in Participants : participantState[p] # P_NO

Init ==
    /\ participantState = [p \in Participants |->
           IF AllPrepared \/ p # NoParticipant THEN P_PREPARED ELSE P_NO]
    /\ promised = [r \in Replicas |-> 0]
    /\ acceptedBallot = [r \in Replicas |-> 0]
    /\ acceptedValue = [r \in Replicas |-> NONE]
    /\ learned = [r \in Replicas |-> NONE]
    /\ oldPromises = {}
    /\ oldAccepted = {}
    /\ proposal1 = NONE
    /\ proposal2 = NONE
    /\ chosen = {}
    /\ chosenEvidence = [v \in Decisions |-> {}]
    /\ cutoff = FALSE
    /\ recoveryPhase = PH_BEFORE
    /\ recoveryTick = 0
    /\ carryForwardViolation = FALSE
    /\ unilateralAbortOccurred = FALSE
    /\ staleAcceptOccurred = FALSE

FreshValueAllowed(v) ==
    \/ /\ v = COMMIT
       /\ ~cutoff
       /\ (AllVotesPrepared \/ EnableUnsafeCommitWithoutAllPrepared)
    \/ /\ v = ABORT
       /\ (~AllVotesPrepared \/ cutoff)

OldPromise(r) ==
    /\ ~cutoff
    /\ r \in Available \ oldPromises
    /\ promised[r] <= 1
    /\ promised' = [promised EXCEPT ![r] = 1]
    /\ oldPromises' = oldPromises \cup {r}
    /\ UNCHANGED <<
         participantState, acceptedBallot, acceptedValue, learned,
         oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         cutoff, recoveryPhase, recoveryTick, carryForwardViolation,
         unilateralAbortOccurred, staleAcceptOccurred
       >>

OldChoose(v) ==
    /\ ~cutoff
    /\ proposal1 = NONE
    /\ Cardinality(oldPromises) >= Quorum
    /\ v \in Decisions
    /\ FreshValueAllowed(v)
    /\ proposal1' = v
    /\ UNCHANGED <<
         participantState, promised, acceptedBallot, acceptedValue, learned,
         oldPromises, oldAccepted, proposal2, chosen, chosenEvidence,
         cutoff, recoveryPhase, recoveryTick, carryForwardViolation,
         unilateralAbortOccurred, staleAcceptOccurred
       >>

OldAccept(r) ==
    /\ ~cutoff
    /\ proposal1 \in Decisions
    /\ r \in Available \ oldAccepted
    /\ promised[r] <= 1
    /\ LET newAccepted == oldAccepted \cup {r} IN
       /\ promised' = [promised EXCEPT ![r] = 1]
       /\ acceptedBallot' = [acceptedBallot EXCEPT ![r] = 1]
       /\ acceptedValue' = [acceptedValue EXCEPT ![r] = proposal1]
       /\ oldAccepted' = newAccepted
       /\ IF Cardinality(newAccepted) >= Quorum
             THEN /\ chosen' = chosen \cup {proposal1}
                  /\ chosenEvidence' = [chosenEvidence EXCEPT ![proposal1] = newAccepted]
             ELSE /\ UNCHANGED <<chosen, chosenEvidence>>
    /\ UNCHANGED <<
         participantState, learned, oldPromises, proposal1, proposal2,
         cutoff, recoveryPhase, recoveryTick, carryForwardViolation,
         unilateralAbortOccurred, staleAcceptOccurred
       >>

OldLearn(r) ==
    /\ proposal1 \in chosen
    /\ r \in Available
    /\ learned[r] = NONE
    /\ learned' = [learned EXCEPT ![r] = proposal1]
    /\ UNCHANGED <<
         participantState, promised, acceptedBallot, acceptedValue,
         oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         cutoff, recoveryPhase, recoveryTick, carryForwardViolation,
         unilateralAbortOccurred, staleAcceptOccurred
       >>

Cutoff ==
    /\ ~cutoff
    /\ cutoff' = TRUE
    /\ recoveryPhase' = PH_PROMISE
    /\ recoveryTick' = 0
    /\ UNCHANGED <<
         participantState, promised, acceptedBallot, acceptedValue, learned,
         oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         carryForwardViolation, unilateralAbortOccurred, staleAcceptOccurred
       >>

RecoveryPromise ==
    /\ recoveryPhase = PH_PROMISE
    /\ Cardinality(Available) >= Quorum
    /\ promised' = [r \in Replicas |-> IF r \in Available THEN 2 ELSE promised[r]]
    /\ recoveryPhase' = PH_CHOOSE
    /\ recoveryTick' = 1
    /\ UNCHANGED <<
         participantState, acceptedBallot, acceptedValue, learned,
         oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         cutoff, carryForwardViolation, unilateralAbortOccurred, staleAcceptOccurred
       >>

VisibleAcceptedValues == ({acceptedValue[r] : r \in Available}) \ {NONE}

RecoveryChoose ==
    /\ recoveryPhase = PH_CHOOSE
    /\ LET visible == VisibleAcceptedValues IN
       LET required == IF visible # {} THEN CHOOSE v \in visible : TRUE ELSE ABORT IN
       LET selected == IF EnableUnsafeCarryForward /\ visible # {} /\ COMMIT \in visible
                          THEN ABORT
                          ELSE required IN
       /\ proposal2' = selected
       /\ carryForwardViolation' =
             IF EnableUnsafeCarryForward /\ visible # {} /\ COMMIT \in visible
                THEN TRUE
                ELSE carryForwardViolation
    /\ recoveryPhase' = PH_ACCEPT
    /\ recoveryTick' = 2
    /\ UNCHANGED <<
         participantState, promised, acceptedBallot, acceptedValue, learned,
         oldPromises, oldAccepted, proposal1, chosen, chosenEvidence,
         cutoff, unilateralAbortOccurred, staleAcceptOccurred
       >>

RecoveryAccept ==
    /\ recoveryPhase = PH_ACCEPT
    /\ proposal2 \in Decisions
    /\ acceptedBallot' = [r \in Replicas |-> IF r \in Available THEN 2 ELSE acceptedBallot[r]]
    /\ acceptedValue' = [r \in Replicas |-> IF r \in Available THEN proposal2 ELSE acceptedValue[r]]
    /\ chosen' = chosen \cup {proposal2}
    /\ chosenEvidence' = [chosenEvidence EXCEPT ![proposal2] = Available]
    /\ recoveryPhase' = PH_LEARN
    /\ recoveryTick' = 3
    /\ UNCHANGED <<
         participantState, promised, learned, oldPromises, oldAccepted,
         proposal1, proposal2, cutoff, carryForwardViolation,
         unilateralAbortOccurred, staleAcceptOccurred
       >>

RecoveryLearn ==
    /\ recoveryPhase = PH_LEARN
    /\ proposal2 \in chosen
    /\ learned' = [r \in Replicas |-> IF r \in Available THEN proposal2 ELSE learned[r]]
    /\ recoveryPhase' = PH_APPLY
    /\ recoveryTick' = 4
    /\ UNCHANGED <<
         participantState, promised, acceptedBallot, acceptedValue,
         oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         cutoff, carryForwardViolation, unilateralAbortOccurred, staleAcceptOccurred
       >>

RecoveryApply ==
    /\ recoveryPhase = PH_APPLY
    /\ proposal2 \in Decisions
    /\ participantState' = [p \in Participants |->
           IF participantState[p] \in TerminalStates
              THEN participantState[p]
              ELSE IF proposal2 = COMMIT THEN P_COMMITTED ELSE P_ABORTED]
    /\ recoveryPhase' = PH_DONE
    /\ recoveryTick' = 5
    /\ UNCHANGED <<
         promised, acceptedBallot, acceptedValue, learned,
         oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         cutoff, carryForwardViolation, unilateralAbortOccurred, staleAcceptOccurred
       >>

UnsafeLocalTimeoutAbort(p) ==
    /\ EnableUnsafeLocalTimeoutAbort
    /\ cutoff
    /\ participantState[p] = P_PREPARED
    /\ participantState' = [participantState EXCEPT ![p] = P_ABORTED]
    /\ unilateralAbortOccurred' = TRUE
    /\ UNCHANGED <<
         promised, acceptedBallot, acceptedValue, learned,
         oldPromises, oldAccepted, proposal1, proposal2, chosen, chosenEvidence,
         cutoff, recoveryPhase, recoveryTick, carryForwardViolation, staleAcceptOccurred
       >>

UnsafeStaleAccept(r) ==
    /\ EnableUnsafeStaleAccept
    /\ cutoff
    /\ promised[r] = 2
    /\ proposal1 \in Decisions
    /\ ~staleAcceptOccurred
    /\ acceptedBallot' = [acceptedBallot EXCEPT ![r] = 1]
    /\ acceptedValue' = [acceptedValue EXCEPT ![r] = proposal1]
    /\ staleAcceptOccurred' = TRUE
    /\ UNCHANGED <<
         participantState, promised, learned, oldPromises, oldAccepted,
         proposal1, proposal2, chosen, chosenEvidence, cutoff,
         recoveryPhase, recoveryTick, carryForwardViolation, unilateralAbortOccurred
       >>

Next ==
    \/ \E r \in Replicas : OldPromise(r)
    \/ \E v \in Decisions : OldChoose(v)
    \/ \E r \in Replicas : OldAccept(r)
    \/ \E r \in Replicas : OldLearn(r)
    \/ Cutoff
    \/ RecoveryPromise
    \/ RecoveryChoose
    \/ RecoveryAccept
    \/ RecoveryLearn
    \/ RecoveryApply
    \/ \E p \in Participants : UnsafeLocalTimeoutAbort(p)
    \/ \E r \in Replicas : UnsafeStaleAccept(r)

Fairness ==
    /\ WF_vars(Cutoff)
    /\ WF_vars(RecoveryPromise)
    /\ WF_vars(RecoveryChoose)
    /\ WF_vars(RecoveryAccept)
    /\ WF_vars(RecoveryLearn)
    /\ WF_vars(RecoveryApply)

Spec == Init /\ [][Next]_vars /\ Fairness

TypeOK ==
    /\ participantState \in [Participants -> ParticipantStates]
    /\ promised \in [Replicas -> 0..2]
    /\ acceptedBallot \in [Replicas -> 0..2]
    /\ acceptedValue \in [Replicas -> Values]
    /\ learned \in [Replicas -> Values]
    /\ oldPromises \subseteq Replicas
    /\ oldAccepted \subseteq Replicas
    /\ proposal1 \in Values
    /\ proposal2 \in Values
    /\ chosen \subseteq Decisions
    /\ chosenEvidence \in [Decisions -> SUBSET Replicas]
    /\ cutoff \in BOOLEAN
    /\ recoveryPhase \in Phases
    /\ recoveryTick \in 0..RecoveryBound
    /\ carryForwardViolation \in BOOLEAN
    /\ unilateralAbortOccurred \in BOOLEAN
    /\ staleAcceptOccurred \in BOOLEAN

SingleDecision == Cardinality(chosen) <= 1

CommitValidity == COMMIT \in chosen => AllPrepared

ParticipantAgreement ==
    ~(\E p1, p2 \in Participants :
         participantState[p1] = P_COMMITTED /\ participantState[p2] = P_ABORTED)

QuorumEvidence ==
    \A v \in chosen : Cardinality(chosenEvidence[v]) >= Quorum

LearnOnlyChosen ==
    \A r \in Replicas : learned[r] # NONE => learned[r] \in chosen

CarryForward ==
    /\ ~carryForwardViolation
    /\ (proposal2 # NONE /\ VisibleAcceptedValues # {} =>
          proposal2 \in VisibleAcceptedValues)

NoUnilateralAbort == ~unilateralAbortOccurred

EpochFencing == ~staleAcceptOccurred

PhaseTickConsistent ==
    /\ (recoveryPhase \in {PH_BEFORE, PH_PROMISE} => recoveryTick = 0)
    /\ (recoveryPhase = PH_CHOOSE => recoveryTick = 1)
    /\ (recoveryPhase = PH_ACCEPT => recoveryTick = 2)
    /\ (recoveryPhase = PH_LEARN => recoveryTick = 3)
    /\ (recoveryPhase = PH_APPLY => recoveryTick = 4)
    /\ (recoveryPhase = PH_DONE => recoveryTick = 5)

AllParticipantsTerminal ==
    \A p \in Participants : participantState[p] \in TerminalStates

BoundedRecoveryCompletion ==
    recoveryPhase = PH_DONE => /\ recoveryTick <= RecoveryBound
                               /\ AllParticipantsTerminal

EventuallyTerminal == <>AllParticipantsTerminal

=============================================================================
