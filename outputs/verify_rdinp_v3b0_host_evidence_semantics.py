#!/usr/bin/env python3
"""Dependency-free semantic verifier for the RDINP V3-B0 host evidence draft.

Schema validation is a separate gate. This verifier checks event-chain,
ordering, process/PID, capture-counter, cleanup, and terminal-state invariants.
The built-in self-test uses synthetic evidence and is not a host-run result.
Compatible with Python 3.6+.
"""
from __future__ import print_function

import argparse
import copy
import hashlib
import json
import pathlib
import re
import sys


ZERO_HASH = "0" * 64
EXPECTED_TRIALS = 3
EXPECTED_PORTS = [46071, 46072]
EXPECTED_CAPTURE_FILTER_PROFILE = "IPV4_UDP_PORTS_PLUS_NONINITIAL_FRAGMENTS_V1"
EXPECTED_CAPTURE_FILTER = (
    "ip proto 17 and (udp port 46071 or udp port 46072 or "
    "(ip[6:2] & 0x1fff != 0))"
)
EXPECTED_PCAP_FRAGMENT_POLICY = (
    "CAPTURE_NONINITIAL_IPV4_UDP_FRAGMENTS_AND_REJECT_FRAGMENTED_TRIAL"
)
SYNTHETIC_NAMESPACES = ["selftest-client", "selftest-relay", "selftest-server"]
EVENT_TYPES = (
    "PORT_GATE_PASSED", "NAMESPACES_READY", "CAPTURE_STARTED",
    "PROCESS_READY", "CLIENT_MATRIX_COMPLETE", "PROCESS_EXITED",
    "CAPTURE_DRAINED", "CAPTURE_EXITED", "NAMESPACES_REMOVED",
    "HOST_SUCCESS", "HOST_FAILURE",
)
HOST_FAILURE_CODES = (
    "PORT_GATE_FAILED", "NAMESPACE_SETUP_FAILED", "CAPTURE_READINESS_TIMEOUT",
    "SERVER_READINESS_TIMEOUT", "RELAY_READINESS_TIMEOUT", "CLIENT_TIMEOUT",
    "SERVER_EXIT_NONZERO", "RELAY_EXIT_NONZERO", "CAPTURE_DRAIN_TIMEOUT",
    "CAPTURE_PROCESS_REMAINS", "CAPTURE_COUNTER_MISMATCH", "PCAP_EMPTY",
    "PCAP_FRAGMENT_PRESENT", "NAMESPACE_CLEANUP_FAILED", "DEADLINE_EXCEEDED",
    "OBSERVATION_WINDOW_MISSED", "LOCAL_SCHEDULER_OVERRUN",
    "CLIENT_VALIDATION_FAILED", "EVIDENCE_INCOMPLETE", "INTERNAL_ERROR",
)
SCHEMA_PATH = pathlib.Path(__file__).resolve().parent / "rdinp-v3b0-clock-qualification-v3-host-run-evidence.schema.json"


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def is_sha256(value):
    return isinstance(value, str) and re.match(r"^[0-9a-f]{64}$", value) is not None


def ns_value(value, label, errors):
    if not isinstance(value, str) or re.match(r"^(0|[1-9][0-9]{0,19})$", value) is None:
        errors.append(label + ": invalid decimal nanoseconds")
        return None
    return int(value)


