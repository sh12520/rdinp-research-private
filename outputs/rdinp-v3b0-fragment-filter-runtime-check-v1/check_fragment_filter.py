#!/usr/bin/env python3
"""Offline tcpdump BPF check for the RDINP V3-B0 candidate fragment filter.

Python 3.6+, standard library only. No sockets, namespaces, sudo, or live capture.
The generated PCAP uses Linux cooked SLL (DLT_LINUX_SLL, 113), matching the
known tcpdump 4.9.3 `-i any` capture link type on the target Ubuntu host.
"""
from __future__ import print_function

import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile


FILTER = (
    "ip proto 17 and (udp port 46071 or udp port 46072 or "
    "(ip[6:2] & 0x1fff != 0))"
)
DLT_LINUX_SLL = 113
EXPECTED_IDS = [0x6001, 0x6002, 0x6003, 0x6003, 0x6003]
ALL_IDS = [0x6001, 0x6002, 0x6003, 0x6003, 0x6003, 0x6006, 0x6007]


def checksum(data):
    if len(data) % 2:
        data += b"\x00"
    total = 0
    for index in range(0, len(data), 2):
        total += (data[index] << 8) + data[index + 1]
        total = (total & 0xffff) + (total >> 16)
    return (~total) & 0xffff


def ipv4_packet(identification, protocol, offset, more_fragments, payload):
    flags_offset = (0x2000 if more_fragments else 0) | offset
    header = struct.pack(
        "!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), identification,
        flags_offset, 64, protocol, 0,
        struct.pack("!I", 0x0a000001), struct.pack("!I", 0x0a000002),
    )
    header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
    return header + payload


def udp_payload(source_port, destination_port, payload=b"test"):
    udp_length = 8 + len(payload)
    return struct.pack("!HHHH", source_port, destination_port, udp_length, 0) + payload


def sll_frame(ip_packet):
    # Linux cooked v1 header: packet type, ARPHRD, address length, 8-byte
    # hardware address, then IPv4 EtherType. This is the DLT for old `-i any`.
    address = b"\x02\x00\x00\x00\x00\x01\x00\x00"
    return struct.pack("!HHH8sH", 0, 1, 6, address, 0x0800) + ip_packet


def fixture_frames():
    regular_46071 = ipv4_packet(0x6001, 17, 0, False, udp_payload(53000, 46071))
    regular_46072 = ipv4_packet(0x6002, 17, 0, False, udp_payload(53001, 46072))

    # One 32-byte UDP datagram split into 16 + 8 + 8 IP payload bytes.
    full_udp = struct.pack("!HHHH", 53002, 46071, 32, 0)
    first = ipv4_packet(0x6003, 17, 0, True, full_udp + b"ABCDEFGH")
    middle = ipv4_packet(0x6003, 17, 2, True, b"IJKLMNOP")
    last = ipv4_packet(0x6003, 17, 3, False, b"QRSTUVWX")

    unrelated_udp = ipv4_packet(0x6006, 17, 0, False, udp_payload(53003, 9999))
    unrelated_tcp_fragment = ipv4_packet(0x6007, 6, 1, True, b"abcdefgh")
    return [sll_frame(packet) for packet in (
        regular_46071, regular_46072, first, middle, last,
        unrelated_udp, unrelated_tcp_fragment,
    )]


def write_fixture(path, frames):
    with open(path, "wb") as destination:
        destination.write(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0,
                                      65535, DLT_LINUX_SLL))
        for index, frame in enumerate(frames):
            destination.write(struct.pack("<IIII", 1, index * 1000,
                                          len(frame), len(frame)))
            destination.write(frame)


def parse_fixture(path):
    with open(path, "rb") as source:
        raw = source.read()
    if len(raw) < 24 or raw[:4] != b"\xd4\xc3\xb2\xa1":
        raise ValueError("generated file is not a little-endian classic PCAP")
    linktype = struct.unpack_from("<I", raw, 20)[0]
    if linktype != DLT_LINUX_SLL:
        raise ValueError("generated PCAP is not Linux cooked SLL")
    offset = 24
    ids = []
    fragments = []
    first_fragment_udp_ports = []
    while offset < len(raw):
        if offset + 16 > len(raw):
            raise ValueError("truncated PCAP record header")
        captured, original = struct.unpack_from("<II", raw, offset + 8)
        offset += 16
        if captured != original or offset + captured > len(raw):
            raise ValueError("truncated or snaplen-clipped fixture frame")
        frame = raw[offset:offset + captured]
        offset += captured
        if len(frame) < 36 or struct.unpack_from("!H", frame, 14)[0] != 0x0800:
            raise ValueError("fixture record is not SLL + IPv4")
        ip = frame[16:]
        if ip[0] >> 4 != 4 or len(ip) < 20:
            raise ValueError("fixture record has an invalid IPv4 header")
        total_length = struct.unpack_from("!H", ip, 2)[0]
        if total_length != len(ip) or checksum(ip[:20]) != 0:
            raise ValueError("fixture IPv4 length/checksum is invalid")
        identification = struct.unpack_from("!H", ip, 4)[0]
        flags_offset = struct.unpack_from("!H", ip, 6)[0]
        ids.append(identification)
        if ip[9] == 17 and (flags_offset & 0x1fff) == 0 and len(ip) >= 24:
            first_fragment_udp_ports.append({
                "id": identification,
                "destinationPort": struct.unpack_from("!H", ip, 22)[0],
            })
        fragments.append({
            "id": identification,
            "offsetUnits": flags_offset & 0x1fff,
            "moreFragments": bool(flags_offset & 0x2000),
            "protocol": ip[9],
        })
    if offset != len(raw):
        raise ValueError("PCAP record traversal did not end at EOF")
    return ids, fragments, first_fragment_udp_ports


