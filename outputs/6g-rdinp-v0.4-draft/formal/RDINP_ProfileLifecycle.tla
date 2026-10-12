---------------------- MODULE RDINP_ProfileLifecycle ----------------------
EXTENDS Naturals, FiniteSets, TLC

CONSTANTS
    Negs,
    Capacity,
    MaxVersion,
    MaxControlSeq,
    EnableUnsafeRepin,
    EnableUnsafeAdmissionAfterRevoke,
    EnableUnsafeRollback,
    EnableUnsafeDowngrade

ASSUME /\ Negs # {}
       /\ Capacity \in Nat \ {0}
       /\ MaxVersion \in Nat \ {0}
       /\ MaxControlSeq \in Nat \ {0}
       /\ EnableUnsafeRepin \in BOOLEAN
       /\ EnableUnsafeAdmissionAfterRevoke \in BOOLEAN
       /\ EnableUnsafeRollback \in BOOLEAN
       /\ EnableUnsafeDowngrade \in BOOLEAN

Versions == 1..MaxVersion

P_ABSENT     == "P_ABSENT"
P_ACTIVE     == "P_ACTIVE"
P_SUPERSEDED == "P_SUPERSEDED"
P_REVOKED    == "P_REVOKED"
ProfileStates == {P_ABSENT, P_ACTIVE, P_SUPERSEDED, P_REVOKED}

N_NONE      == "N_NONE"
N_RESERVED  == "N_RESERVED"
N_CONFIRMED == "N_CONFIRMED"
N_REJECTED  == "N_REJECTED"
N_RECOVERY  == "N_RECOVERY_REQUIRED"
NegotiationStates == {N_NONE, N_RESERVED, N_CONFIRMED, N_REJECTED, N_RECOVERY}

S_NEW_ONLY == "NEW_ADMISSIONS_ONLY"
S_NONCOMMITTED == "ALL_NON_COMMITTED"
S_EMERGENCY == "EMERGENCY_ALL"
RevokeScopes == {S_NEW_ONLY, S_NONCOMMITTED, S_EMERGENCY}

VARIABLES
    headVersion,
    lastControlSeq,
    admissionOpen,
    profileStatus,
    profileEligible,
    negState,
    pinnedVersion,
    pinnedDigest,
    commitPersisted,
    tentative,
    committed,
    driftSeen,
    pinChanged,
    admissionViolation,
    commitRolledBack,
    versionRegressed

vars == <<
    headVersion, lastControlSeq, admissionOpen,
    profileStatus, profileEligible,
    negState, pinnedVersion, pinnedDigest, commitPersisted,
    tentative, committed, driftSeen,
    pinChanged, admissionViolation, commitRolledBack, versionRegressed
>>

CountState(s) == Cardinality({n \in Negs : negState[n] = s})
CountCommitted == Cardinality({n \in Negs : commitPersisted[n]})

Init ==
    /\ headVersion = 0
    /\ lastControlSeq = 0
    /\ admissionOpen = FALSE
    /\ profileStatus = [v \in Versions |-> P_ABSENT]
    /\ profileEligible = [v \in Versions |-> FALSE]
    /\ negState = [n \in Negs |-> N_NONE]
    /\ pinnedVersion = [n \in Negs |-> 0]
    /\ pinnedDigest = [n \in Negs |-> 0]
    /\ commitPersisted = [n \in Negs |-> FALSE]
    /\ tentative = 0
    /\ committed = 0
    /\ driftSeen = FALSE
    /\ pinChanged = FALSE
    /\ admissionViolation = FALSE
    /\ commitRolledBack = FALSE
    /\ versionRegressed = FALSE

InstallInitial(seq, eligible) ==
    /\ headVersion = 0
    /\ seq \in 1..MaxControlSeq
    /\ eligible \in BOOLEAN
    /\ headVersion' = 1
    /\ lastControlSeq' = seq
    /\ admissionOpen' = TRUE
    /\ profileStatus' = [profileStatus EXCEPT ![1] = P_ACTIVE]
    /\ profileEligible' = [profileEligible EXCEPT ![1] = eligible]
    /\ UNCHANGED <<
        negState, pinnedVersion, pinnedDigest, commitPersisted,
        tentative, committed, driftSeen,
        pinChanged, admissionViolation, commitRolledBack, versionRegressed
       >>