def validate_hash_chain(evidence, errors):
    events = evidence.get("events")
    if not isinstance(events, list) or not events:
        errors.append("events: expected a nonempty array")
        return
    previous = ZERO_HASH
    prior_time = None
    start_time = ns_value(evidence.get("startedMonotonicNs"), "startedMonotonicNs", errors)
    finish_time = ns_value(evidence.get("finishedMonotonicNs"), "finishedMonotonicNs", errors)
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            errors.append("events[%d]: not an object" % index)
            continue
        if event.get("sequence") != index:
            errors.append("events[%d]: sequence is not contiguous" % index)
        current_time = ns_value(event.get("atMonotonicNs"),
                                "events[%d].atMonotonicNs" % index, errors)
        if current_time is not None:
            if prior_time is not None and current_time < prior_time:
                errors.append("events[%d]: host monotonic time decreased" % index)
            if start_time is not None and current_time < start_time:
                errors.append("events[%d]: precedes host start" % index)
            if finish_time is not None and current_time > finish_time:
                errors.append("events[%d]: follows host finish" % index)
            prior_time = current_time
        if event.get("previousRecordSha256") != previous:
            errors.append("events[%d]: previous-record hash mismatch" % index)
        claimed = event.get("recordSha256")
        if not is_sha256(claimed):
            errors.append("events[%d]: invalid recordSha256" % index)
            previous = claimed if isinstance(claimed, str) else ""
            continue
        preimage = dict(event)
        preimage.pop("recordSha256", None)
        actual = sha256_bytes(canonical_bytes(preimage))
        if claimed != actual:
            errors.append("events[%d]: record hash mismatch" % index)
        previous = claimed
    if finish_time is not None and start_time is not None and finish_time < start_time:
        errors.append("finishedMonotonicNs precedes startedMonotonicNs")
    if evidence.get("eventChainHead") != previous:
        errors.append("eventChainHead does not equal the final record hash")


def one_event(events, event_type, errors, required=True):
    matches = [event for event in events
               if isinstance(event, dict) and event.get("eventType") == event_type]
    if len(matches) > 1 or (required and len(matches) != 1):
        errors.append("%s: expected %s occurrence(s), got %d" %
                      (event_type, "one" if required else "at most one", len(matches)))
    return matches[0] if len(matches) == 1 else None


