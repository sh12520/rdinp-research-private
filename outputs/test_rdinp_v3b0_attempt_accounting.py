import unittest
from itertools import product

import rdinp_v3b0_attempt_accounting as accounting
from rdinp_v3b0_attempt_accounting import evaluate


class AttemptAccountingTests(unittest.TestCase):
    def setUp(self):
        self.trial_id = "trial-B2-composed-worst"
        self.operation_id = "probe-sequence-13"
        self.request_message_type = "B0_PROBE_REQUEST"
        self.response_message_type = "B0_PROBE_RESPONSE"
        self.plan = {
            "trialId": self.trial_id,
            "logicalOperationId": self.operation_id,
            "requestMessageType": self.request_message_type,
            "responseMessageType": self.response_message_type,
            "maxAttempts": 9,
            "maxConsecutiveLossPerDirection": 2,
            "plannedDrops": [
                {"logicalOperationId": self.operation_id, "direction": "REQUEST", "attempt": 1},
                {"logicalOperationId": self.operation_id, "direction": "RESPONSE", "attempt": 2},
            ],
        }

    def _evaluate(self, plan, trace):
        plan = dict(plan)
        identity = {key: plan.get(key) for key in (
            "trialId", "logicalOperationId", "requestMessageType", "responseMessageType")}
        normalized_drops = []
        for event in plan.get("plannedDrops", []):
            role = event.get("direction")
            message_type = event.get("messageType")
            if message_type is None:
                message_type = (identity["requestMessageType"] if role == "REQUEST"
                                else identity["responseMessageType"] if role == "RESPONSE"
                                else None)
            spec = accounting.ATTEMPT_REFERENCE_MAP.get(message_type, {})
            normalized_drops.append({
                "trialId": event.get("trialId", identity["trialId"]),
                "logicalOperationId": event.get("logicalOperationId", identity["logicalOperationId"]),
                "messageType": message_type,
                "direction": event.get("wireDirection", spec.get("direction", role)),
                "attemptField": event.get("attemptField", spec.get("attemptField")),
                "attemptReference": event.get("attemptReference", event.get("attempt")),
            })
        plan["plannedDrops"] = normalized_drops
        trace = dict(trace)
        for key, value in identity.items():
            trace.setdefault(key, value)
        trace["attemptOutcomes"] = [
            dict(row, logicalOperationId=row.get("logicalOperationId", trace["logicalOperationId"]))
            for row in trace.get("attemptOutcomes", [])
        ]
        if "observedFaultEvents" not in trace:
            observed = []
            for row in trace.get("attemptOutcomes", []):
                for role, state, message_key in (
                        ("REQUEST", row.get("request"), "requestMessageType"),
                        ("RESPONSE", row.get("response"), "responseMessageType")):
                    if state not in ("PLANNED_DROP", "UNPLANNED_DROP"):
                        continue
                    message_type = identity[message_key]
                    spec = accounting.ATTEMPT_REFERENCE_MAP.get(message_type, {})
                    observed.append({
                        "trialId": identity["trialId"],
                        "logicalOperationId": identity["logicalOperationId"],
                        "messageType": message_type,
                        "direction": spec.get("direction"),
                        "attemptField": spec.get("attemptField"),
                        "attemptReference": row.get("attempt"),
                        "faultClass": "PLANNED" if state == "PLANNED_DROP" else "UNPLANNED",
                    })
            trace["observedFaultEvents"] = observed
        return evaluate(plan, trace)

    def test_nominal_planned_drops_are_separate_from_success_attempt(self):
        result = self._evaluate(self.plan, {
            "sentAttempts": [1, 2, 3],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
                {"attempt": 2, "request": "DELIVERED", "response": "PLANNED_DROP"},
                {"attempt": 3, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 3,
        })
        self.assertTrue(result["attemptTraceEligible"])
        self.assertTrue(result["plannedFaultActivationPass"])
        self.assertEqual(result["observedAttemptCount"], 3)
        self.assertEqual(result["observedRetryCount"], 2)
        self.assertEqual(result["plannedFaultCount"], 2)
        self.assertEqual(result["activatedPlannedFaultCount"], 2)

    def test_additional_legal_retry_is_not_rejected_by_fixed_send_total(self):
        result = self._evaluate(self.plan, {
            "sentAttempts": [1, 2, 3, 4],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
                {"attempt": 2, "request": "DELIVERED", "response": "PLANNED_DROP"},
                {"attempt": 3, "request": "DELIVERED", "response": "UNPLANNED_DROP"},
                {"attempt": 4, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 4,
        })
        self.assertTrue(result["plannedFaultActivationPass"])
        self.assertTrue(result["lossBoundSatisfied"])
        self.assertTrue(result["attemptTraceEligible"])
        self.assertEqual(result["unplannedLossCount"], 1)
        self.assertEqual(result["observedAttemptCount"], 4)
        self.assertFalse(result["usesFixedSendCountGate"])

    def test_three_consecutive_response_losses_fail_bound_but_stay_counted(self):
        result = self._evaluate(self.plan, {
            "sentAttempts": [1, 2, 3, 4, 5],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
                {"attempt": 2, "request": "DELIVERED", "response": "PLANNED_DROP"},
                {"attempt": 3, "request": "DELIVERED", "response": "UNPLANNED_DROP"},
                {"attempt": 4, "request": "DELIVERED", "response": "UNPLANNED_DROP"},
                {"attempt": 5, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 5,
        })
        self.assertFalse(result["lossBoundSatisfied"])
        self.assertFalse(result["attemptTraceEligible"])
        self.assertEqual(result["maxConsecutiveLossesByDirection"]["RESPONSE"], 3)
        self.assertEqual(result["trialDenominatorContribution"], 1)

    def test_unactivated_planned_fault_is_distinct_from_retry_count(self):
        result = self._evaluate(self.plan, {
            "sentAttempts": [1],
            "attemptOutcomes": [
                {"attempt": 1, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 1,
        })
        self.assertFalse(result["plannedFaultActivationPass"])
        self.assertEqual(result["plannedFaultCount"], 2)
        self.assertEqual(result["observedRetryCount"], 0)
        self.assertEqual(result["trialDenominatorContribution"], 1)

    def test_sent_attempts_must_be_contiguous_and_bounded(self):
        result = self._evaluate(self.plan, {
            "sentAttempts": [1, 3], "attemptOutcomes": [],
            "terminalOutcome": "FAIL_CLOSED", "acceptedAttempt": None,
        })
        self.assertFalse(result["attemptAccountingValid"])
        self.assertEqual(result["trialDenominatorContribution"], 1)
        self.assertIn("sent-attempts-not-contiguous-from-one", result["errors"])

    def test_unsent_acceptance_cannot_be_reported_as_success(self):
        result = self._evaluate(self.plan, {
            "sentAttempts": [1],
            "attemptOutcomes": [
                {"attempt": 1, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 9,
        })
        self.assertFalse(result["terminalOutcomeValid"])
        self.assertEqual(result["trialDenominatorContribution"], 1)

    def test_duplicate_fault_events_are_not_hidden_by_set_equality(self):
        trace = {
            "sentAttempts": [1, 2, 3],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
                {"attempt": 2, "request": "DELIVERED", "response": "PLANNED_DROP"},
                {"attempt": 3, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 3,
        }
        duplicated = dict(self.plan)
        duplicated["plannedDrops"] = self.plan["plannedDrops"] + [
            {"logicalOperationId": self.operation_id, "direction": "REQUEST", "attempt": 1}
        ]
        result = self._evaluate(duplicated, trace)
        self.assertFalse(result["plannedFaultActivationPass"])
        self.assertIn("planned-drop-duplicate", result["errors"])
        self.assertEqual(result["trialDenominatorContribution"], 1)

    def test_wrong_message_type_cannot_activate_planned_fault(self):
        plan = dict(self.plan)
        plan["plannedDrops"] = [{
            "trialId": self.trial_id,
            "logicalOperationId": self.operation_id,
            "messageType": "B0_FINALIZE_SAMPLE_ACK",
            "direction": "REQUEST",
            "attempt": 1,
        }]
        result = self._evaluate(plan, {
            "sentAttempts": [1],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
            ],
            "terminalOutcome": "FAIL_CLOSED", "acceptedAttempt": None,
        })
        self.assertFalse(result["attemptAccountingValid"])
        self.assertFalse(result["plannedFaultActivationPass"])
        self.assertIn("planned-drop-identity:0", result["errors"])

    def test_planned_fault_must_preserve_schema_attempt_field_and_wire_direction(self):
        plan = dict(self.plan)
        plan["plannedDrops"] = [{
            "logicalOperationId": self.operation_id,
            "direction": "REQUEST",
            "attempt": 1,
            "attemptField": "responseToAttempt",
        }]
        trace = {
            "sentAttempts": [1],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
            ],
            "terminalOutcome": "FAIL_CLOSED", "acceptedAttempt": None,
        }
        wrong_field = self._evaluate(plan, trace)
        self.assertFalse(wrong_field["plannedFaultActivationPass"])
        self.assertIn("planned-drop-attempt-field:0", wrong_field["errors"])

        plan["plannedDrops"] = [{
            "logicalOperationId": self.operation_id,
            "direction": "REQUEST",
            "attempt": 1,
            "wireDirection": "SERVER_TO_CLIENT",
        }]
        wrong_direction = self._evaluate(plan, trace)
        self.assertFalse(wrong_direction["plannedFaultActivationPass"])
        self.assertIn("planned-drop-wire-direction:0", wrong_direction["errors"])

    def test_observed_fault_ledger_must_match_raw_packet_identity_and_plan(self):
        plan = dict(self.plan)
        plan["plannedDrops"] = [{
            "logicalOperationId": self.operation_id,
            "direction": "REQUEST",
            "attempt": 1,
        }]
        trace = {
            "sentAttempts": [1, 2],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
                {"attempt": 2, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 2,
        }
        good = {
            "trialId": self.trial_id,
            "logicalOperationId": self.operation_id,
            "messageType": "B0_PROBE_REQUEST",
            "direction": "CLIENT_TO_SERVER",
            "attemptField": "messageAttempt",
            "attemptReference": 1,
            "faultClass": "PLANNED",
        }
        baseline = dict(trace, observedFaultEvents=[dict(good)])
        self.assertTrue(self._evaluate(plan, baseline)["plannedFaultActivationPass"])

        mutations = (
            ("messageType", "B0_FINALIZE_SAMPLE"),
            ("direction", "SERVER_TO_CLIENT"),
            ("attemptField", "responseToAttempt"),
            ("attemptReference", 2),
            ("faultClass", "UNPLANNED"),
        )
        for field, value in mutations:
            with self.subTest(field=field):
                bad_event = dict(good, **{field: value})
                result = self._evaluate(plan, dict(trace, observedFaultEvents=[bad_event]))
                self.assertFalse(result["plannedFaultActivationPass"])
                self.assertFalse(result["attemptAccountingValid"])
                self.assertEqual(result["trialDenominatorContribution"], 1)

        missing = self._evaluate(plan, dict(trace, observedFaultEvents=[]))
        self.assertFalse(missing["plannedFaultActivationPass"])
        self.assertFalse(missing["attemptAccountingValid"])
        duplicate = self._evaluate(plan, dict(trace, observedFaultEvents=[dict(good), dict(good)]))
        self.assertFalse(duplicate["plannedFaultActivationPass"])

        missing_class = dict(good)
        missing_class.pop("faultClass")
        missing = self._evaluate(plan, dict(trace, observedFaultEvents=[missing_class]))
        self.assertFalse(missing["plannedFaultActivationPass"])
        self.assertIn("observed-fault-shape:0", missing["errors"])

        malformed_class = dict(good, faultClass=[])
        malformed = self._evaluate(plan, dict(trace, observedFaultEvents=[malformed_class]))
        self.assertFalse(malformed["plannedFaultActivationPass"])
        self.assertIn("observed-fault-class:0", malformed["errors"])

        malformed_type = dict(good, messageType=[])
        malformed = self._evaluate(plan, dict(trace, observedFaultEvents=[malformed_type]))
        self.assertFalse(malformed["plannedFaultActivationPass"])
        self.assertIn("observed-fault-identity:0", malformed["errors"])

    def test_server_to_client_transfer_chunk_is_data_attempt_not_response_attempt(self):
        plan = {
            "trialId": self.trial_id,
            "logicalOperationId": "transfer-chunk-3",
            "requestMessageType": "B0_TRANSFER_CHUNK",
            "responseMessageType": "B0_TRANSFER_CHUNK_ACK",
            "maxAttempts": 9,
            "maxConsecutiveLossPerDirection": 2,
            "plannedDrops": [{
                "logicalOperationId": "transfer-chunk-3",
                "direction": "REQUEST",
                "attempt": 1,
            }],
        }
        trace = {
            "sentAttempts": [1, 2],
            "attemptOutcomes": [
                {"attempt": 1, "request": "PLANNED_DROP", "response": "NOT_SENT"},
                {"attempt": 2, "request": "DELIVERED", "response": "DELIVERED"},
            ],
            "terminalOutcome": "SUCCESS", "acceptedAttempt": 2,
        }
        result = self._evaluate(plan, trace)
        self.assertTrue(result["attemptTraceEligible"])
        self.assertTrue(result["plannedFaultActivationPass"])
        self.assertEqual(result["attemptReferenceMapId"],
                         "RDINP-V3B0-MESSAGE-ATTEMPT-REFERENCE-MAP-V1-20260924")

    def test_exhaustive_b2_a9_loss_words_accept_only_legal_successes(self):
        plan = {"trialId": self.trial_id, "logicalOperationId": self.operation_id,
                "requestMessageType": self.request_message_type,
                "responseMessageType": self.response_message_type,
                "maxAttempts": 9, "maxConsecutiveLossPerDirection": 2,
                "plannedDrops": []}
        trace_count = 0
        legal_successes = 0
        legal_fail_closed_at_cap = 0
        for length in range(1, 10):
            for prefix in product(("REQUEST_LOSS", "RESPONSE_LOSS"), repeat=length - 1):
                for terminal in ("REQUEST_LOSS", "RESPONSE_LOSS", "SUCCESS"):
                    word = prefix + (terminal,)
                    if "SUCCESS" in word[:-1]:
                        continue
                    trace_count += 1
                    trace = {
                        "sentAttempts": list(range(1, length + 1)),
                        "attemptOutcomes": [],
                        "terminalOutcome": "SUCCESS" if terminal == "SUCCESS" else "FAIL_CLOSED",
                        "acceptedAttempt": length if terminal == "SUCCESS" else None,
                    }
                    for attempt, symbol in enumerate(word, 1):
                        if symbol == "REQUEST_LOSS":
                            outcome = {"attempt": attempt, "request": "UNPLANNED_DROP",
                                       "response": "NOT_SENT"}
                        elif symbol == "RESPONSE_LOSS":
                            outcome = {"attempt": attempt, "request": "DELIVERED",
                                       "response": "UNPLANNED_DROP"}
                        else:
                            outcome = {"attempt": attempt, "request": "DELIVERED",
                                       "response": "DELIVERED"}
                        trace["attemptOutcomes"].append(outcome)

                    request_run = response_run = 0
                    max_request_run = max_response_run = 0
                    for symbol in word:
                        if symbol == "REQUEST_LOSS":
                            request_run += 1
                            max_request_run = max(max_request_run, request_run)
                        else:
                            request_run = 0
                        if symbol == "RESPONSE_LOSS":
                            response_run += 1
                            max_response_run = max(max_response_run, response_run)
                        elif symbol == "SUCCESS":
                            response_run = 0
                    legal = max_request_run <= 2 and max_response_run <= 2
                    result = self._evaluate(plan, trace)
                    self.assertEqual(result["trialDenominatorContribution"], 1)
                    self.assertEqual(result["lossBoundSatisfied"], legal, word)
                    self.assertEqual(result["attemptTraceEligible"], legal and terminal == "SUCCESS", word)
                    if legal and terminal == "SUCCESS":
                        legal_successes += 1
                    if legal and terminal != "SUCCESS" and length == 9:
                        legal_fail_closed_at_cap += 1
        self.assertEqual(trace_count, 1533)
        self.assertEqual(legal_successes, 39)
        self.assertEqual(legal_fail_closed_at_cap, 0)

    def test_fault_from_another_logical_operation_cannot_satisfy_plan(self):
        plan = {
            "trialId": "trial-one",
            "logicalOperationId": "operation-A",
            "requestMessageType": "B0_PROBE_REQUEST",
            "responseMessageType": "B0_PROBE_RESPONSE",
            "maxAttempts": 9,
            "maxConsecutiveLossPerDirection": 2,
            "plannedDrops": [
                {"trialId": "trial-one", "logicalOperationId": "operation-A",
                 "messageType": "B0_PROBE_REQUEST", "direction": "REQUEST", "attempt": 1},
            ],
        }
        trace = {
            "trialId": "trial-one",
            "logicalOperationId": "operation-B",
            "requestMessageType": "B0_PROBE_REQUEST",
            "responseMessageType": "B0_PROBE_RESPONSE",
            "sentAttempts": [1],
            "attemptOutcomes": [
                {"logicalOperationId": "operation-B", "attempt": 1,
                 "request": "PLANNED_DROP", "response": "NOT_SENT"},
            ],
            "terminalOutcome": "FAIL_CLOSED", "acceptedAttempt": None,
        }
        result = self._evaluate(plan, trace)
        self.assertFalse(result["attemptAccountingValid"])
        self.assertFalse(result["plannedFaultActivationPass"])
        self.assertIn("trace-operation-identity-mismatch", result["errors"])
        self.assertEqual(result["trialDenominatorContribution"], 1)


if __name__ == "__main__":
    unittest.main()
