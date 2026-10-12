"""Join supplied known-terminal exchange histories to one local ledger snapshot.

This is finite evidence consistency, not capture provenance or real-network
qualification. No source connection, protocol enum or production Schema changes.
"""

import hashlib
from pathlib import Path
import sqlite3

from bidirectional_exchange_loss_binding import (
    _decode, audit_trace_bidirectional_loss_histories_bytes,
)
from jcs_integer_profile import canonicalize
import known_terminal_ledger_binding_v2 as v2
from known_terminal_ledger_binding_v3 import _ReadViewLedger
from resource_ledger import ResourceLedger, STABLE_FIELDS


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _failure(error):
    return {"valid": False, "errors": [error],
            "localEvidenceChainConsistent": False,
            "snapshotReadEstablished": False,
            "atomicSnapshotBindingVerified": False,
            "allArrivedAttemptsCoRecorded": False,
            "allGeneratedBusinessResponsesCoRecorded": False,
            "captureProvenanceVerified": False,
            "lossObservationProvenanceVerified": False,
            "snapshotSourceAuthenticated": False,
            "signatureVerified": False, "serverClockQualified": False,
            "deadlineIndependentlyVerified": False,
            "traceToServerTimeBridgeVerified": False,
            "eventTimestampIsEffectLinearization": False,
            "futureLossBoundQualified": False,
            "resourceEffectsIndependentlyVerified": False,
            "hostEvidenceQualified": False, "fullProtocolQualified": False}