def validate_success(evidence, errors):
    events = evidence.get("events", [])
    if not isinstance(events, list):
        errors.append("events is not an array")
        return
    event_types = [event.get("eventType") for event in events if isinstance(event, dict)]
    unknown = sorted(set(event_types) - set(EVENT_TYPES))
    if unknown:
        errors.append("unknown event types: " + ",".join(unknown))
    if evidence.get("terminalState") != "HOST_SUCCESS":
        errors.append("terminalState is not HOST_SUCCESS")
    if evidence.get("errors") != []:
        errors.append("HOST_SUCCESS requires an empty errors array")
    if not event_types or event_types[-1] != "HOST_SUCCESS":
        errors.append("HOST_SUCCESS must be the final event")
    if "HOST_FAILURE" in event_types:
        errors.append("HOST_SUCCESS trace contains HOST_FAILURE")

    port = one_event(events, "PORT_GATE_PASSED", errors)
    namespaces_ready = one_event(events, "NAMESPACES_READY", errors)
    capture_started = one_event(events, "CAPTURE_STARTED", errors)
    client = one_event(events, "CLIENT_MATRIX_COMPLETE", errors)
    drained = one_event(events, "CAPTURE_DRAINED", errors)
    capture_exit = one_event(events, "CAPTURE_EXITED", errors)
    namespaces_removed = one_event(events, "NAMESPACES_REMOVED", errors)
    host_success = one_event(events, "HOST_SUCCESS", errors)
    ready_events = [event for event in events
                    if isinstance(event, dict) and event.get("eventType") == "PROCESS_READY"]
    exit_events = [event for event in events
                   if isinstance(event, dict) and event.get("eventType") == "PROCESS_EXITED"]
    ready_by_role = dict((event.get("role"), event) for event in ready_events)
    exit_by_role = dict((event.get("role"), event) for event in exit_events)
    if len(ready_events) != 2 or set(ready_by_role) != set(("SERVER", "RELAY")):
        errors.append("PROCESS_READY: require exactly one SERVER and one RELAY")
    if len(exit_events) != 2 or set(exit_by_role) != set(("SERVER", "RELAY")):
        errors.append("PROCESS_EXITED: require exactly one SERVER and one RELAY")

    order = (
        ("PORT_GATE_PASSED", port), ("NAMESPACES_READY", namespaces_ready),
        ("CAPTURE_STARTED", capture_started), ("CLIENT_MATRIX_COMPLETE", client),
        ("CAPTURE_DRAINED", drained), ("CAPTURE_EXITED", capture_exit),
        ("NAMESPACES_REMOVED", namespaces_removed), ("HOST_SUCCESS", host_success),
    )
    positions = {}
    for event_type, event in order:
        if event is not None:
            positions[event_type] = events.index(event)
    for role in ("SERVER", "RELAY"):
        ready = ready_by_role.get(role)
        exited = exit_by_role.get(role)
        if ready is not None:
            positions["PROCESS_READY_" + role] = events.index(ready)
        if exited is not None:
            positions["PROCESS_EXITED_" + role] = events.index(exited)
    required_before = {
        "NAMESPACES_READY": ["PORT_GATE_PASSED"],
        "CAPTURE_STARTED": ["NAMESPACES_READY"],
        "CLIENT_MATRIX_COMPLETE": ["CAPTURE_STARTED", "PROCESS_READY_SERVER", "PROCESS_READY_RELAY"],
        "CAPTURE_DRAINED": ["CLIENT_MATRIX_COMPLETE", "PROCESS_EXITED_SERVER", "PROCESS_EXITED_RELAY"],
        "CAPTURE_EXITED": ["CAPTURE_DRAINED"],
        "NAMESPACES_REMOVED": ["CAPTURE_EXITED"],
        "HOST_SUCCESS": ["NAMESPACES_REMOVED"],
    }
    for after, prerequisites in required_before.items():
        if after not in positions:
            continue
        for before in prerequisites:
            if before in positions and positions[before] >= positions[after]:
                errors.append("event order: %s must precede %s" % (before, after))

    if port is not None and port.get("udpPorts") != EXPECTED_PORTS:
        errors.append("port gate does not match the frozen UDP ports")
    if namespaces_ready is not None and namespaces_removed is not None:
        ready_names = namespaces_ready.get("namespaceNames")
        removed_names = namespaces_removed.get("namespaceNames")
        valid_ready = (
            isinstance(ready_names, list) and len(ready_names) == 3 and
            all(isinstance(name, str) for name in ready_names) and
            len(set(ready_names)) == 3
        )
        valid_removed = (
            isinstance(removed_names, list) and len(removed_names) == 3 and
            all(isinstance(name, str) for name in removed_names) and
            len(set(removed_names)) == 3
        )
        if not valid_ready or not valid_removed:
            errors.append("namespace setup must record three unique names")
        elif set(ready_names) != set(removed_names):
            errors.append("namespace set changed between setup and teardown")
        if namespaces_removed.get("allAbsentAfterCleanup") is not True:
            errors.append("namespace cleanup is not verified")
    if capture_started is not None:
        if capture_started.get("tcpdumpPidVerified") is not True:
            errors.append("actual tcpdump PID was not verified")
        if capture_started.get("tcpdumpArgvSource") != "LINUX_PROC_PID_CMDLINE":
            errors.append("tcpdump argv was not sourced from Linux proc cmdline")
        if capture_started.get("tcpdumpArgvPid") != capture_started.get("tcpdumpPid"):
            errors.append("observed tcpdump argv PID does not match the actual tcpdump PID")
        argv = capture_started.get("observedTcpdumpArgv")
        if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv):
            errors.append("observed tcpdump argv is not a string array")
        else:
            if not argv or argv[0].replace("\\", "/").rsplit("/", 1)[-1] != "tcpdump":
                errors.append("observed executable is not tcpdump")
            required_argv = ["--immediate-mode", "-i", "any", "-U", "-s", "0",
                             "-nn", "-w", "-"]
            if len(argv) < len(required_argv) + 2 or argv[1:1 + len(required_argv)] != required_argv:
                errors.append("observed tcpdump argv does not match required capture options")
            if not argv or argv[-1] != EXPECTED_CAPTURE_FILTER:
                errors.append("observed tcpdump argv filter differs from the registered filter")
        observed_at = ns_value(capture_started.get("tcpdumpArgvObservedMonotonicNs"),
                               "tcpdumpArgvObservedMonotonicNs", errors)
        capture_at = ns_value(capture_started.get("atMonotonicNs"),
                              "CAPTURE_STARTED.atMonotonicNs", errors)
        if observed_at is not None and capture_at is not None and observed_at < capture_at:
            errors.append("tcpdump argv observation precedes CAPTURE_STARTED")
        if capture_started.get("captureFilterProfile") != EXPECTED_CAPTURE_FILTER_PROFILE:
            errors.append("capture filter profile is not the registered fragment-inclusive profile")
        if capture_started.get("captureFilter") != EXPECTED_CAPTURE_FILTER:
            errors.append("capture filter does not include noninitial IPv4 UDP fragments")
        if capture_started.get("pcapFragmentPolicy") != EXPECTED_PCAP_FRAGMENT_POLICY:
            errors.append("PCAP fragment policy is not fail-closed")
        if capture_started.get("immediateMode") is not True:
            errors.append("capture immediate mode is not enabled")
        if capture_started.get("launcherPid") == capture_started.get("tcpdumpPid"):
            errors.append("sudo launcher PID and tcpdump PID are not distinct")
    if capture_started is not None and capture_exit is not None:
        for name in ("launcherPid", "tcpdumpPid"):
            if capture_started.get(name) != capture_exit.get(name):
                errors.append("capture PID mismatch for " + name)
        if capture_exit.get("tcpdumpSignal") != "SIGINT":
            errors.append("actual tcpdump was not stopped with SIGINT")
        if capture_exit.get("tcpdumpProcessAbsentAfterExit") is not True:
            errors.append("tcpdump remains after claimed exit")
        if capture_exit.get("launcherProcessAbsentAfterExit") is not True:
            errors.append("sudo launcher remains after claimed exit")
        if capture_exit.get("launcherExitCode") != 0 or capture_exit.get("tcpdumpExitCode") != 0:
            errors.append("capture launcher or tcpdump exited nonzero")
        if not isinstance(capture_exit.get("pcapBytes"), int) or capture_exit.get("pcapBytes") <= 24:
            errors.append("capture PCAP contains no packet records")
    if drained is not None:
        event_time = ns_value(drained.get("atMonotonicNs"), "capture drain timestamp", errors)
        deadline = ns_value(drained.get("drainDeadlineNs"), "capture drain deadline", errors)
        interval = ns_value(drained.get("sampleIntervalNs"), "capture sample interval", errors)
        if interval == 0:
            errors.append("capture drain sample interval must be positive")
        if event_time is not None and deadline is not None and event_time > deadline:
            errors.append("capture drain completed after its deadline")
        if not isinstance(drained.get("pcapBytes"), int) or drained.get("pcapBytes") <= 24:
            errors.append("capture drain produced no packet records")
        if drained.get("stablePositiveSamples") != 3:
            errors.append("capture drain did not reach three stable positive samples")
    if drained is not None and capture_exit is not None:
        if drained.get("pcapBytes") != capture_exit.get("pcapBytes"):
            errors.append("PCAP size changed after capture drain")
    if client is not None:
        if client.get("clientExitCode") != 0 or client.get("clientValid") is not True:
            errors.append("client matrix did not complete successfully")
        if client.get("expectedTrials") != EXPECTED_TRIALS or client.get("observedTrials") != EXPECTED_TRIALS:
            errors.append("client trial count does not match the frozen matrix")
    for role in ("SERVER", "RELAY"):
        ready = ready_by_role.get(role)
        exited = exit_by_role.get(role)
        if ready is not None and exited is not None:
            expected_port = 46071 if role == "SERVER" else 46072
            if ready.get("udpPort") != expected_port:
                errors.append("%s bound the wrong UDP port" % role)
            if ready.get("pid") != exited.get("pid"):
                errors.append("%s PID differs between ready and exit records" % role)
            if exited.get("exitCode") != 0:
                errors.append("%s process exit code is nonzero" % role)

    if capture_exit is not None and host_success is not None:
        if capture_exit.get("capturedPackets") != capture_exit.get("receivedByFilter"):
            errors.append("capturedPackets differs from receivedByFilter")
        if capture_exit.get("droppedByKernel") != 0:
            errors.append("kernel dropped packets during capture")
        for name in ("pcapRecordCount", "capturedPackets", "receivedByFilter", "droppedByKernel"):
            if capture_exit.get(name if name != "pcapRecordCount" else "capturedPackets") != host_success.get(name):
                errors.append("HOST_SUCCESS %s disagrees with CAPTURE_EXITED" % name)
        if host_success.get("pcapRecordCount") != host_success.get("capturedPackets"):
            errors.append("PCAP record count differs from tcpdump captured count")
        if host_success.get("pcapFragmentRecordCount") != 0:
            errors.append("PCAP contains an IP fragment record")
        if host_success.get("namespaceCleanupComplete") is not True:
            errors.append("HOST_SUCCESS lacks completed namespace cleanup")
        for name in ("serverExitCode", "relayExitCode", "clientExitCode", "tcpdumpExitCode"):
            if host_success.get(name) != 0:
                errors.append("HOST_SUCCESS %s is nonzero" % name)
        if client is not None and host_success.get("matrixSummarySha256") != client.get("clientSummarySha256"):
            errors.append("matrix summary digest is not bound to client evidence")