UpdateProfile(seq, eligible) ==
    /\ headVersion \in Versions
    /\ headVersion < MaxVersion
    /\ seq \in (lastControlSeq + 1)..MaxControlSeq
    /\ eligible \in BOOLEAN
    /\ LET newVersion == headVersion + 1 IN
       /\ headVersion' = newVersion
       /\ lastControlSeq' = seq
       /\ admissionOpen' = TRUE
       /\ profileStatus' = [profileStatus EXCEPT
            ![headVersion] = P_SUPERSEDED,
            ![newVersion] = P_ACTIVE]
       /\ profileEligible' = [profileEligible EXCEPT ![newVersion] = eligible]
       /\ IF EnableUnsafeRepin
             THEN /\ pinnedVersion' = [n \in Negs |->
                        IF negState[n] # N_NONE THEN newVersion ELSE pinnedVersion[n]]
                  /\ pinnedDigest' = [n \in Negs |->
                        IF negState[n] # N_NONE THEN newVersion ELSE pinnedDigest[n]]
                  /\ pinChanged' = (pinChanged \/ (\E n \in Negs : negState[n] # N_NONE))
             ELSE /\ UNCHANGED <<pinnedVersion, pinnedDigest>>
                  /\ pinChanged' = pinChanged
       /\ UNCHANGED <<
            negState, commitPersisted, tentative, committed, driftSeen,
            admissionViolation, commitRolledBack, versionRegressed
          >>

Admit(n) ==
    /\ n \in Negs
    /\ negState[n] = N_NONE
    /\ headVersion \in Versions
    /\ tentative + committed < Capacity
    /\ profileEligible[headVersion]
    /\ admissionOpen \/ EnableUnsafeAdmissionAfterRevoke
    /\ negState' = [negState EXCEPT ![n] = N_RESERVED]
    /\ pinnedVersion' = [pinnedVersion EXCEPT ![n] = headVersion]
    /\ pinnedDigest' = [pinnedDigest EXCEPT ![n] = headVersion]
    /\ tentative' = tentative + 1
    /\ admissionViolation' = (admissionViolation \/ ~admissionOpen)
    /\ UNCHANGED <<
        headVersion, lastControlSeq, admissionOpen,
        profileStatus, profileEligible, commitPersisted, committed,
        driftSeen, pinChanged, commitRolledBack, versionRegressed
       >>

Commit(n) ==
    /\ n \in Negs
    /\ negState[n] = N_RESERVED
    /\ negState' = [negState EXCEPT ![n] = N_CONFIRMED]
    /\ commitPersisted' = [commitPersisted EXCEPT ![n] = TRUE]
    /\ tentative' = tentative - 1
    /\ committed' = committed + 1
    /\ UNCHANGED <<
        headVersion, lastControlSeq, admissionOpen,
        profileStatus, profileEligible, pinnedVersion, pinnedDigest,
        driftSeen, pinChanged, admissionViolation,
        commitRolledBack, versionRegressed
       >>

AffectedReserved ==
    {n \in Negs : /\ pinnedVersion[n] = headVersion
                  /\ negState[n] = N_RESERVED}

AffectedCommitted ==
    {n \in Negs : /\ pinnedVersion[n] = headVersion
                  /\ negState[n] = N_CONFIRMED
                  /\ commitPersisted[n]}

RevokedState(n, scope) ==
    IF pinnedVersion[n] # headVersion
       THEN negState[n]
    ELSE IF negState[n] = N_RESERVED /\ scope \in {S_NONCOMMITTED, S_EMERGENCY}
       THEN N_REJECTED
    ELSE IF negState[n] = N_CONFIRMED /\ scope = S_EMERGENCY
       THEN IF EnableUnsafeRollback THEN N_REJECTED ELSE N_RECOVERY
    ELSE negState[n]

RevokeProfile(scope, seq) ==
    /\ headVersion \in Versions
    /\ profileStatus[headVersion] = P_ACTIVE
    /\ scope \in RevokeScopes
    /\ seq \in (lastControlSeq + 1)..MaxControlSeq
    /\ profileStatus' = [profileStatus EXCEPT ![headVersion] = P_REVOKED]
    /\ lastControlSeq' = seq
    /\ admissionOpen' = FALSE
    /\ negState' = [n \in Negs |-> RevokedState(n, scope)]
    /\ tentative' = tentative -
         (IF scope \in {S_NONCOMMITTED, S_EMERGENCY}
             THEN Cardinality(AffectedReserved)
             ELSE 0)
    /\ IF EnableUnsafeRollback /\ scope = S_EMERGENCY
          THEN /\ commitPersisted' = [n \in Negs |->
                    IF n \in AffectedCommitted THEN FALSE ELSE commitPersisted[n]]
               /\ committed' = committed - Cardinality(AffectedCommitted)
               /\ commitRolledBack' = (commitRolledBack \/ (AffectedCommitted # {}))
          ELSE /\ UNCHANGED <<commitPersisted, committed>>
               /\ commitRolledBack' = commitRolledBack
    /\ UNCHANGED <<
        headVersion, profileEligible, pinnedVersion, pinnedDigest,
        driftSeen, pinChanged, admissionViolation, versionRegressed
       >>

