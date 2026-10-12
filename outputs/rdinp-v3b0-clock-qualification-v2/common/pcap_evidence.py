#!/usr/bin/env python3
from __future__ import print_function

"""Strict classic-PCAP decoder used by the V3-B0 evidence validator.

The decoder intentionally supports only the capture shapes authorized by the
study: Ethernet, Linux cooked v1 and Linux cooked v2 carrying unfragmented
IPv4/UDP.  It returns exact UDP payload bytes and their SHA-256 values so the
validator can compare capture and relay-ledger multisets without trusting JSON
set projections.
"""

import collections
import hashlib
import json
import re
import socket
import struct


ETHERNET = 1
LINUX_SLL = 113
LINUX_SLL2 = 276
SUPPORTED_LINK_TYPES = (ETHERNET, LINUX_SLL, LINUX_SLL2)


def _reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def _error(errors, value):
    if errors is not None:
        errors.append(value)


def _ipv4_offset_and_type(packet, link_type):
    if link_type == ETHERNET:
        if len(packet) < 14:
            raise ValueError("short-ethernet")
        offset = 14
        ether_type = struct.unpack("!H", packet[12:14])[0]
        # Accept one or more standard 802.1Q/802.1ad VLAN tags.
        while ether_type in (0x8100, 0x88A8, 0x9100):
            if len(packet) < offset + 4:
                raise ValueError("short-vlan")
            ether_type = struct.unpack("!H", packet[offset + 2:offset + 4])[0]
            offset += 4
        return offset, ether_type
    if link_type == LINUX_SLL:
        if len(packet) < 16:
            raise ValueError("short-linux-sll")
        return 16, struct.unpack("!H", packet[14:16])[0]
    if link_type == LINUX_SLL2:
        if len(packet) < 20:
            raise ValueError("short-linux-sll2")
        return 20, struct.unpack("!H", packet[0:2])[0]
    raise ValueError("unsupported-link-type:%d" % link_type)


def _decode_udp(packet, link_type):
    ip_offset, ether_type = _ipv4_offset_and_type(packet, link_type)
    if ether_type != 0x0800:
        raise ValueError("non-ipv4-ether-type:%04x" % ether_type)
    if len(packet) < ip_offset + 20:
        raise ValueError("short-ipv4")
    version_ihl = packet[ip_offset]
    version = version_ihl >> 4
    ihl = (version_ihl & 0x0F) * 4
    if version != 4 or ihl < 20:
        raise ValueError("invalid-ipv4-header")
    if len(packet) < ip_offset + ihl:
        raise ValueError("truncated-ipv4-options")
    total_length = struct.unpack("!H", packet[ip_offset + 2:ip_offset + 4])[0]
    if total_length < ihl + 8:
        raise ValueError("invalid-ipv4-length")
    if len(packet) < ip_offset + total_length:
        raise ValueError("truncated-ipv4-payload")
    flags_fragment = struct.unpack(
        "!H", packet[ip_offset + 6:ip_offset + 8])[0]
    if (flags_fragment & 0x1FFF) != 0 or (flags_fragment & 0x2000) != 0:
        raise ValueError("fragmented-ipv4")
    if packet[ip_offset + 9] != 17:
        raise ValueError("non-udp-ipv4")

    udp_offset = ip_offset + ihl
    source_port, destination_port, udp_length = struct.unpack(
        "!HHH", packet[udp_offset:udp_offset + 6])
    if udp_length < 8 or udp_length != total_length - ihl:
        raise ValueError("invalid-udp-length")
    payload_start = udp_offset + 8
    payload_end = udp_offset + udp_length
    if payload_end > len(packet):
        raise ValueError("truncated-udp-payload")
    return {
        "sourceIp": socket.inet_ntoa(packet[ip_offset + 12:ip_offset + 16]),
        "destinationIp": socket.inet_ntoa(packet[ip_offset + 16:ip_offset + 20]),
        "sourcePort": source_port,
        "destinationPort": destination_port,
        "udpLength": udp_length,
        "payload": packet[payload_start:payload_end],
    }


