#!/usr/bin/env python3
"""Read-only verifier for the preserved V3-B0 Attempt 3 host-failure archive.

The archive is inspected in place with tarfile; no members are extracted and
the failed evidence is never modified. This checks capture structure and the
recorded capture/filter/parser configuration, not a new network experiment.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import math
import struct
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz"
EXPECTED_ARCHIVE_SHA256 = "1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-attempt3-pcap-fragment-archive-audit-v2-20260923.json"
PCAP_MEMBER = "data/capture/qualification.pcap"
RELAY_MEMBER = "data/relay/relay-ledger.jsonl"
RUNNER_MEMBER = "linux/run-host-once.sh"
DECODER_MEMBER = "common/pcap_evidence.py"
EXTERNAL_PORT = 46071
ASSUMED_MTU = 1500


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_pcap(raw):
    if len(raw) < 24:
        raise ValueError("pcap shorter than global header")
    magic = raw[:4]
    if magic == b"\xd4\xc3\xb2\xa1":
        endian = "<"
    elif magic == b"\xa1\xb2\xc3\xd4":
        endian = ">"
    elif magic == b"\x4d\x3c\xb2\xa1":
        endian = "<"
    elif magic == b"\xa1\xb2\x3c\x4d":
        endian = ">"
    else:
        raise ValueError("unsupported PCAP magic: " + magic.hex())

    major, minor = struct.unpack_from(endian + "HH", raw, 4)
    snaplen, linktype = struct.unpack_from(endian + "II", raw, 16)
    packets = []
    offset = 24
    truncated_records = 0
    record_index = 0
    while offset < len(raw):
        if offset + 16 > len(raw):
            raise ValueError("truncated PCAP record header at index {}".format(record_index))
        sec, fraction, included, original = struct.unpack_from(endian + "IIII", raw, offset)
        offset += 16
        if offset + included > len(raw):
            raise ValueError("truncated PCAP record bytes at index {}".format(record_index))
        frame = raw[offset:offset + included]
        offset += included
        if included < original:
            truncated_records += 1

        if linktype != 113 or len(frame) < 16:
            record_index += 1
            continue
        ether_type = struct.unpack_from("!H", frame, 14)[0]
        if ether_type != 0x0800:
            record_index += 1
            continue
        ip = frame[16:]
        if len(ip) < 20 or ip[0] >> 4 != 4:
            record_index += 1
            continue
        ihl = (ip[0] & 0x0f) * 4
        if ihl < 20 or len(ip) < ihl:
            raise ValueError("invalid IPv4 header at PCAP index {}".format(record_index))
        total_length = struct.unpack_from("!H", ip, 2)[0]
        ip_id = struct.unpack_from("!H", ip, 4)[0]
        flags_offset = struct.unpack_from("!H", ip, 6)[0]
        proto = ip[9]
        fragment_offset = flags_offset & 0x1fff
        more_fragments = bool(flags_offset & 0x2000)
        source = ".".join(str(value) for value in ip[12:16])
        destination = ".".join(str(value) for value in ip[16:20])
        udp_length = None
        source_port = None
        destination_port = None
        if proto == 17 and fragment_offset == 0 and len(ip) >= ihl + 8:
            source_port, destination_port, udp_length = struct.unpack_from("!HHH", ip, ihl)
        packets.append({
            "pcapIndex": record_index,
            "timestampSeconds": sec,
            "timestampFraction": fraction,
            "capturedLength": included,
            "originalLength": original,
            "sourceIp": source,
            "destinationIp": destination,
            "ipId": ip_id,
            "ipHeaderLength": ihl,
            "ipTotalLength": total_length,
            "protocol": proto,
            "fragmentOffsetUnits": fragment_offset,
            "moreFragments": more_fragments,
            "udpSourcePort": source_port,
            "udpDestinationPort": destination_port,
            "udpDatagramLength": udp_length,
        })
        record_index += 1

    return {
        "version": [major, minor],
        "snaplen": snaplen,
        "linkType": linktype,
        "recordCount": record_index,
        "truncatedRecordCount": truncated_records,
        "packets": packets,
    }


def parse_tcpdump_counts(raw):
    text = raw.decode("utf-8", "replace")
    counts = {}
    for label, key in (("packets captured", "captured"),
                       ("packets received by filter", "received"),
                       ("packets dropped by kernel", "dropped")):
        found = []
        for line in text.splitlines():
            fields = line.strip().split()
            if len(fields) >= 2 and " ".join(fields[1:]) == label:
                try:
                    found.append(int(fields[0]))
                except ValueError:
                    pass
        counts[key] = found[-1] if found else None
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", default=str(ARCHIVE))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT),
                        help="new result path; existing paths are refused")
    args = parser.parse_args(argv)
    archive_path = Path(args.archive).resolve()
    output_path = Path(args.output).resolve()
    if output_path.exists():
        raise SystemExit("refusing to overwrite result: " + str(output_path))
    if not archive_path.is_file():
        raise SystemExit("archive is missing: " + str(archive_path))

    archive_hash = sha256_file(archive_path)
    if archive_hash != EXPECTED_ARCHIVE_SHA256:
        raise SystemExit("archive SHA-256 mismatch; refusing to interpret as the registered evidence")

    with tarfile.open(str(archive_path), "r:gz") as tf:
        members = set(member.name for member in tf.getmembers())
        required = {PCAP_MEMBER, RELAY_MEMBER, RUNNER_MEMBER, DECODER_MEMBER,
                    "data/capture/tcpdump.log", "data/capture/capture-summary.json"}
        missing = sorted(required - members)
        if missing:
            raise SystemExit("required archive members missing: " + ", ".join(missing))
        pcap_raw = tf.extractfile(PCAP_MEMBER).read()
        relay_raw = tf.extractfile(RELAY_MEMBER).read()
        runner_raw = tf.extractfile(RUNNER_MEMBER).read()
        decoder_raw = tf.extractfile(DECODER_MEMBER).read()
        tcpdump_raw = tf.extractfile("data/capture/tcpdump.log").read()
        summary = json.loads(tf.extractfile("data/capture/capture-summary.json").read().decode("utf-8"))
        success_marker_present = "data/HOST-SUCCESS" in members
        failure_marker_present = "data/HOST-FAILURE" in members

    pcap = parse_pcap(pcap_raw)
    packets = pcap["packets"]
    fragments = [packet for packet in packets
                 if packet["moreFragments"] or packet["fragmentOffsetUnits"] > 0]
    first_fragments = [packet for packet in fragments if packet["fragmentOffsetUnits"] == 0]
    noninitial_fragments = [packet for packet in fragments if packet["fragmentOffsetUnits"] > 0]

    relay_events = []
    for line in relay_raw.decode("utf-8").splitlines():
        if line.strip():
            relay_events.append(json.loads(line))
    relay_payload_index = defaultdict(list)
    for event in relay_events:
        if isinstance(event.get("payloadBytes"), int) and event.get("direction"):
            relay_payload_index[(event["direction"], event["payloadBytes"])].append(event)

    fragment_details = []
    relay_correlations = []
    for packet in first_fragments:
        udp_length = packet["udpDatagramLength"]
        if udp_length is None:
            raise AssertionError("first fragment lacks a complete UDP header")
        app_length = udp_length - 8
        max_fragment_payload = ASSUMED_MTU - packet["ipHeaderLength"]
        expected_fragments = int(math.ceil(float(udp_length) / max_fragment_payload))
        client_to_server = packet["udpDestinationPort"] == EXTERNAL_PORT
        if client_to_server:
            direction = "CLIENT_TO_SERVER"
            event_type = "RELAY_EXTERNAL_INGRESS"
        else:
            direction = "SERVER_TO_CLIENT"
            event_type = "RELAY_BACKEND_INGRESS"
        matches = [event for event in relay_payload_index.get((direction, app_length), [])
                   if event.get("event") == event_type]
        detail = {
            "pcapIndex": packet["pcapIndex"],
            "ipId": packet["ipId"],
            "sourceIp": packet["sourceIp"],
            "destinationIp": packet["destinationIp"],
            "sourcePort": packet["udpSourcePort"],
            "destinationPort": packet["udpDestinationPort"],
            "ipTotalLength": packet["ipTotalLength"],
            "udpDatagramLength": udp_length,
            "applicationPayloadLength": app_length,
            "expectedFragmentCountAtAssumedMtu": expected_fragments,
            "missingContinuationLowerBound": max(0, expected_fragments - 1),
        }
        fragment_details.append(detail)
        relay_correlations.append({
            "pcapIndex": packet["pcapIndex"],
            "direction": direction,
            "applicationPayloadLength": app_length,
            "matchingRelayIngressEventCount": len(matches),
            "matchingRelayIngressEvents": [
                {"event": event_type, "recordIndex": event.get("recordIndex"),
                 "payloadSha256": event.get("payloadSha256"), "trialId": event.get("trialId")}
                for event in matches
            ],
        })

    runner_text = runner_raw.decode("utf-8", "replace")
    decoder_text = decoder_raw.decode("utf-8", "replace")
    tcpdump_counts = parse_tcpdump_counts(tcpdump_raw)
    filter_is_udp_port = "'udp port 46071'" in runner_text
    parser_rejects_fragments = "fragmented-ipv4" in decoder_text
    result = {
        "study": "RDINP V3-B0 Attempt 3 preserved-PCAP archive audit",
        "status": "PASS_ARCHIVE_PCAP_STRUCTURE_REPRODUCED_NOT_HOST_RECOVERY",
        "archive": {
            "path": str(archive_path),
            "sha256": archive_hash,
            "expectedSha256Matched": archive_hash == EXPECTED_ARCHIVE_SHA256,
        },
        "capture": {
            "pcapBytes": len(pcap_raw),
            "pcapVersion": pcap["version"],
            "linkType": pcap["linkType"],
            "recordCount": pcap["recordCount"],
            "truncatedRecordCount": pcap["truncatedRecordCount"],
            "tcpdumpCounters": tcpdump_counts,
            "captureSummary": summary,
            "captureFilterIsUdpPort46071": filter_is_udp_port,
            "strictDecoderRejectsIPv4Fragments": parser_rejects_fragments,
            "fragmentRecordCount": len(fragments),
            "firstFragmentRecordCount": len(first_fragments),
            "nonInitialFragmentRecordCount": len(noninitial_fragments),
            "firstFragmentPcapIndexes": [packet["pcapIndex"] for packet in first_fragments],
            "firstFragmentsAllHaveIpTotalLength1500": all(packet["ipTotalLength"] == 1500 for packet in first_fragments),
            "assumedMtuBytesForLowerBound": ASSUMED_MTU,
            "expectedFragmentsAtAssumedMtuTotal": sum(item["expectedFragmentCountAtAssumedMtu"] for item in fragment_details),
            "minimumMissingContinuationFragments": sum(item["missingContinuationLowerBound"] for item in fragment_details),
            "fragments": fragment_details,
        },
        "relayLengthCrosscheck": {
            "matchedAllFirstFragmentUdpPayloadLengths": all(item["matchingRelayIngressEventCount"] >= 1 for item in relay_correlations),
            "correlations": relay_correlations,
            "note": "Length and direction correlate the initial fragment's UDP length field to relay ingress records; continuation bytes are absent, so full payload hashes cannot be recomputed from this PCAP."
        },
        "hostRunMarkers": {
            "hostSuccessPresent": success_marker_present,
            "hostFailurePresent": failure_marker_present,
            "qualificationClaimSupported": False,
        },
        "checks": {
            "archiveHashMatchesRegisteredFailureArchive": archive_hash == EXPECTED_ARCHIVE_SHA256,
            "pcapHas204Records": pcap["recordCount"] == 204,
            "allCapturedRecordsUntruncated": pcap["truncatedRecordCount"] == 0,
            "tcpdumpCountersAre204Captured204ReceivedZeroDropped": tcpdump_counts == {"captured": 204, "received": 204, "dropped": 0},
            "sixFirstFragmentsAtExpectedIndexes": [packet["pcapIndex"] for packet in first_fragments] == [52, 53, 118, 119, 190, 191],
            "noContinuationFragmentsInCapture": len(noninitial_fragments) == 0,
            "udpPortCaptureFilterConfirmed": filter_is_udp_port,
            "strictDecoderFragmentRejectionConfirmed": parser_rejects_fragments,
            "captureContainsExactlySixFragments": len(fragments) == 6,
            "allSixDatagramLengthsCorrelateToRelayIngress": all(item["matchingRelayIngressEventCount"] >= 1 for item in relay_correlations),
            "captureSummaryCorrectlyFailsAtFirstFragment": (
                summary.get("valid") is False
                and "pcap-packet-52:fragmented-ipv4" in summary.get("errors", [])
            ),
            "noHostSuccessOrFailureMarker": not success_marker_present and not failure_marker_present,
        },
        "limits": [
            "This validates preserved files only; no host process or server was contacted.",
            "The 38-fragment/32-missing-continuation calculation is conditional on MTU 1500 and the observed IPv4 header lengths.",
            "tcpdump's captured/received counters count packets matching the configured filter, not all IP fragments on the interface.",
            "A present client completion is not sufficient for host qualification when strict capture completeness and HOST-SUCCESS are absent."
        ],
        "checkerSha256": sha256_file(Path(__file__)),
    }
    if not all(result["checks"].values()):
        raise AssertionError("archive audit checks failed: {}".format(result["checks"]))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(str(output_path), "x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    except FileExistsError:
        raise SystemExit("refusing to overwrite result: " + str(output_path))
    print(json.dumps({
        "status": result["status"],
        "result": str(output_path),
        "pcapRecords": pcap["recordCount"],
        "fragmentRecords": len(fragments),
        "nonInitialFragments": len(noninitial_fragments),
        "expectedFragmentsAtMtu1500": result["capture"]["expectedFragmentsAtAssumedMtuTotal"],
        "missingContinuationLowerBound": result["capture"]["minimumMissingContinuationFragments"],
        "checksPassed": sum(1 for value in result["checks"].values() if value),
        "checksTotal": len(result["checks"]),
        "checkerSha256": result["checkerSha256"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