DriftAlert ==
    /\ ~driftSeen
    /\ driftSeen' = TRUE
    /\ UNCHANGED <<
        headVersion, lastControlSeq, admissionOpen,
        profileStatus, profileEligible,
        negState, pinnedVersion, pinnedDigest, commitPersisted,
        tentative, committed, pinChanged, admissionViolation,
        commitRolledBack, versionRegressed
       >>

UnsafeDowngrade(seq) ==
    /\ EnableUnsafeDowngrade
    /\ headVersion = 2
    /\ seq \in 1..lastControlSeq
    /\ headVersion' = 1
    /\ lastControlSeq' = seq
    /\ admissionOpen' = TRUE
    /\ profileStatus' = [profileStatus EXCEPT ![1] = P_ACTIVE, ![2] = P_SUPERSEDED]
    /\ versionRegressed' = TRUE
    /\ UNCHANGED <<
        profileEligible, negState, pinnedVersion, pinnedDigest,
        commitPersisted, tentative, committed, driftSeen,
        pinChanged, admissionViolation, commitRolledBack
       >>

Next ==
    \/ \E seq \in 1..MaxControlSeq, eligible \in BOOLEAN : InstallInitial(seq, eligible)
    \/ \E seq \in 1..MaxControlSeq, eligible \in BOOLEAN : UpdateProfile(seq, eligible)
    \/ \E n \in Negs : Admit(n)
    \/ \E n \in Negs : Commit(n)
    \/ \E scope \in RevokeScopes, seq \in 1..MaxControlSeq : RevokeProfile(scope, seq)
    \/ DriftAlert
    \/ \E seq \in 1..MaxControlSeq : UnsafeDowngrade(seq)

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ headVersion \in 0..MaxVersion
    /\ lastControlSeq \in 0..MaxControlSeq
    /\ admissionOpen \in BOOLEAN
    /\ profileStatus \in [Versions -> ProfileStates]
    /\ profileEligible \in [Versions -> BOOLEAN]
    /\ negState \in [Negs -> NegotiationStates]
    /\ pinnedVersion \in [Negs -> 0..MaxVersion]
    /\ pinnedDigest \in [Negs -> 0..MaxVersion]
    /\ commitPersisted \in [Negs -> BOOLEAN]
    /\ tentative \in Nat
    /\ committed \in Nat
    /\ driftSeen \in BOOLEAN
    /\ pinChanged \in BOOLEAN
    /\ admissionViolation \in BOOLEAN
    /\ commitRolledBack \in BOOLEAN
    /\ versionRegressed \in BOOLEAN

ProfileHeadConsistent ==
    /\ (headVersion = 0) =>
          /\ ~admissionOpen
          /\ \A v \in Versions : profileStatus[v] = P_ABSENT
    /\ (headVersion \in Versions) =>
          /\ (admissionOpen => profileStatus[headVersion] = P_ACTIVE)
          /\ (~admissionOpen => profileStatus[headVersion] = P_REVOKED)
          /\ \A v \in Versions :
                IF v < headVersion THEN profileStatus[v] = P_SUPERSEDED
                ELSE IF v > headVersion THEN profileStatus[v] = P_ABSENT
                ELSE TRUE

PinnedProfileWellFormed ==
    \A n \in Negs :
        /\ (negState[n] = N_NONE) =>
              /\ pinnedVersion[n] = 0
              /\ pinnedDigest[n] = 0
        /\ (negState[n] # N_NONE) =>
              /\ pinnedVersion[n] \in Versions
              /\ pinnedVersion[n] <= headVersion
              /\ pinnedDigest[n] = pinnedVersion[n]
              /\ profileEligible[pinnedVersion[n]]

PinnedProfileImmutable == ~pinChanged

NoAdmissionAfterRevocation == ~admissionViolation

HeadVersionNeverRegresses == ~versionRegressed

CommitIsIrreversible ==
    /\ ~commitRolledBack
    /\ \A n \in Negs :
          commitPersisted[n] => negState[n] \in {N_CONFIRMED, N_RECOVERY}

ResourceStateConsistent ==
    /\ tentative = CountState(N_RESERVED)
    /\ committed = CountCommitted

NoOverselling == tentative + committed <= Capacity

DriftAlertHasNoDirectAuthority ==
    driftSeen => ~admissionViolation

=============================================================================
