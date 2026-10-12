#!/usr/bin/env python3
"""Unfrozen router for v3b2 finalize requests sharing the legacy UDP socket."""
from __future__ import print_function

from rdinp_v3b2_datagram_endpoint import REQUEST_RESPONSE_TYPES


PROTOCOL = "6G-RDINP"
VERSION = "clock-implementation-qualification-v3b2"


class V3B2FinalizeRouter(object):
    """Dispatch only v3b2 finalize request envelopes to the v3b2 endpoint.

    The legacy server must call ``dispatch`` after JSON decoding but before its
    legacy version check. ``None`` means the message is not for this router and
    should continue to the old protocol path; a dictionary result means the
    datagram was consumed. The supplied sender is invoked in payload order so
    the endpoint's three ACK datagrams remain contiguous in the single-threaded
    receive loop.
    """

    def __init__(self, endpoint):
        if not hasattr(endpoint, "process_datagram"):
            raise TypeError("endpoint must expose process_datagram")
        self.endpoint = endpoint

    @staticmethod
    def matches(message):
        return bool(
            isinstance(message, dict) and
            message.get("protocol") == PROTOCOL and
            message.get("version") == VERSION and
            message.get("type") in REQUEST_RESPONSE_TYPES
        )

    def dispatch(self, payload, message, peer, send_datagram, now_ns):
        if not self.matches(message):
            return None
        result = self.endpoint.process_datagram(payload, now_ns)
        for response_payload in result["responsePayloads"]:
            send_datagram(response_payload, peer)
        return result
