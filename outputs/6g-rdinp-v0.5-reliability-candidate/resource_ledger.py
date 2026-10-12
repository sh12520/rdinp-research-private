#!/usr/bin/env python3
"""Candidate multi-negotiation SQLite ledger; not a production scheduler.

Every state-changing operation is serialized by BEGIN IMMEDIATE and committed
durably before its decision/receipt body is returned. A caller MUST have
already verified schema, signature, principal and plan. The methods repeat
critical identity checks but cannot themselves authenticate a network peer.
"""

import datetime
import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager

from jcs_integer_profile import MAX_SAFE, canonicalize
from negotiation_message import VALIDATOR
from negotiation_phase_plan import validate_plan
from roundtrip_reliability import reject_constant, unique_object


DECISION_DOMAIN = b"RDINP-DECISION-V0.5-CANDIDATE\0"
RECEIPT_DOMAIN = b"RDINP-RECEIPT-V0.5-CANDIDATE\0"
STABLE_FIELDS = (
    "protocol", "version", "messageType", "negotiationId", "intentId",
    "requestId", "operationId", "compositionProfileDigest", "phasePlanSha256",
    "sender", "recipient", "body",
)
FINGERPRINT_FIELDS = STABLE_FIELDS


def monotonic_ns():
    return int(time.monotonic() * 1000000000)


def _json(value):
    return canonicalize(value).decode("utf-8")


def _digest_response(response, field, domain):
    preimage = {key: response[key] for key in STABLE_FIELDS}
    preimage["body"] = dict(response["body"])
    del preimage["body"][field]
    return hashlib.sha256(domain + canonicalize(preimage)).hexdigest()


def _fingerprint(message):
    return hashlib.sha256(canonicalize({key: message[key] for key in FINGERPRINT_FIELDS})).hexdigest()


def _vector(cpu, bandwidth):
    if (type(cpu) is not int or type(bandwidth) is not int or
            not 0 <= cpu <= MAX_SAFE or not 0 <= bandwidth <= MAX_SAFE):
        raise ValueError("invalid resource capacity")
    return cpu, bandwidth


