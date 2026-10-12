"""Known-terminal co-record auditing within one local SQLite read snapshot."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3

import known_terminal_ledger_binding_v2 as v2
from resource_ledger import ResourceLedger


class _ReadViewLedger(ResourceLedger):
    """Run existing read auditors with savepoints inside the enclosing snapshot."""

    @contextmanager
    def _transaction(self):
        self._read_depth += 1
        name = "evidence_read_%d" % self._read_depth
        self.db.execute("SAVEPOINT " + name)
        try:
            yield
            self.db.execute("RELEASE SAVEPOINT " + name)
        except Exception:
            self.db.execute("ROLLBACK TO SAVEPOINT " + name)
            self.db.execute("RELEASE SAVEPOINT " + name)
            raise
        finally:
            self._read_depth -= 1


def _failure(error):
    return {"valid": False, "errors": [error],
            "traceMessageBindingVerified": False,
            "ledgerTraceCoRecordConsistent": False,
            "localEffectOrderConsistent": False,
            "snapshotReadEstablished": False,
            "atomicSnapshotBindingVerified": False,
            "snapshotSourceAuthenticated": False,
            "serverClockQualified": False,
            "traceToServerTimeBridgeVerified": False,
            "eventTimestampIsEffectLinearization": False,
            "resourceEffectsIndependentlyVerified": False,
            "signatureVerified": False, "hostEvidenceQualified": False,
            "fullProtocolQualified": False}


def audit_known_terminal_ledger_binding(plan_raw, trace_raw, pairs, ledger):
    """Check one committed file-backed ledger version without mutating its connection.

    Snapshot acquisition is an offline audit operation with no protocol deadline
    claim. A successful result may describe an earlier state than a later writer.
    """
    if not isinstance(ledger, ResourceLedger):
        return _failure("ledger must be a ResourceLedger instance")
    connection = None
    try:
        if ledger.db.in_transaction:
            return _failure("source ledger has an active transaction; committed snapshot unavailable")
        main = next((row for row in ledger.db.execute("PRAGMA database_list")
                     if row[1] == "main"), None)
        if main is None or not main[2]:
            return _failure("committed evidence requires a file-backed ledger")
        audit_now = ledger._checked_clock_ns()
        # URI mode=ro prevents creation or writes if the source path disappears.
        uri = Path(main[2]).resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=10)
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        # First read establishes the version retained by all nested auditors.
        meta = connection.execute(
            "SELECT profile_digest,plan_sha,responder_id,lease_ms FROM metadata WHERE id=1"
        ).fetchone()
        if meta != (ledger.profile_digest, ledger.plan_sha256,
                    ledger.responder_id, ledger.lease_duration_ms):
            return _failure("snapshot metadata differs from source ledger configuration")
        view = object.__new__(_ReadViewLedger)
        view.__dict__.update(ledger.__dict__)
        view.db = connection
        view._read_depth = 0
        view.clock = lambda: audit_now
        view.phase_attempt_limits = dict(ledger.phase_attempt_limits)
        result = v2.audit_known_terminal_ledger_binding(plan_raw, trace_raw, pairs, view)
        result.update({"snapshotReadEstablished": True,
                       "atomicSnapshotBindingVerified": result["valid"],
                       "snapshotSourceAuthenticated": False,
                       "auditNowServerNs": audit_now})
        return result
    except (sqlite3.Error, ValueError, TypeError, OSError) as exc:
        return _failure("local snapshot audit failed: " + str(exc))
    finally:
        if connection is not None:
            connection.close()