def validate_failure(evidence, errors):
    events = evidence.get("events", [])
    if not isinstance(events, list):
        errors.append("events is not an array")
        return
    event_types = [event.get("eventType") for event in events if isinstance(event, dict)]
    if evidence.get("terminalState") != "HOST_FAILURE":
        errors.append("terminalState is not HOST_FAILURE")
    if not isinstance(evidence.get("errors"), list) or not evidence.get("errors"):
        errors.append("HOST_FAILURE requires nonempty errors")
    if not event_types or event_types[-1] != "HOST_FAILURE":
        errors.append("HOST_FAILURE must be the final event")
    if "HOST_SUCCESS" in event_types:
        errors.append("HOST_FAILURE trace contains HOST_SUCCESS")
    if event_types.count("HOST_FAILURE") != 1:
        errors.append("HOST_FAILURE marker must occur exactly once")
    failure = one_event(events, "HOST_FAILURE", errors)
    if failure is not None:
        code = failure.get("failureCode")
        if code not in HOST_FAILURE_CODES:
            errors.append("HOST_FAILURE has an unknown failureCode")
        elif code not in evidence.get("errors", []):
            errors.append("top-level errors do not include the structured failureCode")


def validate_evidence(evidence):
    errors = []
    if not isinstance(evidence, dict):
        return {"valid": False, "errors": ["top-level evidence is not an object"]}
    validate_hash_chain(evidence, errors)
    terminal = evidence.get("terminalState")
    if terminal == "HOST_SUCCESS":
        validate_success(evidence, errors)
    elif terminal == "HOST_FAILURE":
        validate_failure(evidence, errors)
    else:
        errors.append("terminalState must be HOST_SUCCESS or HOST_FAILURE")
    return {"valid": not errors, "errors": errors}


