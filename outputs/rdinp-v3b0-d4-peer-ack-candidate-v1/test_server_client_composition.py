import importlib.util
from pathlib import Path
import unittest

from client_finish_ack import CandidateAckObserver


OUTPUTS = Path(__file__).resolve().parents[1]
COMPOSITION_CHECKER = OUTPUTS / "verify_rdinp_v3b0_probe_finish_interleaving.py"
REQUEST_ID = "a" * 64


def load_composition_checker():
    spec = importlib.util.spec_from_file_location(
        "rdinp_v3b0_existing_probe_finish_model", str(COMPOSITION_CHECKER)
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ServerClientCompositionTests(unittest.TestCase):
    def setUp(self):
        self.checker = load_composition_checker()
        self.probe_model = self.checker.load_probe_model()
        self.validator = self.checker.load_finish_ack_validator()

    def collision_endpoint(self):
        endpoint = self.checker.TrialEndpoint(
            self.probe_model, self.checker.IDENTITY, self.validator
        )
        request = self.probe_model.make_request(
            self.checker.IDENTITY, 4, 1, 1000, 100
        )
        altered = dict(request)
        altered["clientSendMonotonicNs"] = "101"
        endpoint.receive_probe(4, request)
        with self.assertRaises(self.probe_model.ProbeError):
            endpoint.receive_probe(4, altered)
        return endpoint

    def test_collision_is_peer_confirmed_only_by_correlated_timely_finish_ack(self):
        endpoint = self.collision_endpoint()
        client = CandidateAckObserver(REQUEST_ID, (1, 2), 100, self.validator)

        first_ack, first_status = endpoint.finish(REQUEST_ID, "finish-v1", 1)
        client_status = client.observe_ack(first_ack, 40)
        replay_ack, replay_status = endpoint.finish(REQUEST_ID, "finish-v1", 2)
        replay_client_status = client.observe_ack(replay_ack, 60)

        self.assertEqual(first_status, "FIRST_FINISH")
        self.assertEqual(first_ack["reason"], "PROBE_ATTEMPT_CONTENT_COLLISION")
        self.assertEqual(client_status, "FIRST_CORRELATED_COLLISION_ACK")
        self.assertEqual(replay_status, "CACHED_FINISH_ACK")
        self.assertEqual(replay_client_status, "IDEMPOTENT_TERMINAL_ACK_REPLAY")
        self.assertEqual(client.peer_terminal, first_ack["reason"])
        self.assertEqual(client.local_terminal, "PEER_CONFIRMED_PROBE_COLLISION")
        self.assertTrue(client.evidence_valid)

    def test_lost_finish_ack_then_late_delivery_keeps_local_outcome_unconfirmed(self):
        endpoint = self.collision_endpoint()
        client = CandidateAckObserver(REQUEST_ID, (1,), 100, self.validator)
        server_ack, _ = endpoint.finish(REQUEST_ID, "finish-v1", 1)

        client.advance_to(100)
        status = client.observe_ack(server_ack, 101)

        self.assertEqual(status, "LATE_CORRELATED_ACK_EVIDENCE_ONLY")
        self.assertEqual(client.local_terminal, "PEER_OUTCOME_UNCONFIRMED")
        self.assertIsNone(client.peer_terminal)
        self.assertEqual(
            client.late_peer_evidence["reason"], "PROBE_ATTEMPT_CONTENT_COLLISION"
        )
        self.assertTrue(client.evidence_valid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
