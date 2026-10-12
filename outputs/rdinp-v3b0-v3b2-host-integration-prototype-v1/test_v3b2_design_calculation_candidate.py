import json
import itertools
import unittest
from pathlib import Path

from build_v3b2_wire_vector_candidate import candidates as build_wire_candidates
from rdinp_v3b2_datagram_endpoint import (
    MAX_CACHED_REQUEST_DIGESTS,
    MAX_WIRE_PAYLOAD_BYTES,
    load_wire_validator,
    request_validation_error,
)
from rdinp_v3b2_finalize_transfer_reference import (
    CHUNK_BYTES,
    MAX_CERTIFICATE_BYTES,
    MAX_CERTIFICATE_CHUNKS,
    PROTOCOL,
    VERSION,
    canonical_json_bytes,
)
from rdinp_v3b2_response_collector import response_validation_error
from rdinp_v3b2_udp_phase_client import REQUIRED_MAX_REGISTERED_OPERATIONS


ARTIFACT = Path(__file__).resolve().with_name(
    "v3b2-size-deadline-calculation-candidate-v1.json")


def ceil_div(numerator, denominator):
    return (numerator + denominator - 1) // denominator


class V3B2DesignCalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.schema = load_wire_validator()

    def test_size_profile_matches_candidate_reference_constants(self):
        profile = self.document["wireProfile"]
        self.assertEqual(profile["maximumApplicationPayloadBytes"], MAX_WIRE_PAYLOAD_BYTES)
        self.assertEqual(profile["maximumCertificateBytes"], MAX_CERTIFICATE_BYTES)
        self.assertEqual(profile["rawCertificateChunkBytes"], CHUNK_BYTES)
        self.assertEqual(profile["maximumCertificateChunks"], MAX_CERTIFICATE_CHUNKS)
        self.assertEqual(
            ceil_div(MAX_CERTIFICATE_BYTES, CHUNK_BYTES),
            MAX_CERTIFICATE_CHUNKS)
        self.assertEqual(profile["maximumChunkBase64Chars"], 4 * ceil_div(CHUNK_BYTES, 3))

    def test_maximum_identity_get_and_chunk_vectors_match_stated_sizes(self):
        profile = self.document["wireProfile"]
        identity = {
            "protocol": PROTOCOL,
            "version": VERSION,
            "studyRunId": "R" * 40,
            "trialId": "T" * 32,
            "probeId": "P" * 73,
            "transferId": "f" * 32,
            "copyOrdinal": 3,
        }
        get_request = dict(identity)
        get_request.update({
            "type": "B0_CERTIFICATE_GET",
            "certificateSha256": "c" * 64,
            "chunkIndex": MAX_CERTIFICATE_CHUNKS - 1,
        })
        chunk_response = {
            "protocol": PROTOCOL,
            "version": VERSION,
            "type": "B0_CERTIFICATE_CHUNK",
            "studyRunId": identity["studyRunId"],
            "trialId": identity["trialId"],
            "probeId": identity["probeId"],
            "transferId": identity["transferId"],
            "copyOrdinal": 3,
            "causedByRequestCopyOrdinal": 3,
            "certificateSha256": "c" * 64,
            "chunkIndex": MAX_CERTIFICATE_CHUNKS - 1,
            "chunkCount": MAX_CERTIFICATE_CHUNKS,
            "chunkDataBase64": "A" * profile["maximumChunkBase64Chars"],
        }

        get_bytes = canonical_json_bytes(get_request)
        chunk_bytes = canonical_json_bytes(chunk_response)
        self.assertEqual(len(get_bytes), profile["maximumCertificateGetRequestBytes"])
        self.assertEqual(len(chunk_bytes), profile["maximumCertificateChunkResponseBytes"])
        self.assertIsNone(request_validation_error(get_request))
        self.assertIsNone(response_validation_error(chunk_response))
        self.assertTrue(self.schema.is_valid(get_request))
        self.assertTrue(self.schema.is_valid(chunk_response))
        self.assertLessEqual(len(get_bytes), MAX_WIRE_PAYLOAD_BYTES)
        self.assertLessEqual(len(chunk_bytes), MAX_WIRE_PAYLOAD_BYTES)

    def test_get_deadline_model_recomputes_exactly(self):
        assumptions = self.document["conditionalDeadlineAssumptions"]
        result = self.document["maximumCertificateGetPhaseCalculation"]
        datagrams = MAX_CERTIFICATE_CHUNKS * assumptions["contiguousCopiesPerLogicalOperation"]
        request_wire_bytes = (
            result["requestBytesPerDatagramIncludingIpUdpOverhead"] -
            assumptions["ipUdpOverheadBytesPerDatagram"])
        response_wire_bytes = (
            result["responseBytesPerDatagramIncludingIpUdpOverhead"] -
            assumptions["ipUdpOverheadBytesPerDatagram"])
        request_serialization_ns = ceil_div(
            datagrams * (request_wire_bytes + assumptions["ipUdpOverheadBytesPerDatagram"]) *
            8 * 1_000_000_000,
            assumptions["clientToServerServiceFloorBitsPerSecond"])
        response_serialization_ns = ceil_div(
            datagrams * (response_wire_bytes + assumptions["ipUdpOverheadBytesPerDatagram"]) *
            8 * 1_000_000_000,
            assumptions["serverToClientServiceFloorBitsPerSecond"])
        round_trip_path_ns = (
            2 * assumptions["oneWayDelayMaximumEachDirectionMs"] * 1_000_000)
        endpoint_work_ns = (
            assumptions["serverBatchWorkMaximumMs"] +
            assumptions["clientDispatchValidationLedgerWorkMaximumMs"]) * 1_000_000
        conditional_bound_ns = (
            request_serialization_ns + response_serialization_ns +
            round_trip_path_ns + endpoint_work_ns)

        self.assertEqual(datagrams, result["requestDatagrams"])
        self.assertEqual(datagrams, result["responseDatagrams"])
        self.assertEqual(request_serialization_ns, result["requestSerializationNs"])
        self.assertEqual(response_serialization_ns, result["responseSerializationNs"])
        self.assertEqual(round_trip_path_ns, result["roundTripPathDelayNs"])
        self.assertEqual(endpoint_work_ns, result["endpointWorkNs"])
        self.assertEqual(conditional_bound_ns, result["conditionalUpperBoundNs"])
        self.assertEqual(
            result["phaseDeadlineNs"] - conditional_bound_ns,
            result["conditionalMarginNs"])

    def test_single_parameter_break_even_sensitivity_recomputes(self):
        assumptions = self.document["conditionalDeadlineAssumptions"]
        result = self.document["maximumCertificateGetPhaseCalculation"]
        sensitivity = self.document["singleParameterBreakEvenSensitivity"]
        request_bits = (
            result["requestBytesPerDatagramIncludingIpUdpOverhead"] *
            result["requestDatagrams"] * 8)
        response_bits = (
            result["responseBytesPerDatagramIncludingIpUdpOverhead"] *
            result["responseDatagrams"] * 8)
        deadline_ns = result["phaseDeadlineNs"]
        fixed_path_ns = result["roundTripPathDelayNs"]
        fixed_endpoint_ns = result["endpointWorkNs"]
        request_ns = result["requestSerializationNs"]
        response_ns = result["responseSerializationNs"]

        self.assertEqual(
            ceil_div(request_bits * 1_000_000_000,
                     deadline_ns - response_ns - fixed_path_ns - fixed_endpoint_ns),
            sensitivity["minimumUplinkBitsPerSecondIfOnlyUplinkVaries"])
        self.assertEqual(
            ceil_div(response_bits * 1_000_000_000,
                     deadline_ns - request_ns - fixed_path_ns - fixed_endpoint_ns),
            sensitivity["minimumDownlinkBitsPerSecondIfOnlyDownlinkVaries"])
        self.assertEqual(
            (deadline_ns - request_ns - response_ns - fixed_endpoint_ns) // 2,
            sensitivity["maximumOneWayDelayEachDirectionNsIfOnlyDelayVaries"])
        self.assertEqual(
            deadline_ns - request_ns - response_ns - fixed_path_ns,
            sensitivity["maximumCombinedEndpointWorkNsIfOnlyEndpointWorkVaries"])
        self.assertEqual(
            sensitivity["maximumCombinedEndpointWorkNsIfOnlyEndpointWorkVaries"] // 2,
            sensitivity["maximumEachEndpointWorkNsIfSplitEqually"])
        self.assertEqual(
            result["conditionalMarginNs"] //
            sensitivity["physicalDatagramEventCount"],
            sensitivity["unallocatedNominalMarginPerPhysicalDatagramEventNsDiagnosticOnly"])
        self.assertEqual(
            result["requestDatagrams"] + result["responseDatagrams"],
            sensitivity["physicalDatagramEventCount"])

        common_scale = (
            (request_ns + response_ns) /
            (deadline_ns - fixed_path_ns - fixed_endpoint_ns))
        self.assertAlmostEqual(
            common_scale,
            sensitivity["commonServiceRateScaleFactorMinimumIfBothRatesScaleTogether"],
            places=7)
        self.assertEqual(
            int(assumptions["clientToServerServiceFloorBitsPerSecond"] * common_scale),
            sensitivity["commonServiceRateFloorsBitsPerSecond"]["clientToServer"])
        self.assertEqual(
            int(assumptions["serverToClientServiceFloorBitsPerSecond"] * common_scale),
            sensitivity["commonServiceRateFloorsBitsPerSecond"]["serverToClient"])

        alternative = self.document["alternativeForReviewOnly"]
        alternative_sensitivity = alternative["singleParameterBreakEvenSensitivity"]
        alternative_deadline_ns = alternative["certificateGetMs"] * 1_000_000
        self.assertEqual(
            alternative_deadline_ns - request_ns - response_ns -
            fixed_path_ns - fixed_endpoint_ns,
            alternative["conditionalModelMarginNs"])
        self.assertEqual(
            ceil_div(request_bits * 1_000_000_000,
                     alternative_deadline_ns - response_ns -
                     fixed_path_ns - fixed_endpoint_ns),
            alternative_sensitivity["minimumUplinkBitsPerSecondIfOnlyUplinkVaries"])
        self.assertEqual(
            ceil_div(response_bits * 1_000_000_000,
                     alternative_deadline_ns - request_ns -
                     fixed_path_ns - fixed_endpoint_ns),
            alternative_sensitivity["minimumDownlinkBitsPerSecondIfOnlyDownlinkVaries"])
        self.assertEqual(
            (alternative_deadline_ns - request_ns - response_ns - fixed_endpoint_ns) // 2,
            alternative_sensitivity["maximumOneWayDelayEachDirectionNsIfOnlyDelayVaries"])
        self.assertEqual(
            alternative_deadline_ns - request_ns - response_ns - fixed_path_ns,
            alternative_sensitivity["maximumCombinedEndpointWorkNsIfOnlyEndpointWorkVaries"])
        self.assertEqual(
            alternative["fixedTransferLeaseMs"] - alternative["normalPhaseBudgetMs"] -
            alternative["abortReserveMs"],
            alternative["nominalLeaseSlackMs"])
        self.assertFalse(alternative["selected"])

    def test_b2_bound_exhaustively_covers_five_contiguous_copy_groups(self):
        model = self.document["finiteLossCopyGroupCheck"]
        groups = model["consecutiveLogicalGroupsEnumerated"]
        copies_per_group = model["copiesPerLogicalOperation"]
        bound = model["burstLossBound"]
        word_count = 0
        legal_word_count = 0
        for word in itertools.product((0, 1), repeat=groups * copies_per_group):
            word_count += 1
            longest_run = 0
            current_run = 0
            for bit in word:
                if bit:
                    current_run += 1
                    longest_run = max(longest_run, current_run)
                else:
                    current_run = 0
            if longest_run > bound:
                continue
            legal_word_count += 1
            for group_start in range(0, len(word), copies_per_group):
                group = word[group_start:group_start + copies_per_group]
                self.assertIn(0, group, "a legal B=2 word lost all copies in a group")

        self.assertEqual(word_count, model["allBinaryWords"])
        self.assertEqual(legal_word_count, model["wordsWithMaximumDropRunAtMostBound"])
        self.assertEqual(
            word_count - legal_word_count,
            model["wordsRejectedForDropRunAboveBound"])

    def test_transfer_and_collector_capacity_arithmetic(self):
        capacity = self.document["wholeTransferBudgetCandidate"]
        maximum_operations = 27 + MAX_CERTIFICATE_CHUNKS
        planned_operations = 12 * maximum_operations + 3 * 2
        self.assertEqual(maximum_operations, 214)
        self.assertEqual(
            planned_operations + 1,
            2575)
        self.assertEqual(
            capacity["normalPhaseBudgetMs"],
            capacity["beginMs"] + capacity["sampleBatchMs"] +
            capacity["commitMs"] + capacity["certificateGetMs"])
        self.assertEqual(
            capacity["nominalLeaseSlackMs"],
            capacity["fixedTransferLeaseMs"] -
            capacity["normalPhaseBudgetMs"] - capacity["abortReserveMs"])

    def test_hypothetical_auth_envelope_size_and_get_budget_recompute(self):
        review = self.document["authenticationEnvelopeSizeReviewOnly"]
        assumptions = self.document["conditionalDeadlineAssumptions"]
        variants = build_wire_candidates()
        chunk_template = variants["B0_CERTIFICATE_CHUNK"][0]
        get_template = variants["B0_CERTIFICATE_GET"][0]
        baseline_chunk_bytes = len(canonical_json_bytes(chunk_template))
        self.assertEqual(baseline_chunk_bytes, 997)

        for scenario in review["scenarios"]:
            auth = {
                "keyId": "K" * scenario["keyIdChars"],
                "proof": "S" * scenario["proofBase64Chars"],
            }
            self.assertEqual(
                4 * ceil_div(scenario["proofBytes"], 3),
                scenario["proofBase64Chars"])

            signed_chunk = dict(chunk_template)
            signed_chunk["auth"] = auth
            full_chunk_added = len(canonical_json_bytes(signed_chunk)) - baseline_chunk_bytes
            self.assertEqual(
                full_chunk_added,
                scenario["fullChunkEnvelopeAddedBytesAt351RawChunk"])

            raw_chunk = CHUNK_BYTES
            while True:
                signed_chunk["chunkDataBase64"] = "A" * (4 * ceil_div(raw_chunk, 3))
                response_bytes = len(canonical_json_bytes(signed_chunk))
                if response_bytes <= MAX_WIRE_PAYLOAD_BYTES:
                    break
                raw_chunk -= 3
            chunk_count = ceil_div(MAX_CERTIFICATE_BYTES, raw_chunk)
            signed_chunk["chunkIndex"] = chunk_count - 2
            response_bytes = len(canonical_json_bytes(signed_chunk))
            self.assertEqual(raw_chunk, scenario["rawChunkBytesAfterFitting1000ByteCap"])
            self.assertEqual(chunk_count, scenario["maximumCertificateChunks"])
            self.assertEqual(response_bytes, scenario["maximumChunkResponseBytes"])
            client_collectors = 12 * (27 + chunk_count) + 3 * 2 + 1
            server_digests = 15 * (27 + chunk_count + 1)
            self.assertEqual(
                client_collectors,
                scenario["requiredClientCollectorInventory"])
            self.assertEqual(
                server_digests,
                scenario["conservativeServerDigestInventory"])
            self.assertEqual(
                scenario["requiredClientCollectorInventory"] -
                REQUIRED_MAX_REGISTERED_OPERATIONS,
                scenario["clientCollectorCapExceededBy"])
            self.assertEqual(
                scenario["currentClientCollectorCap"],
                REQUIRED_MAX_REGISTERED_OPERATIONS)
            self.assertEqual(
                max(
                    0,
                    scenario["conservativeServerDigestInventory"] -
                    MAX_CACHED_REQUEST_DIGESTS),
                scenario["serverDigestCapExceededBy"])
            self.assertEqual(
                max(
                    0,
                    MAX_CACHED_REQUEST_DIGESTS -
                    scenario["conservativeServerDigestInventory"]),
                scenario["serverDigestCapRemaining"])
            self.assertEqual(
                scenario["currentServerDigestCap"],
                MAX_CACHED_REQUEST_DIGESTS)

            signed_get = dict(get_template)
            signed_get["auth"] = auth
            signed_get["chunkIndex"] = chunk_count - 1
            get_bytes = len(canonical_json_bytes(signed_get))
            self.assertEqual(get_bytes, scenario["maximumGetRequestBytes"])

            datagrams_per_direction = 3 * chunk_count
            req_wire_bytes = get_bytes + assumptions["ipUdpOverheadBytesPerDatagram"]
            resp_wire_bytes = response_bytes + assumptions["ipUdpOverheadBytesPerDatagram"]
            request_ns = ceil_div(
                datagrams_per_direction * req_wire_bytes * 8 * 1_000_000_000,
                assumptions["clientToServerServiceFloorBitsPerSecond"])
            response_ns = ceil_div(
                datagrams_per_direction * resp_wire_bytes * 8 * 1_000_000_000,
                assumptions["serverToClientServiceFloorBitsPerSecond"])
            base_calculation = self.document["maximumCertificateGetPhaseCalculation"]
            conditional_bound_ns = (
                request_ns + response_ns + base_calculation["roundTripPathDelayNs"] +
                base_calculation["endpointWorkNs"])
            self.assertEqual(
                conditional_bound_ns,
                scenario["conditionalGetBoundNsBeforeCryptoWork"])
            self.assertEqual(
                1_000_000_000 - conditional_bound_ns,
                scenario["marginVs1000MsNsBeforeCryptoWork"])
            self.assertEqual(
                1_200_000_000 - conditional_bound_ns,
                scenario["marginVs1200MsNsBeforeCryptoWork"])

    def test_hypothetical_session_authenticator_size_deadline_and_inventory_recompute(self):
        review = self.document["sessionAuthenticatorSizeReviewOnly"]
        assumptions = self.document["conditionalDeadlineAssumptions"]
        variants = build_wire_candidates()
        chunk_template = variants["B0_CERTIFICATE_CHUNK"][0]
        get_template = variants["B0_CERTIFICATE_GET"][0]
        baseline_chunk_bytes = len(canonical_json_bytes(chunk_template))
        base_calculation = self.document["maximumCertificateGetPhaseCalculation"]

        for scenario in review["scenarios"]:
            tag_chars = 4 * ceil_div(scenario["tagBytes"], 3)
            self.assertEqual(tag_chars, scenario["tagBase64Chars"])
            auth = {"tag": "T" * tag_chars}
            if scenario["sessionIdChars"]:
                auth["sid"] = "S" * scenario["sessionIdChars"]

            signed_chunk = dict(chunk_template)
            signed_chunk["auth"] = auth
            added = len(canonical_json_bytes(signed_chunk)) - baseline_chunk_bytes
            self.assertEqual(
                added,
                scenario["fullChunkEnvelopeAddedBytesAt351RawChunk"])

            raw_chunk = CHUNK_BYTES
            while True:
                signed_chunk["chunkDataBase64"] = "A" * (4 * ceil_div(raw_chunk, 3))
                if len(canonical_json_bytes(signed_chunk)) <= MAX_WIRE_PAYLOAD_BYTES:
                    break
                raw_chunk -= 3
            chunk_count = ceil_div(MAX_CERTIFICATE_BYTES, raw_chunk)
            signed_chunk["chunkIndex"] = chunk_count - 2
            response_bytes = len(canonical_json_bytes(signed_chunk))
            self.assertEqual(
                raw_chunk,
                scenario["rawChunkBytesAfterFitting1000ByteCap"])
            self.assertEqual(chunk_count, scenario["maximumCertificateChunks"])
            self.assertEqual(
                response_bytes,
                scenario["maximumChunkResponseBytes"])
            signed_chunk["chunkCount"] = chunk_count

            signed_get = dict(get_template)
            signed_get["auth"] = auth
            signed_get["chunkIndex"] = chunk_count - 1
            get_bytes = len(canonical_json_bytes(signed_get))
            self.assertEqual(get_bytes, scenario["maximumGetRequestBytes"])
            self.assertIsNotNone(request_validation_error(signed_get))
            self.assertIsNotNone(response_validation_error(signed_chunk))
            self.assertFalse(self.schema.is_valid(signed_get))
            self.assertFalse(self.schema.is_valid(signed_chunk))

            datagrams_per_direction = 3 * chunk_count
            request_wire_bytes = get_bytes + assumptions["ipUdpOverheadBytesPerDatagram"]
            response_wire_bytes = response_bytes + assumptions["ipUdpOverheadBytesPerDatagram"]
            request_ns = ceil_div(
                datagrams_per_direction * request_wire_bytes * 8 * 1_000_000_000,
                assumptions["clientToServerServiceFloorBitsPerSecond"])
            response_ns = ceil_div(
                datagrams_per_direction * response_wire_bytes * 8 * 1_000_000_000,
                assumptions["serverToClientServiceFloorBitsPerSecond"])
            conditional_bound_ns = (
                request_ns + response_ns + base_calculation["roundTripPathDelayNs"] +
                base_calculation["endpointWorkNs"])
            self.assertEqual(
                conditional_bound_ns,
                scenario["conditionalGetBoundNsBeforeCryptoWork"])
            self.assertEqual(
                1_000_000_000 - conditional_bound_ns,
                scenario["marginVs1000MsNsBeforeCryptoWork"])
            self.assertEqual(
                1_200_000_000 - conditional_bound_ns,
                scenario["marginVs1200MsNsBeforeCryptoWork"])

            client_collectors = 12 * (27 + chunk_count) + 3 * 2 + 1
            server_digests = 15 * (27 + chunk_count + 1)
            self.assertEqual(
                client_collectors,
                scenario["requiredClientCollectorInventory"])
            self.assertEqual(
                max(0, client_collectors - REQUIRED_MAX_REGISTERED_OPERATIONS),
                scenario["clientCollectorCapExceededBy"])
            self.assertEqual(
                REQUIRED_MAX_REGISTERED_OPERATIONS,
                scenario["currentClientCollectorCap"])
            self.assertEqual(
                server_digests,
                scenario["conservativeServerDigestInventory"])
            self.assertEqual(
                max(0, server_digests - MAX_CACHED_REQUEST_DIGESTS),
                scenario["serverDigestCapExceededBy"])
            self.assertEqual(
                max(0, MAX_CACHED_REQUEST_DIGESTS - server_digests),
                scenario["serverDigestCapRemaining"])
            self.assertEqual(
                MAX_CACHED_REQUEST_DIGESTS,
                scenario["currentServerDigestCap"])


if __name__ == "__main__":
    unittest.main()