def event(event_type, at_ns, **fields):
    result = {
        "sequence": -1,
        "atMonotonicNs": str(at_ns),
        "previousRecordSha256": ZERO_HASH,
        "recordSha256": ZERO_HASH,
        "eventType": event_type,
    }
    result.update(fields)
    return result


def seal_events(events):
    previous = ZERO_HASH
    for index, record in enumerate(events):
        record["sequence"] = index
        record["previousRecordSha256"] = previous
        record.pop("recordSha256", None)
        record["recordSha256"] = sha256_bytes(canonical_bytes(record))
        previous = record["recordSha256"]
    return previous


def make_success_fixture():
    plan_hash = "1" * 64
    manifest_hash = "2" * 64
    matrix_hash = "3" * 64
    capture_hash = "4" * 64
    events = [
        event("PORT_GATE_PASSED", 100, udpPorts=[46071, 46072]),
        event("NAMESPACES_READY", 101, namespaceNames=list(SYNTHETIC_NAMESPACES)),
        event("CAPTURE_STARTED", 102, launcherPid=1001, tcpdumpPid=1002,
              tcpdumpPidVerified=True, tcpdumpArgvPid=1002,
              tcpdumpArgvSource="LINUX_PROC_PID_CMDLINE",
              tcpdumpArgvObservedMonotonicNs="102",
              observedTcpdumpArgv=["/usr/sbin/tcpdump", "--immediate-mode", "-i", "any",
                                   "-U", "-s", "0", "-nn", "-w", "-",
                                   EXPECTED_CAPTURE_FILTER],
              interface="any",
              captureFilterProfile=EXPECTED_CAPTURE_FILTER_PROFILE,
              captureFilter=EXPECTED_CAPTURE_FILTER,
              pcapFragmentPolicy=EXPECTED_PCAP_FRAGMENT_POLICY,
              snaplen=262144, immediateMode=True,
              pcapPath="data/capture/qualification.pcap"),
        event("PROCESS_READY", 103, role="SERVER", pid=1101,
              bindHost="0.0.0.0", udpPort=46071),
        event("PROCESS_READY", 104, role="RELAY", pid=1102,
              bindHost="0.0.0.0", udpPort=46072),
        event("CLIENT_MATRIX_COMPLETE", 105, clientRunId="client-run-1",
              clientSummarySha256=matrix_hash, clientExitCode=0,
              expectedTrials=EXPECTED_TRIALS, observedTrials=EXPECTED_TRIALS,
              clientValid=True),
        event("PROCESS_EXITED", 106, role="SERVER", pid=1101, exitCode=0),
        event("PROCESS_EXITED", 107, role="RELAY", pid=1102, exitCode=0),
        event("CAPTURE_DRAINED", 108, pcapBytes=4096, stablePositiveSamples=3,
              sampleIntervalNs="20000000", drainDeadlineNs="120"),
        event("CAPTURE_EXITED", 109, launcherPid=1001, launcherExitCode=0,
              tcpdumpPid=1002, tcpdumpSignal="SIGINT", tcpdumpExitCode=0,
              tcpdumpProcessAbsentAfterExit=True,
              launcherProcessAbsentAfterExit=True, pcapBytes=4096,
              capturedPackets=12, receivedByFilter=12, droppedByKernel=0),
        event("NAMESPACES_REMOVED", 110, namespaceNames=list(SYNTHETIC_NAMESPACES),
              allAbsentAfterCleanup=True),
        event("HOST_SUCCESS", 111, serverExitCode=0, relayExitCode=0,
              clientExitCode=0, tcpdumpExitCode=0, pcapRecordCount=12,
              pcapFragmentRecordCount=0, capturedPackets=12,
              receivedByFilter=12, droppedByKernel=0,
              matrixSummarySha256=matrix_hash,
              captureSummarySha256=capture_hash,
              namespaceCleanupComplete=True),
    ]
    head = seal_events(events)
    return {
        "schemaVersion": "rdinp-v3b0-host-run-evidence-v2",
        "studyRunId": "v3b0q-selftest-run",
        "attemptOrdinal": 1,
        "hostId": "selftest-linux-host",
        "hostBootId": "a" * 64,
        "packageManifestSha256": manifest_hash,
        "qualificationPlanSha256": plan_hash,
        "startedMonotonicNs": "100",
        "finishedMonotonicNs": "111",
        "terminalState": "HOST_SUCCESS",
        "eventChainHead": head,
        "events": events,
        "errors": [],
    }