class ResourceLedger:
    def __init__(self, path, physical_cpu, physical_bandwidth,
                 profile_digest, plan_raw, responder_id, clock=monotonic_ns,
                 wall_clock=datetime.datetime.utcnow, boot_id=None):
        physical_cpu, physical_bandwidth = _vector(physical_cpu, physical_bandwidth)
        try:
            plan = json.loads(plan_raw.decode("utf-8"), object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
        except (AttributeError, UnicodeError, ValueError) as exc:
            raise ValueError("invalid source phase-plan bytes: " + str(exc))
        plan_errors = validate_plan(plan)
        if plan_errors:
            raise ValueError("invalid source phase plan: " + "; ".join(plan_errors))
        lease_duration_ms = plan["resourceLeaseMs"]
        plan_sha256 = hashlib.sha256(plan_raw).hexdigest()
        if (not isinstance(profile_digest, str) or len(profile_digest) != 64 or
                not isinstance(responder_id, str) or not responder_id or
                not isinstance(boot_id, str) or not 1 <= len(boot_id) <= 128):
            raise ValueError("invalid profile, plan or responder identity")
        self.clock = clock
        self.wall_clock = wall_clock
        self.responder_id = responder_id
        self.profile_digest = profile_digest
        self.plan_sha256 = plan_sha256
        self.phase_attempt_limits = {phase["phaseId"]: phase["maxAttempts"]
                                     for phase in plan["phases"]}
        self.lease_duration_ms = lease_duration_ms
        self.release_budget_ms = plan["resourceReleaseBudgetMs"]
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        try:
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA journal_mode=DELETE")
            self.db.execute("CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY CHECK(id=1), physical_cpu INTEGER NOT NULL, physical_bw INTEGER NOT NULL, admission_cpu INTEGER NOT NULL, admission_bw INTEGER NOT NULL, epoch INTEGER NOT NULL, next_token INTEGER NOT NULL, lease_ms INTEGER NOT NULL, profile_digest TEXT NOT NULL, plan_sha TEXT NOT NULL, responder_id TEXT NOT NULL, boot_id TEXT NOT NULL)")
            if "boot_id" not in {row[1] for row in self.db.execute("PRAGMA table_info(metadata)")}:
                raise ValueError("legacy ledger lacks boot identity; explicit migration required")
            had_negotiations = self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='negotiations'").fetchone() is not None
            self.db.execute("CREATE TABLE IF NOT EXISTS negotiations (neg_id TEXT PRIMARY KEY, intent_id TEXT NOT NULL, initiator_id TEXT NOT NULL, intent_fingerprint TEXT NOT NULL, status TEXT NOT NULL, cpu INTEGER NOT NULL, bw INTEGER NOT NULL, reservation_id TEXT UNIQUE, fencing_token INTEGER, reserved_epoch INTEGER, lease_until_ns INTEGER, decision_body TEXT NOT NULL, commit_fingerprint TEXT, receipt_body TEXT, decision_context TEXT NOT NULL, initial_decision_digest TEXT NOT NULL, receipt_context TEXT)")
            decision_columns = {row[1] for row in self.db.execute("PRAGMA table_info(negotiations)")}
            if not {"decision_context", "initial_decision_digest"} <= decision_columns:
                raise ValueError("legacy ledger lacks independent decision commitment; explicit migration required")
            if "receipt_context" not in decision_columns:
                raise ValueError("legacy ledger lacks durable receipt context; explicit migration required")
            had_attempts = self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='request_attempts'").fetchone() is not None
            if had_negotiations and not had_attempts:
                raise ValueError("legacy ledger lacks durable request attempt history; explicit migration required")
            self.db.execute("CREATE TABLE IF NOT EXISTS request_attempts (neg_id TEXT NOT NULL, initiator_id TEXT NOT NULL, phase_id TEXT NOT NULL, message_attempt INTEGER NOT NULL, signed_object_sha256 TEXT NOT NULL, message_id TEXT NOT NULL UNIQUE, nonce TEXT NOT NULL, PRIMARY KEY (neg_id,phase_id,message_attempt), UNIQUE (initiator_id,nonce))")
            self.db.execute("CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, at_ns INTEGER NOT NULL, event TEXT NOT NULL, neg_id TEXT, details TEXT NOT NULL)")
            with self._transaction():
                row = self.db.execute("SELECT physical_cpu, physical_bw, lease_ms, profile_digest, plan_sha, responder_id, boot_id FROM metadata WHERE id=1").fetchone()
                expected = (physical_cpu, physical_bandwidth, lease_duration_ms,
                            profile_digest, plan_sha256, responder_id)
                if row is None:
                    self.db.execute("INSERT INTO metadata VALUES (1,?,?,?,?,?,?,?,?,?,?,?)",
                                    (physical_cpu, physical_bandwidth, physical_cpu,
                                     physical_bandwidth, 1, 1, lease_duration_ms,
                                     profile_digest, plan_sha256, responder_id, boot_id))
                elif tuple(row[:6]) != expected:
                    raise ValueError("ledger identity/configuration changed on reopen")
                elif row[6] != boot_id:
                    previous_epoch = self._metadata()[4]
                    if previous_epoch >= MAX_SAFE:
                        raise ValueError("resource epoch exhausted on boot change")
                    self.db.execute("UPDATE metadata SET boot_id=?, epoch=? WHERE id=1",
                                    (boot_id, previous_epoch + 1))
                    for (neg_id,) in self.db.execute(
                            "SELECT neg_id FROM negotiations WHERE status='RESERVED'").fetchall():
                        self.db.execute("UPDATE negotiations SET status='EXPIRED' WHERE neg_id=?", (neg_id,))
                        self._event("RESERVATION_EXPIRED_ON_BOOT_CHANGE", neg_id)
                    self._event("BOOT_IDENTITY_CHANGED", None, previousBootId=row[6],
                                currentBootId=boot_id, previousEpoch=previous_epoch,
                                currentEpoch=previous_epoch + 1)
        except Exception:
            self.db.close()
            raise

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _event(self, event, neg_id=None, **details):
        self.db.execute("INSERT INTO audit(at_ns,event,neg_id,details) VALUES (?,?,?,?)",
                        (self._checked_clock_ns(), event, neg_id, _json(details)))

    def _checked_clock_ns(self):
        now = self.clock()
        if type(now) is not int or not 0 <= now <= MAX_SAFE:
            raise ValueError("server monotonic clock outside safe nanosecond range")
        return now

    def _metadata(self):
        return self.db.execute("SELECT physical_cpu, physical_bw, admission_cpu, admission_bw, epoch, next_token FROM metadata WHERE id=1").fetchone()

    def _expire_due(self, now):
        due = self.db.execute("SELECT neg_id FROM negotiations WHERE status='RESERVED' AND lease_until_ns<=?", (now,)).fetchall()
        for (neg_id,) in due:
            self.db.execute("UPDATE negotiations SET status='EXPIRED' WHERE neg_id=? AND status='RESERVED'", (neg_id,))
            self._event("RESERVATION_EXPIRED", neg_id)
        return len(due)

    def expire_due(self):
        with self._transaction():
            return self._expire_due(self._checked_clock_ns())

    def update_admission_capacity(self, cpu, bandwidth):
        cpu, bandwidth = _vector(cpu, bandwidth)
        with self._transaction():
            physical_cpu, physical_bw, _, _, epoch, _ = self._metadata()
            if cpu > physical_cpu or bandwidth > physical_bw or epoch >= MAX_SAFE:
                raise ValueError("administrative capacity outside physical pool")
            epoch += 1
            self.db.execute("UPDATE metadata SET admission_cpu=?, admission_bw=?, epoch=? WHERE id=1",
                            (cpu, bandwidth, epoch))
            self._event("ADMISSION_EPOCH_UPDATED", None, epoch=epoch, cpuMilli=cpu,
                        bandwidthKbps=bandwidth)
            return epoch

    def _check_message(self, message, expected_type, verified_principal):
        if not isinstance(message, dict) or list(VALIDATOR.iter_errors(message)):
            raise ValueError("message failed closed Schema")
        if message["messageType"] != expected_type:
            raise ValueError("wrong operation type")
        if (message["sender"]["agentId"] != verified_principal or
                message["recipient"]["agentId"] != self.responder_id or
                message["compositionProfileDigest"] != self.profile_digest or
                message["phasePlanSha256"] != self.plan_sha256):
            raise ValueError("verified identity or frozen plan/profile mismatch")
        if message["messageAttempt"] > self.phase_attempt_limits[message["phaseId"]]:
            raise ValueError("message attempt exceeds frozen phase plan")

    def _check_request_attempt(self, message):
        """Require the same complete signed logical object for an existing attempt."""
        digest = hashlib.sha256(canonicalize(message)).hexdigest()
        row = self.db.execute(
            "SELECT initiator_id,signed_object_sha256,message_id,nonce FROM request_attempts "
            "WHERE neg_id=? AND phase_id=? AND message_attempt=?",
            (message["negotiationId"], message["phaseId"], message["messageAttempt"])).fetchone()
        if row is not None:
            if row != (message["sender"]["agentId"], digest, message["messageId"],
                       message["signature"]["nonce"]):
                raise ValueError("IDEMPOTENCY_CONFLICT")
            return None
        return digest

    def _record_request_attempt(self, message, digest):
        if digest is None:
            return
        try:
            self.db.execute(
                "INSERT INTO request_attempts VALUES (?,?,?,?,?,?,?)",
                (message["negotiationId"], message["sender"]["agentId"],
                 message["phaseId"], message["messageAttempt"], digest,
                 message["messageId"], message["signature"]["nonce"]))
        except sqlite3.IntegrityError as exc:
            raise ValueError("IDEMPOTENCY_CONFLICT") from exc

    def _response_base(self, request, message_type):
        result = {key: request[key] for key in (
            "protocol", "version", "negotiationId", "intentId", "requestId",
            "operationId", "compositionProfileDigest", "phasePlanSha256")}
        result["messageType"] = message_type
        result["sender"] = {"agentId": self.responder_id, "role": "RESPONDER"}
        result["recipient"] = request["sender"]
        return result

    def _receipt_context(self, request):
        """Return the exact stable COMMIT_RECEIPT response context (without body)."""
        return self._response_base(request, "COMMIT_RECEIPT")

    def _used(self):
        row = self.db.execute("SELECT COALESCE(SUM(cpu),0), COALESCE(SUM(bw),0) FROM negotiations WHERE status IN ('RESERVED','CONFIRMED')").fetchone()
        return row[0], row[1]

    def _stored_offer_for_commit(self, row, message):
        """Check the OFFER against row fields and its original response context.

        Two local columns make accidental body-only rewrite fail closed. They
        are not a keyed MAC, signed journal or hostile-DB tamper proof.
        """
        try:
            body = json.loads(row[6], object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
            context = json.loads(row[10], object_pairs_hook=unique_object,
                                 parse_constant=reject_constant)
            required = {"status", "reason", "resourceEpoch", "decisionDigest",
                        "reservationId", "fencingToken", "reservationExpiresAt"}
            context_fields = set(STABLE_FIELDS) - {"body"}
            context_valid = (
                isinstance(context, dict) and set(context) == context_fields and
                context["protocol"] == "6G-RDINP" and
                context["version"] == "0.5-candidate" and
                context["messageType"] == "INTENT_DECISION" and
                context["negotiationId"] == message["negotiationId"] and
                context["intentId"] == row[0] and
                context["compositionProfileDigest"] == self.profile_digest and
                context["phasePlanSha256"] == self.plan_sha256 and
                context["sender"] == {"agentId": self.responder_id, "role": "RESPONDER"} and
                context["recipient"] == {"agentId": row[1], "role": "INITIATOR"} and
                isinstance(context["requestId"], str) and bool(context["requestId"]) and
                isinstance(context["operationId"], str) and bool(context["operationId"]))
            valid = (row[2] in ("RESERVED", "CONFIRMED", "EXPIRED") and
                     isinstance(body, dict) and set(body) == required and
                     body["status"] == "RESOURCE_OFFER" and
                     body["reason"] == "RESOURCE_RESERVED" and
                     type(body["resourceEpoch"]) is int and
                     body["resourceEpoch"] == row[5] and
                     isinstance(body["reservationId"], str) and
                     body["reservationId"] == row[3] and
                     type(body["fencingToken"]) is int and
                     body["fencingToken"] == row[4] and
                     isinstance(body["reservationExpiresAt"], str) and
                     isinstance(body["decisionDigest"], str) and
                     re.fullmatch(r"[0-9a-f]{64}", body["decisionDigest"]) is not None and
                     body["decisionDigest"] == row[11] and context_valid)
            if valid:
                original_response = dict(context)
                original_response["body"] = body
                if body["decisionDigest"] == _digest_response(
                        original_response, "decisionDigest", DECISION_DOMAIN):
                    return body
        except (TypeError, ValueError, KeyError):
            pass
        raise ValueError("CORRUPT_DURABLE_DECISION")

    def _stored_receipt(self, message, row):
        """Fail closed on corrupt durable replay bodies, including their digest."""
        try:
            body = json.loads(row[8], object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
            offer = self._stored_offer_for_commit(row, message)
            if row[2] == "CONFIRMED":
                required = {"status", "reason", "reservationId", "acceptedResourceEpoch",
                            "currentResourceEpoch", "fencingToken", "decisionDigest", "receiptDigest"}
                valid = (set(body) == required and body["status"] == "RESOURCE_COMMITTED" and
                         body["reason"] == "COMMIT_APPLIED" and
                         type(body["currentResourceEpoch"]) is int and
                         body["currentResourceEpoch"] >= 1 and
                         body["acceptedResourceEpoch"] == row[5])
            elif row[2] == "EXPIRED":
                required = {"status", "reason", "reservationId", "resourceEpoch",
                            "fencingToken", "decisionDigest", "commitApplied", "receiptDigest"}
                valid = (set(body) == required and body["status"] == "COMMIT_NOT_APPLIED" and
                         body["reason"] == "RESERVATION_EXPIRED" and
                         body["commitApplied"] is False and body["resourceEpoch"] == row[5])
            else:
                valid = False
            valid = (valid and body["reservationId"] == row[3] and
                     body["fencingToken"] == row[4] and
                     body["decisionDigest"] == offer["decisionDigest"])
            response = self._response_base(message, "COMMIT_RECEIPT")
            response["body"] = body
            if valid and body["receiptDigest"] == _digest_response(
                    response, "receiptDigest", RECEIPT_DOMAIN):
                return body
        except (TypeError, ValueError, KeyError):
            pass
        raise ValueError("CORRUPT_DURABLE_RECEIPT")

    def _stored_decision(self, message, row):
        """Never replay a durable decision whose body or binding is corrupt."""
        try:
            body = json.loads(row[4], object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
            if row[3] == "REJECTED":
                valid = (set(body) == {"status", "reason", "resourceEpoch", "decisionDigest"} and
                         body["status"] == "RESOURCE_REJECTED" and
                         body["reason"] in ("RESOURCE_EPOCH_CHANGED", "RESOURCE_INFEASIBLE") and
                         type(body["resourceEpoch"]) is int and body["resourceEpoch"] >= 1 and
                         row[5] is None and row[6] is None and row[7] is None)
            else:
                valid = (row[3] in ("RESERVED", "CONFIRMED") and
                         set(body) == {"status", "reason", "resourceEpoch", "decisionDigest",
                                       "reservationId", "fencingToken", "reservationExpiresAt"} and
                         body["status"] == "RESOURCE_OFFER" and
                         body["reason"] == "RESOURCE_RESERVED" and
                         body["reservationId"] == row[5] and
                         body["fencingToken"] == row[6] and
                         body["resourceEpoch"] == row[7] and
                         isinstance(body["reservationExpiresAt"], str))
            response = self._response_base(message, "INTENT_DECISION")
            response["body"] = body
            if (valid and body["decisionDigest"] == row[9] and
                    json.loads(row[8], object_pairs_hook=unique_object,
                               parse_constant=reject_constant) ==
                    self._response_base(message, "INTENT_DECISION") and
                    body["decisionDigest"] == _digest_response(
                        response, "decisionDigest", DECISION_DOMAIN)):
                return body
        except (TypeError, ValueError, KeyError):
            pass
        raise ValueError("CORRUPT_DURABLE_DECISION")

    def _record_expired_receipt(self, message, row, offer, fingerprint):
        """Persist a bound non-application receipt after expiry in this transaction."""
        receipt = {"status": "COMMIT_NOT_APPLIED", "reason": "RESERVATION_EXPIRED",
                   "reservationId": row[3], "resourceEpoch": row[5],
                   "fencingToken": row[4], "decisionDigest": offer["decisionDigest"],
                   "commitApplied": False, "receiptDigest": "0" * 64}
        response = self._response_base(message, "COMMIT_RECEIPT")
        response["body"] = receipt
        receipt["receiptDigest"] = _digest_response(response, "receiptDigest", RECEIPT_DOMAIN)
        changed = self.db.execute(
            "UPDATE negotiations SET commit_fingerprint=?, receipt_body=?, receipt_context=? "
            "WHERE neg_id=? AND status='EXPIRED' AND receipt_body IS NULL",
            (fingerprint, _json(receipt), _json(self._receipt_context(message)),
             message["negotiationId"])).rowcount
        if changed != 1:
            raise ValueError("expired receipt could not be durably recorded")
        self._event("COMMIT_NOT_APPLIED", message["negotiationId"],
                    reason="RESERVATION_EXPIRED", reservationId=row[3])
        return receipt

    def handle_intent(self, message, verified_principal):
        self._check_message(message, "INTENT_REQUEST", verified_principal)
        request_cpu = message["body"]["requestedResources"]["cpuMilli"]
        request_bw = message["body"]["requestedResources"]["bandwidthKbps"]
        fingerprint = _fingerprint(message)
        error = None
        body = None
        with self._transaction():
            now = self._checked_clock_ns()
            self._expire_due(now)
            row = self.db.execute("SELECT intent_id, initiator_id, intent_fingerprint, status, decision_body, reservation_id, fencing_token, reserved_epoch, decision_context, initial_decision_digest FROM negotiations WHERE neg_id=?",
                                  (message["negotiationId"],)).fetchone()
            if row is not None:
                if (row[0], row[1], row[2]) != (message["intentId"], verified_principal, fingerprint):
                    error = "IDEMPOTENCY_CONFLICT"
                elif row[3] == "EXPIRED":
                    error = "RESERVATION_EXPIRED"
                else:
                    body = self._stored_decision(message, row)
            else:
                physical_cpu, physical_bw, admission_cpu, admission_bw, epoch, token = self._metadata()
                used_cpu, used_bw = self._used()
                if message["body"]["observedResourceEpoch"] != epoch:
                    status, reason = "RESOURCE_REJECTED", "RESOURCE_EPOCH_CHANGED"
                elif used_cpu + request_cpu > admission_cpu or used_bw + request_bw > admission_bw:
                    status, reason = "RESOURCE_REJECTED", "RESOURCE_INFEASIBLE"
                else:
                    status, reason = "RESOURCE_OFFER", "RESOURCE_RESERVED"
                reservation_id = None
                lease_until_ns = None
                if status == "RESOURCE_REJECTED":
                    body = {"status": status, "reason": reason,
                            "resourceEpoch": epoch, "decisionDigest": "0" * 64}
                    self._event("RESOURCE_REJECTED", message["negotiationId"], reason=reason)
                else:
                    if token >= MAX_SAFE:
                        raise ValueError("fencing token exhausted")
                    lease_ns = self.lease_duration_ms * 1000000
                    if lease_ns > MAX_SAFE - now:
                        raise ValueError("lease deadline exceeds safe nanosecond range")
                    reservation_id = "res-" + uuid.uuid4().hex
                    lease_until_ns = now + lease_ns
                    try:
                        expires_at = self.wall_clock() + datetime.timedelta(milliseconds=self.lease_duration_ms)
                    except (OverflowError, ValueError, TypeError) as exc:
                        raise ValueError("wall-clock lease expiry unavailable") from exc
                    body = {"status": status, "reason": reason, "resourceEpoch": epoch,
                            "decisionDigest": "0" * 64, "reservationId": reservation_id,
                            "fencingToken": token,
                            "reservationExpiresAt": expires_at.isoformat(timespec="milliseconds") + "Z"}
                    self.db.execute("UPDATE metadata SET next_token=? WHERE id=1", (token + 1,))
                    self._event("RESERVATION_CREATED", message["negotiationId"],
                                cpuMilli=request_cpu, bandwidthKbps=request_bw,
                                leaseUntilServerNs=lease_until_ns, epoch=epoch)
                response = self._response_base(message, "INTENT_DECISION")
                response["body"] = body
                body["decisionDigest"] = _digest_response(response, "decisionDigest", DECISION_DOMAIN)
                self.db.execute("INSERT INTO negotiations (neg_id,intent_id,initiator_id,intent_fingerprint,status,cpu,bw,reservation_id,fencing_token,reserved_epoch,lease_until_ns,decision_body,commit_fingerprint,receipt_body,decision_context,initial_decision_digest,receipt_context) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (message["negotiationId"], message["intentId"], verified_principal,
                                 fingerprint, "RESERVED" if status == "RESOURCE_OFFER" else "REJECTED",
                                 request_cpu if status == "RESOURCE_OFFER" else 0,
                                 request_bw if status == "RESOURCE_OFFER" else 0,
                                 reservation_id, token if reservation_id else None,
                                 epoch if reservation_id else None, lease_until_ns,
                                 _json(body), None, None,
                                 _json(self._response_base(message, "INTENT_DECISION")),
                                 body["decisionDigest"], None))
            if body is not None and error is None:
                attempt_digest = self._check_request_attempt(message)
                self._record_request_attempt(message, attempt_digest)
        if error:
            raise ValueError(error)
        return body

    def handle_commit(self, message, verified_principal):
        self._check_message(message, "COMMIT_REQUEST", verified_principal)
        fingerprint = _fingerprint(message)
        error = None
        receipt = None
        with self._transaction():
            self._expire_due(self._checked_clock_ns())
            row = self.db.execute("SELECT intent_id, initiator_id, status, reservation_id, fencing_token, reserved_epoch, decision_body, commit_fingerprint, receipt_body, lease_until_ns, decision_context, initial_decision_digest FROM negotiations WHERE neg_id=?",
                                  (message["negotiationId"],)).fetchone()
            if row is None or row[0] != message["intentId"] or row[1] != verified_principal:
                error = "UNKNOWN_RESERVATION"
            elif row[2] == "CONFIRMED":
                if row[7] != fingerprint:
                    error = "IDEMPOTENCY_CONFLICT"
                else:
                    receipt = self._stored_receipt(message, row)
            elif row[2] == "REJECTED":
                error = "NO_OFFER_FOR_COMMIT"
            else:
                offer = self._stored_offer_for_commit(row, message)
                expected = {"reservationId": row[3], "resourceEpoch": row[5],
                            "fencingToken": row[4], "decisionDigest": offer["decisionDigest"]}
                if message["body"] != expected:
                    error = "COMMIT_BINDING_MISMATCH"
                elif row[2] == "EXPIRED":
                    if row[7] is not None:
                        if row[7] != fingerprint:
                            error = "IDEMPOTENCY_CONFLICT"
                        else:
                            receipt = self._stored_receipt(message, row)
                    else:
                        receipt = self._record_expired_receipt(message, row, offer, fingerprint)
                elif row[2] != "RESERVED":
                    error = "NO_LIVE_RESERVATION"
                else:
                    if type(row[9]) is not int:
                        error = "CORRUPT_DURABLE_RESERVATION"
                    else:
                        # Recheck after row/body work, immediately before the
                        # resource transition. This narrows a stale-read window;
                        # a qualified commit/WCET bound is still required.
                        now = self._checked_clock_ns()
                        if now >= row[9]:
                            self._expire_due(now)
                            receipt = self._record_expired_receipt(message, row, offer, fingerprint)
                        else:
                            epoch = self._metadata()[4]
                            receipt = {"status": "RESOURCE_COMMITTED", "reason": "COMMIT_APPLIED",
                                       "reservationId": row[3], "acceptedResourceEpoch": row[5],
                                       "currentResourceEpoch": epoch, "fencingToken": row[4],
                                       "decisionDigest": offer["decisionDigest"], "receiptDigest": "0" * 64}
                            response = self._response_base(message, "COMMIT_RECEIPT")
                            response["body"] = receipt
                            receipt["receiptDigest"] = _digest_response(response, "receiptDigest", RECEIPT_DOMAIN)
                            self.db.execute("UPDATE negotiations SET status='CONFIRMED', commit_fingerprint=?, receipt_body=?, receipt_context=? WHERE neg_id=?",
                                            (fingerprint, _json(receipt),
                                             _json(self._receipt_context(message)),
                                             message["negotiationId"]))
                            self._event("COMMIT_APPLIED", message["negotiationId"],
                                        reservationId=row[3], fencingToken=row[4])
            if receipt is not None and error is None:
                attempt_digest = self._check_request_attempt(message)
                self._record_request_attempt(message, attempt_digest)
        if error:
            raise ValueError(error)
        return receipt

    def snapshot(self):
        meta = self._metadata()
        rows = self.db.execute("SELECT neg_id, status, cpu, bw, reservation_id, fencing_token, reserved_epoch, lease_until_ns FROM negotiations ORDER BY neg_id").fetchall()
        return {"physical": {"cpuMilli": meta[0], "bandwidthKbps": meta[1]},
                "admission": {"cpuMilli": meta[2], "bandwidthKbps": meta[3]},
                "resourceEpoch": meta[4], "nextFencingToken": meta[5],
                "used": dict(zip(("cpuMilli", "bandwidthKbps"), self._used())),
                "negotiations": [dict(zip(("negotiationId", "status", "cpuMilli",
                                           "bandwidthKbps", "reservationId", "fencingToken",
                                           "reservedEpoch", "leaseUntilServerNs"), row)) for row in rows]}

    def audit(self):
        return [dict(seq=row[0], atServerNs=row[1], event=row[2],
                     negotiationId=row[3], details=json.loads(row[4]))
                for row in self.db.execute("SELECT seq,at_ns,event,neg_id,details FROM audit ORDER BY seq")]

    def inspect_invariants(self):
        """Atomic local audit; checks receipt self-consistency but cannot schedule release."""
        errors = []
        with self._transaction():
            physical_cpu, physical_bw, admission_cpu, admission_bw, epoch, _ = self._metadata()
            used_cpu, used_bw = self._used()
            if used_cpu > physical_cpu or used_bw > physical_bw:
                errors.append("active allocations exceed protected physical pool")
            if admission_cpu > physical_cpu or admission_bw > physical_bw:
                errors.append("admission capacity exceeds physical pool")
            rows = self.db.execute("SELECT neg_id,intent_id,initiator_id,status,cpu,bw,reservation_id,fencing_token,reserved_epoch,lease_until_ns,decision_body,commit_fingerprint,receipt_body,decision_context,initial_decision_digest,receipt_context FROM negotiations").fetchall()
            now = self._checked_clock_ns()
            overdue = []
            receipt_count = 0
            receipt_digests_audited = True
            for (neg_id, intent_id, initiator_id, status, cpu, bw, reservation_id, token,
                 reserved_epoch, lease_until_ns, decision_body, commit_fingerprint,
                 receipt, decision_context, initial_decision_digest, receipt_context) in rows:
                if status not in ("RESERVED", "REJECTED", "CONFIRMED", "EXPIRED"):
                    errors.append("unsupported negotiation status: " + neg_id)
                if status == "REJECTED" and (cpu or bw or reservation_id or receipt):
                    errors.append("rejected negotiation changed resources: " + neg_id)
                if status == "EXPIRED" and receipt:
                    body = json.loads(receipt)
                    if body.get("status") != "COMMIT_NOT_APPLIED" or body.get("commitApplied") is not False:
                        errors.append("expired negotiation has invalid non-application receipt: " + neg_id)
                if status in ("RESERVED", "CONFIRMED", "EXPIRED") and (
                        cpu <= 0 or bw <= 0 or not reservation_id or not token or not reserved_epoch):
                    errors.append("reservation identity/resource fields missing: " + neg_id)
                if status == "CONFIRMED" and not receipt:
                    errors.append("confirmed allocation has no durable receipt: " + neg_id)
                has_receipt_body = receipt is not None
                has_receipt_context = receipt_context is not None
                has_commit_fingerprint = commit_fingerprint is not None
                has_receipt_artifact = (has_receipt_body or has_receipt_context or
                                        has_commit_fingerprint)
                complete_receipt_artifacts = (has_receipt_body and has_receipt_context and
                                              has_commit_fingerprint)
                if ((status == "CONFIRMED" and not complete_receipt_artifacts) or
                        (has_receipt_artifact and not complete_receipt_artifacts)):
                    receipt_digests_audited = False
                    errors.append("durable receipt artifacts are incomplete: " + neg_id)
                if status not in ("CONFIRMED", "EXPIRED") and has_receipt_artifact:
                    receipt_digests_audited = False
                    errors.append("receipt exists for a non-terminal resource state: " + neg_id)
                if has_receipt_body:
                    receipt_count += 1
                    try:
                        context = json.loads(receipt_context, object_pairs_hook=unique_object,
                                             parse_constant=reject_constant)
                        expected_context_fields = set(STABLE_FIELDS) - {"body"}
                        context_valid = (
                            isinstance(context, dict) and
                            set(context) == expected_context_fields and
                            context["protocol"] == "6G-RDINP" and
                            context["version"] == "0.5-candidate" and
                            context["messageType"] == "COMMIT_RECEIPT" and
                            context["negotiationId"] == neg_id and
                            context["intentId"] == intent_id and
                            context["compositionProfileDigest"] == self.profile_digest and
                            context["phasePlanSha256"] == self.plan_sha256 and
                            context["sender"] == {"agentId": self.responder_id,
                                                  "role": "RESPONDER"} and
                            context["recipient"] == {"agentId": initiator_id,
                                                     "role": "INITIATOR"} and
                            isinstance(context["requestId"], str) and bool(context["requestId"]) and
                            isinstance(context["operationId"], str) and bool(context["operationId"]))
                        offer = json.loads(decision_body, object_pairs_hook=unique_object,
                                           parse_constant=reject_constant)
                        original_commit = dict(context)
                        original_commit["messageType"] = "COMMIT_REQUEST"
                        original_commit["sender"] = context["recipient"]
                        original_commit["recipient"] = context["sender"]
                        original_commit["body"] = {
                            "reservationId": reservation_id,
                            "resourceEpoch": reserved_epoch,
                            "fencingToken": token,
                            "decisionDigest": offer["decisionDigest"],
                        }
                        expected_context = self._response_base(
                            original_commit, "COMMIT_RECEIPT")
                        replay_row = (intent_id, initiator_id, status, reservation_id, token,
                                      reserved_epoch, decision_body, commit_fingerprint, receipt,
                                      lease_until_ns, decision_context, initial_decision_digest)
                        receipt_valid = (
                            context_valid and context == expected_context and
                            _fingerprint(original_commit) == commit_fingerprint and
                            self._stored_receipt(original_commit, replay_row) is not None)
                    except (TypeError, ValueError, KeyError):
                        receipt_valid = False
                    if not receipt_valid:
                        receipt_digests_audited = False
                        errors.append("durable receipt context or digest audit failed: " + neg_id)
                if (status == "RESERVED" and lease_until_ns is not None and
                        now > lease_until_ns + self.release_budget_ms * 1000000):
                    overdue.append(neg_id)
                    errors.append("server-local release deadline exceeded: " + neg_id)
            event_counts = {}
            for neg_id, event, count in self.db.execute("SELECT neg_id,event,COUNT(*) FROM audit WHERE neg_id IS NOT NULL GROUP BY neg_id,event"):
                event_counts[(neg_id, event)] = count
                if event in ("RESERVATION_CREATED", "COMMIT_APPLIED", "RESERVATION_EXPIRED",
                             "RESERVATION_EXPIRED_ON_BOOT_CHANGE", "COMMIT_NOT_APPLIED") and count > 1:
                    errors.append("duplicate resource effect: " + neg_id + "/" + event)
            return {"valid": not errors, "errors": errors,
                    "used": {"cpuMilli": used_cpu, "bandwidthKbps": used_bw},
                    "resourceEpoch": epoch, "leaseReleaseOverdue": overdue,
                    "resourceEffectsIndependentlyVerified": False,
                    "durableReceiptCount": receipt_count,
                    "durableReceiptDigestsAudited": receipt_digests_audited,
                    "hostTimingQualified": False, "fullProtocolQualified": False}

    def integrity_check(self):
        return self.db.execute("PRAGMA integrity_check").fetchone()[0]

    def close(self):
        self.db.close()