def build_fixture(directory):
    path = os.path.join(directory, "fragment-filter-test.pcap")
    frames = fixture_frames()
    write_fixture(path, frames)
    ids, fragments, first_fragment_udp_ports = parse_fixture(path)
    if ids != ALL_IDS or len(fragments) != 7:
        raise ValueError("generated fixture does not contain the expected seven records")
    expected_ports = [
        {"id": 0x6001, "destinationPort": 46071},
        {"id": 0x6002, "destinationPort": 46072},
        {"id": 0x6003, "destinationPort": 46071},
        {"id": 0x6006, "destinationPort": 9999},
    ]
    if first_fragment_udp_ports != expected_ports:
        raise ValueError("generated UDP destination ports differ: %r" % first_fragment_udp_ports)
    return path, ids, fragments, first_fragment_udp_ports


def run_tcpdump(tcpdump, arguments):
    process = subprocess.Popen(
        [tcpdump] + arguments, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, universal_newlines=True,
    )
    stdout, stderr = process.communicate()
    if process.returncode != 0:
        raise RuntimeError("tcpdump exited %d: %s" %
                           (process.returncode, (stderr or stdout).strip()))
    return stdout, stderr


def self_test_build():
    with tempfile.TemporaryDirectory(prefix="rdinp-v3b0-filter-selftest-") as directory:
        path, ids, fragments, ports = build_fixture(directory)
        return {
            "status": "PASS_SYNTHETIC_PCAP_BUILDER",
            "pcapBytes": os.path.getsize(path),
            "linkType": DLT_LINUX_SLL,
            "recordCount": len(ids),
            "identificationIds": ids,
            "firstFragmentUdpDestinationPorts": ports,
            "fragmentRecords": [record for record in fragments
                                if record["offsetUnits"] != 0 or record["moreFragments"]],
            "fixtureSha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
            "expectedMatchingIds": EXPECTED_IDS,
            "scope": "local byte-generation and PCAP-structure test only; tcpdump not invoked",
        }


def run_check():
    if platform.system() != "Linux":
        raise RuntimeError("run this target-runtime check on Linux; use --self-test-build elsewhere")
    tcpdump = shutil.which("tcpdump")
    if not tcpdump:
        raise RuntimeError("tcpdump is not on PATH")
    version, _ = run_tcpdump(tcpdump, ["--version"])
    with tempfile.TemporaryDirectory(prefix="rdinp-v3b0-filter-check-") as directory:
        pcap_path, ids, fragments, ports = build_fixture(directory)
        compiled, compile_stderr = run_tcpdump(tcpdump, ["-d", "-r", pcap_path, FILTER])
        if not compiled.strip():
            raise RuntimeError("tcpdump returned no compiled BPF program")
        listing, listing_stderr = run_tcpdump(
            tcpdump, ["-nn", "-tt", "-vvv", "-r", pcap_path, FILTER]
        )
        matched_ids = [int(value) for value in re.findall(r"\bid\s+(\d+),", listing)]
        if matched_ids != EXPECTED_IDS:
            raise RuntimeError("filter match IDs differ: expected %r, got %r; output=%r" %
                               (EXPECTED_IDS, matched_ids, listing))
        return {
            "status": "PASS_OFFLINE_TARGET_TCPDUMP_FILTER_CHECK",
            "tcpdumpPath": tcpdump,
            "tcpdumpVersion": version.strip(),
            "filter": FILTER,
            "compiledBpfLineCount": len(compiled.splitlines()),
            "inputLinkType": "LINUX_SLL",
            "inputRecordCount": len(ids),
            "matchedRecordCount": len(matched_ids),
            "matchedIds": matched_ids,
            "firstFragmentUdpDestinationPorts": ports,
            "expectedMatchedIds": EXPECTED_IDS,
            "expectedExcludedIds": [0x6006, 0x6007],
            "fixtureSha256": hashlib.sha256(open(pcap_path, "rb").read()).hexdigest(),
            "scope": "offline synthetic PCAP only; no socket, live capture, namespace, sudo, or formal trial",
        }


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test-build":
        result = self_test_build()
    elif len(sys.argv) == 1:
        result = run_check()
    else:
        sys.stderr.write("usage: python3 check_fragment_filter.py [--self-test-build]\n")
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, RuntimeError, struct.error) as error:
        sys.stderr.write("fragment-filter check failed: %s\n" % error)
        sys.exit(1)