def parse_pcap(path, errors=None, external_port=None):
    """Parse a classic PCAP and return strict IPv4/UDP evidence records.

    If ``external_port`` is supplied, every packet must have that port as one
    endpoint.  Unexpected packets are rejected rather than silently filtered,
    preserving the meaning of an exact tcpdump capture gate.
    """

    if (external_port is not None and
            (not isinstance(external_port, int) or
             isinstance(external_port, bool) or
             not 1 <= external_port <= 65535)):
        _error(errors, "pcap-invalid-external-port")
        return []

    try:
        raw = path.read_bytes()
    except (IOError, OSError) as exc:
        _error(errors, "pcap-read:%s" % exc)
        return []
    if len(raw) < 24:
        _error(errors, "pcap-header")
        return []

    magic = raw[:4]
    formats = {
        b"\xd4\xc3\xb2\xa1": ("<", 1000),
        b"\xa1\xb2\xc3\xd4": (">", 1000),
        b"\x4d\x3c\xb2\xa1": ("<", 1),
        b"\xa1\xb2\x3c\x4d": (">", 1),
    }
    if magic not in formats:
        _error(errors, "pcap-magic")
        return []
    endian, fractional_multiplier = formats[magic]
    fractional_limit = 1000000000 // fractional_multiplier
    major, minor = struct.unpack(endian + "HH", raw[4:8])
    if (major, minor) != (2, 4):
        _error(errors, "pcap-version:%d.%d" % (major, minor))
        return []
    snaplen, link_type = struct.unpack(endian + "II", raw[16:24])
    if snaplen == 0:
        _error(errors, "pcap-zero-snaplen")
        return []
    if link_type not in SUPPORTED_LINK_TYPES:
        _error(errors, "pcap-link-type:%d" % link_type)
        return []

    records = []
    offset = 24
    packet_index = 0
    while offset < len(raw):
        if len(raw) - offset < 16:
            _error(errors, "pcap-truncated-record-header:%d" % packet_index)
            return []
        seconds, fraction, included, original = struct.unpack(
            endian + "IIII", raw[offset:offset + 16])
        offset += 16
        if fraction >= fractional_limit:
            _error(errors, "pcap-invalid-timestamp:%d" % packet_index)
            return []
        if included > snaplen or included > original:
            _error(errors, "pcap-invalid-record-length:%d" % packet_index)
            return []
        if included != original:
            _error(errors, "pcap-truncated-capture:%d" % packet_index)
            return []
        if len(raw) - offset < included:
            _error(errors, "pcap-truncated-record:%d" % packet_index)
            return []
        packet = raw[offset:offset + included]
        offset += included
        try:
            record = _decode_udp(packet, link_type)
        except (ValueError, struct.error) as exc:
            _error(errors, "pcap-packet-%d:%s" % (packet_index, exc))
            return []
        if (external_port is not None and
                record["sourcePort"] != external_port and
                record["destinationPort"] != external_port):
            _error(errors, "pcap-unexpected-port:%d" % packet_index)
            return []
        payload = record.pop("payload")
        try:
            message = json.loads(payload.decode("utf-8"), parse_constant=_reject_nonfinite)
            if not isinstance(message, dict):
                raise ValueError("payload-not-object")
        except (ValueError, UnicodeDecodeError) as exc:
            _error(errors, "pcap-payload-json-%d:%s" %
                   (packet_index, exc))
            return []
        record.update({
            "packetIndex": packet_index,
            "timestampNs": seconds * 1000000000 +
            fraction * fractional_multiplier,
            "includedBytes": included,
            "originalBytes": original,
            "linkType": link_type,
            "payloadBytes": len(payload),
            "payloadSha256": hashlib.sha256(payload).hexdigest(),
            "message": message,
        })
        records.append(record)
        packet_index += 1
    return records


def payload_sha256_multiset(records):
    return collections.Counter(item["payloadSha256"] for item in records)


def message_identity_multiset(records):
    """Return an exact multiset of the identity carried by captured JSON."""

    return collections.Counter(
        (item["message"].get("studyRunId"),
         item["message"].get("trialId"),
         item["message"].get("probeId"),
         item["message"].get("type"),
         item["message"].get("sequence"),
         item["message"].get("attempt"),
         item["message"].get("controlAttempt"),
         item["payloadSha256"])
        for item in records)


def parse_tcpdump_log(path, errors=None):
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (IOError, OSError) as exc:
        _error(errors, "tcpdump-read:%s" % exc)
        return {"captured": None, "received": None, "dropped": None,
                "receivedMinusCaptured": None}
    patterns = {
        "captured": r"(?m)^\s*(\d+)\s+packets? captured\s*$",
        "received": r"(?m)^\s*(\d+)\s+packets? received by filter\s*$",
        "dropped": r"(?m)^\s*(\d+)\s+packets? dropped by kernel\s*$",
    }
    result = {}
    for name, pattern in patterns.items():
        matches = re.findall(pattern, text)
        if len(matches) != 1:
            _error(errors, "tcpdump-%s-count:%d" % (name, len(matches)))
            result[name] = None
        else:
            result[name] = int(matches[0])
    if result["captured"] is None or result["received"] is None:
        result["receivedMinusCaptured"] = None
    else:
        result["receivedMinusCaptured"] = (
            result["received"] - result["captured"])
    return result