def make_failure_fixture(success_fixture):
    evidence = copy.deepcopy(success_fixture)
    evidence["events"] = evidence["events"][:-1]
    evidence["finishedMonotonicNs"] = "112"
    failure = event("HOST_FAILURE", 112, failureCode="PCAP_FRAGMENT_PRESENT",
                    reason="synthetic negative test")
    evidence["events"].append(failure)
    evidence["terminalState"] = "HOST_FAILURE"
    evidence["errors"] = ["PCAP_FRAGMENT_PRESENT"]
    evidence["eventChainHead"] = seal_events(evidence["events"])
    return evidence


def run_self_tests():
    success = make_success_fixture()
    success_result = validate_evidence(success)
    if not success_result["valid"]:
        raise ValueError("synthetic success fixture rejected: " + repr(success_result["errors"]))
    failure = make_failure_fixture(success)
    failure_result = validate_evidence(failure)
    if not failure_result["valid"]:
        raise ValueError("synthetic failure fixture rejected: " + repr(failure_result["errors"]))

    timing_failures = {}
    for failure_code in ("LOCAL_SCHEDULER_OVERRUN", "OBSERVATION_WINDOW_MISSED"):
        timing_failure = make_failure_fixture(success)
        timing_failure["events"][-1]["failureCode"] = failure_code
        timing_failure["events"][-1]["reason"] = "synthetic timing-gate failure"
        timing_failure["errors"] = [failure_code]
        timing_failure["eventChainHead"] = seal_events(timing_failure["events"])
        timing_result = validate_evidence(timing_failure)
        if not timing_result["valid"]:
            raise ValueError("structured timing failure rejected: " + repr(timing_result["errors"]))
        timing_failures[failure_code] = True

    negatives = {}
    candidate = copy.deepcopy(success)
    candidate["events"][-2]["allAbsentAfterCleanup"] = True
    candidate["events"][-1], candidate["events"][-2] = candidate["events"][-2], candidate["events"][-1]
    candidate["finishedMonotonicNs"] = "111"
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["success_before_namespace_cleanup"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][-1]["receivedByFilter"] = 13
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["capture_counter_mismatch"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][-1]["droppedByKernel"] = 1
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["kernel_drop_nonzero"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][-1]["pcapFragmentRecordCount"] = 1
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["fragment_record_present_in_host_success"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][2]["captureFilter"] = "udp port 46071 or udp port 46072"
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["port_only_filter_omits_noninitial_fragments"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][2]["observedTcpdumpArgv"][-1] = "udp port 46071 or udp port 46072"
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["observed_argv_does_not_match_filter_contract"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][2]["tcpdumpArgvPid"] = 1999
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["observed_argv_pid_mismatch"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][2]["captureFilterProfile"] = "PORT_ONLY_FILTER"
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["capture_filter_profile_mismatch"] = candidate

    candidate = copy.deepcopy(success)
    capture_exit_index = next(index for index, item in enumerate(candidate["events"])
                              if item.get("eventType") == "CAPTURE_EXITED")
    candidate["events"][capture_exit_index]["tcpdumpPid"] = 1999
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["tcpdump_pid_changed"] = candidate

    candidate = copy.deepcopy(success)
    candidate["terminalState"] = "HOST_FAILURE"
    candidate["errors"] = ["late-failure"]
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["success_marker_with_failure_terminal"] = candidate

    candidate = copy.deepcopy(success)
    candidate["events"][2]["recordSha256"] = "f" * 64
    negatives["tampered_event_hash"] = candidate

    candidate = copy.deepcopy(make_failure_fixture(success))
    candidate["events"][-1]["failureCode"] = "UNREGISTERED_TIMING_FAILURE"
    candidate["errors"] = ["UNREGISTERED_TIMING_FAILURE"]
    candidate["eventChainHead"] = seal_events(candidate["events"])
    negatives["unregistered_host_failure_code"] = candidate

    rejected = []
    for name, evidence in negatives.items():
        result = validate_evidence(evidence)
        if result["valid"]:
            raise ValueError("negative case was incorrectly accepted: " + name)
        rejected.append(name)
    return {
        "syntheticSuccessAccepted": True,
        "syntheticFailureAccepted": True,
        "negativeCasesRejected": len(rejected),
        "negativeCaseIds": rejected,
        "structuredTimingFailureCodesAccepted": sorted(timing_failures),
        "successEventCount": len(success["events"]),
        "scope": "synthetic semantic contract tests only; no host processes or network were run",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", help="host evidence JSON to validate")
    parser.add_argument("--self-test", action="store_true",
                        help="run synthetic success/failure and fail-closed tests")
    parser.add_argument("--output", help="optional new JSON report path; refuses overwrite")
    args = parser.parse_args()
    if args.self_test:
        result = {
            "status": "PASS_SYNTHETIC_HOST_EVIDENCE_SEMANTIC_TESTS",
            "checkerSha256": sha256_file(__file__),
            "schemaSha256": sha256_file(SCHEMA_PATH),
            "result": run_self_tests(),
        }
    elif args.evidence:
        with open(args.evidence, "r", encoding="utf-8") as source:
            evidence = json.load(source)
        result = validate_evidence(evidence)
        result["status"] = "PASS_HOST_EVIDENCE_SEMANTICS" if result["valid"] else "FAIL_HOST_EVIDENCE_SEMANTICS"
    else:
        parser.error("select --self-test or --evidence PATH")
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if result.get("valid", True) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("host evidence semantic verification failed: %s\n" % error)
        sys.exit(1)