def audit_complete_negotiation_evidence_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories, ledger):
    """Audit complete supplied histories and co-records for one known terminal.

    Repeated identical arrivals collapse to one persisted logical-attempt row;
    dropped requests do not require rows. Completeness is relative to the
    supplied history and selected SQLite snapshot, not an authenticated capture.
    """
    result = _failure("not audited")
    result["errors"] = []
    connection = None
    try:
        loss = audit_trace_bidirectional_loss_histories_bytes(
            plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
            arrival_histories, response_drop_histories)
        result["exchangeAudit"] = loss
        if not loss["valid"]:
            result["errors"].extend("exchange: " + error for error in loss["errors"])
            return result
        if not isinstance(ledger, ResourceLedger):
            raise ValueError("ledger must be a ResourceLedger instance")
        if ledger.db.in_transaction:
            raise ValueError("source ledger has an active transaction")
        main = next((row for row in ledger.db.execute("PRAGMA database_list")
                     if row[1] == "main"), None)
        if main is None or not main[2]:
            raise ValueError("committed evidence requires a file-backed ledger")
        audit_now = ledger._checked_clock_ns()
        connection = sqlite3.connect(Path(main[2]).resolve().as_uri() + "?mode=ro",
                                     uri=True, isolation_level=None, timeout=10)
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        meta = connection.execute("SELECT * FROM metadata WHERE id=1").fetchone()
        configuration = connection.execute(
            "SELECT profile_digest,plan_sha,responder_id,lease_ms FROM metadata WHERE id=1"
        ).fetchone()
        if configuration != (ledger.profile_digest, ledger.plan_sha256,
                             ledger.responder_id, ledger.lease_duration_ms):
            raise ValueError("snapshot metadata differs from source configuration")
        result["snapshotReadEstablished"] = True
        view = object.__new__(_ReadViewLedger)
        view.__dict__.update(ledger.__dict__)
        view.db, view._read_depth = connection, 0
        view.clock = lambda: audit_now
        view.phase_attempt_limits = dict(ledger.phase_attempt_limits)
        bound = v2.audit_known_terminal_ledger_binding(plan_raw, trace_raw, pairs, view)
        result["ledgerAudit"] = bound
        if not bound["valid"]:
            result["errors"].extend("ledger: " + error for error in bound["errors"])
            return result

        neg_id = _decode(pairs[0][0])["negotiationId"]
        stored_attempts = connection.execute(
            "SELECT phase_id,message_attempt,initiator_id,signed_object_sha256,message_id,nonce "
            "FROM request_attempts WHERE neg_id=? ORDER BY phase_id,message_attempt",
            (neg_id,)).fetchall()
        durable = connection.execute(
            "SELECT decision_body,decision_context,receipt_body,receipt_context "
            "FROM negotiations WHERE neg_id=?", (neg_id,)).fetchone()
        bodies = {"INTENT_DECISION": (_decode(durable[0].encode()),
                                      _decode(durable[1].encode())),
                  "COMMIT_RECEIPT": (None, None)}
        if durable[2] is not None and durable[3] is not None:
            bodies["COMMIT_RECEIPT"] = (_decode(durable[2].encode()),
                                         _decode(durable[3].encode()))
        arrived = {}
        response_errors = []
        for phase_index, arrivals in enumerate(arrival_histories):
            for arrival_index, (request_raw, replies) in enumerate(arrivals):
                request, response = _decode(request_raw), _decode(replies[0])
                key = (request["phaseId"], request["messageAttempt"])
                value = (request["sender"]["agentId"], _sha(canonicalize(request)),
                         request["messageId"], request["signature"]["nonce"])
                if key in arrived and arrived[key] != value:
                    raise ValueError("conflicting signed objects for one arrived attempt")
                arrived[key] = value
                body, context = bodies[response["messageType"]]
                actual_context = {field: response[field] for field in STABLE_FIELDS
                                  if field != "body"}
                if response["body"] != body or actual_context != context:
                    response_errors.append(
                        "phase[%d] arrival[%d] business response differs from durable result" %
                        (phase_index, arrival_index))
        actual = {(phase, number): (initiator, digest, message_id, nonce)
                  for phase, number, initiator, digest, message_id, nonce in stored_attempts}
        attempts_match = actual == arrived
        if not attempts_match:
            result["errors"].append("complete arrived attempt set differs from durable attempt set")
        result["errors"].extend(response_errors)
        result["allArrivedAttemptsCoRecorded"] = attempts_match
        result["allGeneratedBusinessResponsesCoRecorded"] = not response_errors

        # Local digests identify exactly the inputs and same-view projection.
        # SQL column order is pinned to this candidate, not a portable export.
        projection = {"metadata": list(meta), "negotiation": list(connection.execute(
            "SELECT * FROM negotiations WHERE neg_id=?", (neg_id,)).fetchone()),
            "attempts": [list(row) for row in stored_attempts],
            "audit": [list(row) for row in connection.execute(
                "SELECT seq,at_ns,event,details FROM audit WHERE neg_id=? ORDER BY seq",
                (neg_id,)).fetchall()]}
        manifest = {"contract": "RDINP-LOCAL-EVIDENCE-JOIN-V1-CANDIDATE",
                    "planWireSha256": _sha(plan_raw), "traceWireSha256": _sha(trace_raw),
                    "negotiationId": neg_id, "auditNowServerNs": audit_now,
                    "snapshotProjectionJcsSha256": _sha(canonicalize(projection)),
                    "phases": []}
        for selected, requests, drops, arrivals, response_drops in zip(
                pairs, request_histories, request_drop_histories,
                arrival_histories, response_drop_histories):
            manifest["phases"].append({
                "phaseId": _decode(selected[0])["phaseId"],
                "selectedRequestWireSha256": _sha(selected[0]),
                "selectedResponseWireSha256": _sha(selected[1]),
                "requestSends": [{"wireSha256": _sha(raw), "dropped": dropped}
                                 for raw, dropped in zip(requests, drops)],
                "arrivals": [{"requestWireSha256": _sha(entry[0]),
                              "responseWireSha256": _sha(entry[1][0]),
                              "responseDropped": dropped}
                             for entry, dropped in zip(arrivals, response_drops)]})
        result.update({"manifest": manifest,
                       "manifestJcsSha256": _sha(canonicalize(manifest)),
                       "requestLossBoundsHeldInGivenTrace": loss["requestLossBoundsHeldInGivenTrace"],
                       "responseLossBoundsHeldInGivenTrace": loss["responseLossBoundsHeldInGivenTrace"],
                       "valid": not result["errors"]})
        result["localEvidenceChainConsistent"] = result["valid"]
        result["atomicSnapshotBindingVerified"] = result["valid"]
        return result
    except (sqlite3.Error, ValueError, TypeError, OSError, KeyError,
            IndexError, AttributeError, UnicodeError) as exc:
        result["errors"].append("local evidence audit failed: " + str(exc))
        return result
    finally:
        if connection is not None:
            connection.close()
