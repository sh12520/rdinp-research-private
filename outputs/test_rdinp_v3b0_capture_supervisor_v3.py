import json
import os
import inspect
import subprocess
import stat
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from rdinp_v3b0_capture_supervisor_v3 import (
    CaptureSupervisor,
    CaptureSupervisorError,
    PRIVILEGED_COMMAND_TIMEOUT_S,
    SubprocessLinuxBackend,
    _privileged_supervise,
    _run_privileged_command,
    build_capture_argv,
    capture_files_ready,
    validate_capture_argv,
)


class FakeClock(object):
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeBackend(object):
    IDENTITY = {"pid": 417, "bootId": "boot-test", "startTicks": "12345"}

    def __init__(self, transitions=None, ready=True, publish_identity=True,
                 launch_exit_code=None, refused_signals=None,
                 launcher_hangs=False, tcpdump_exit_code=0):
        self.state = "ALIVE"
        self.transitions = dict(transitions or {})
        self.ready_result = ready
        self.publish_identity = publish_identity
        self.launch_exit_code = launch_exit_code
        self.refused_signals = set(refused_signals or ())
        self.launcher_hangs = launcher_hangs
        self.tcpdump_exit_code = tcpdump_exit_code
        self.signals = []
        self.cleaned = False
        self.ready_checks = 0
        self.handle = {"identity": None}

    def launch(self, argv, pcap, log, max_lifetime):
        self.handle.update({"argv": argv, "pcap": pcap, "log": log,
                            "maxLifetime": max_lifetime})
        return self.handle

    def read_identity(self, handle):
        if self.publish_identity:
            return self.IDENTITY
        return None

    def inspect(self, handle, identity):
        if identity != self.IDENTITY:
            return "MISMATCH"
        if self.state == "STARTING" and hasattr(self, "advance_starting"):
            self.state = "ALIVE"
            del self.advance_starting
            return "STARTING"
        return self.state

    def ready(self, handle, identity):
        self.ready_checks += 1
        return self.ready_result

    def launcher_returncode(self, handle):
        if self.launch_exit_code is not None:
            return self.launch_exit_code
        return 0 if self.state == "EXITED" else None

    def signal_if_identity_matches(self, handle, identity, signal_name):
        if identity != self.IDENTITY or signal_name in self.refused_signals:
            return False
        self.signals.append(signal_name)
        self.state = self.transitions.get(signal_name, self.state)
        return True

    def wait_launcher(self, handle, timeout_s):
        if self.launcher_hangs:
            return None
        return self.launcher_returncode(handle)

    def request_stop(self, handle):
        self.signals.append("STARTUP_ABORT")
        self.state = "EXITED"
        return True

    def cleanup(self, handle):
        if self.state != "EXITED":
            return False
        self.cleaned = True
        return True

    def read_final_status(self, handle):
        if self.state != "EXITED":
            return None
        return {"phase": "EXITED", "tcpdumpExitCode": self.tcpdump_exit_code,
                "signalsSent": [s for s in self.signals if s.startswith("SIG")], "errors": []}


def supervisor(backend, clock=None, **kwargs):
    clock = clock or FakeClock()
    defaults = {
        "ready_timeout_s": 0.06,
        "interrupt_timeout_s": 0.04,
        "term_timeout_s": 0.04,
        "kill_timeout_s": 0.04,
        "launcher_timeout_s": 0.04,
        "poll_interval_s": 0.02,
        "monotonic": clock.monotonic,
        "sleeper": clock.sleep,
        "max_lifetime_s": 120,
    }
    defaults.update(kwargs)
    return CaptureSupervisor(backend, **defaults)


class CaptureSupervisorTests(unittest.TestCase):
    def test_privileged_utility_wrapper_enforces_fixed_timeout(self):
        completed = subprocess.CompletedProcess(["sudo"], 0, stdout=b"ok", stderr=b"")
        with mock.patch("rdinp_v3b0_capture_supervisor_v3.subprocess.run", return_value=completed) as run:
            result = _run_privileged_command(["sudo", "-n", "true"], stdout=subprocess.PIPE)
        self.assertIs(result, completed)
        self.assertEqual(run.call_args[1]["timeout"], PRIVILEGED_COMMAND_TIMEOUT_S)
        self.assertEqual(PRIVILEGED_COMMAND_TIMEOUT_S, 3.0)

    def test_privileged_utility_wrapper_rejects_timeout_override(self):
        with self.assertRaisesRegex(ValueError, "timeout is fixed"):
            _run_privileged_command(["sudo", "-n", "true"], timeout=99)

    def test_linux_adapter_routes_all_blocking_sudo_commands_through_timeout_wrapper(self):
        source = inspect.getsource(SubprocessLinuxBackend)
        self.assertNotIn("subprocess.run(", source)
        self.assertGreaterEqual(source.count("_run_privileged_command("), 5)

    def test_start_requires_child_identity_and_listening_readiness(self):
        backend = FakeBackend(ready=True)
        backend.state = "STARTING"
        backend.advance_starting = True
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        self.assertIs(handle, backend.handle)
        self.assertEqual(backend.ready_checks, 1)

    def test_clean_int_shutdown_checks_exit_and_cleans_private_state(self):
        backend = FakeBackend(transitions={"SIGINT": "EXITED"})
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        result = manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertEqual(backend.signals, ["SIGINT"])
        self.assertTrue(backend.cleaned)
        self.assertEqual(result["tcpdumpExitCode"], 0)

    def test_spontaneous_exit_without_stop_request_cannot_be_clean_success(self):
        backend = FakeBackend()
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        backend.state = "EXITED"
        with self.assertRaisesRegex(CaptureSupervisorError, "before a bounded stop request"):
            manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertEqual(backend.signals, [])
        self.assertFalse(backend.cleaned)

    def test_supervisor_timeout_preserves_state_instead_of_killing_launcher(self):
        backend = FakeBackend(transitions={"SIGINT": "EXITED"}, launcher_hangs=True)
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        with self.assertRaisesRegex(CaptureSupervisorError, "preserving private status"):
            manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertEqual(backend.signals, ["SIGINT"])
        self.assertFalse(backend.cleaned)

    def test_unexpected_tcpdump_exit_code_is_rejected(self):
        backend = FakeBackend(transitions={"SIGINT": "EXITED"}, tcpdump_exit_code=23)
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        with self.assertRaisesRegex(CaptureSupervisorError, "unexpected tcpdump exit code: 23"):
            manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertFalse(backend.cleaned)

    def test_term_escalation_follows_int_timeout(self):
        backend = FakeBackend(transitions={"SIGINT": "ALIVE", "SIGTERM": "EXITED"})
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        result = manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertEqual(backend.signals, ["SIGINT", "SIGTERM"])
        self.assertEqual(result["signalsSent"], ["SIGINT", "SIGTERM"])

    def test_kill_is_last_bounded_escalation(self):
        backend = FakeBackend(transitions={"SIGINT": "ALIVE", "SIGTERM": "ALIVE", "SIGKILL": "EXITED"})
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertEqual(backend.signals, ["SIGINT", "SIGTERM", "SIGKILL"])

    def test_process_surviving_kill_cannot_be_clean_success(self):
        backend = FakeBackend(transitions={"SIGINT": "ALIVE", "SIGTERM": "ALIVE", "SIGKILL": "ALIVE"})
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        with self.assertRaisesRegex(CaptureSupervisorError, "remained alive"):
            manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertFalse(backend.cleaned)

    def test_identity_mismatch_refuses_to_signal(self):
        backend = FakeBackend()
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        backend.state = "MISMATCH"
        with self.assertRaisesRegex(CaptureSupervisorError, "unverifiable"):
            manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertEqual(backend.signals, [])
        self.assertFalse(backend.cleaned)

    def test_readiness_timeout_aborts_capture_without_marker_path(self):
        backend = FakeBackend(ready=False, transitions={"SIGINT": "EXITED"})
        manager = supervisor(backend, ready_timeout_s=0.04)
        with self.assertRaisesRegex(CaptureSupervisorError, "readiness deadline"):
            manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        self.assertEqual(backend.signals, ["SIGINT"])
        self.assertTrue(backend.cleaned)

    def test_launcher_exit_before_identity_is_failure(self):
        backend = FakeBackend(publish_identity=False, launch_exit_code=23)
        manager = supervisor(backend)
        with self.assertRaisesRegex(CaptureSupervisorError, "before publishing child identity"):
            manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        self.assertEqual(backend.signals, ["STARTUP_ABORT"])
        self.assertTrue(backend.cleaned)

    def test_supervisor_refusal_is_not_retried_as_an_unverified_signal(self):
        backend = FakeBackend(refused_signals=("SIGINT",))
        manager = supervisor(backend)
        handle = manager.start(["/usr/sbin/tcpdump"], "capture.pcap", "tcpdump.log")
        with self.assertRaisesRegex(CaptureSupervisorError, "refused SIGINT"):
            manager.stop(handle, expected_tcpdump_exit_codes=(0,))
        self.assertFalse(backend.cleaned)

    def test_fragment_aware_filter_and_argument_validation(self):
        argv = build_capture_argv("/usr/sbin/tcpdump", "any", (46071, 46072))
        self.assertEqual(argv[1:10], ["--immediate-mode", "-i", "any", "-U", "-s", "0", "-nn", "-w", "-"])
        self.assertIn("udp port 46071", argv[-1])
        self.assertIn("udp port 46072", argv[-1])
        self.assertIn("ip[6:2] & 0x1fff != 0", argv[-1])
        with self.assertRaises(ValueError):
            build_capture_argv("tcpdump", "any;touch-bad", (46071, 46072))
        with self.assertRaises(ValueError):
            build_capture_argv("tcpdump", "any", (46071, True))
        with self.assertRaises(ValueError):
            build_capture_argv("tcpdump", "any", (46071,))

    def test_capture_filter_matches_machine_candidate_profile_exactly(self):
        with open("rdinp-v3b0-qualification-candidate-profile-v1-20260924.json", "r") as stream:
            profile = json.load(stream)
        argv = build_capture_argv("/usr/sbin/tcpdump", "any")
        self.assertEqual(argv[-1], profile["capture"]["filter"])
        self.assertTrue(profile["capture"]["rejectAnyFragment"])

    def test_root_helper_accepts_only_the_fixed_root_owned_tcpdump_profile(self):
        argv = ["/usr/sbin/tcpdump", "--immediate-mode", "-i", "any", "-U",
                "-s", "0", "-nn", "-w", "-",
                "ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))"]
        parent_mode = [0o755]

        def fake_lstat(path):
            mode = stat.S_IFREG | 0o755 if path == "/usr/sbin/tcpdump" else stat.S_IFDIR | parent_mode[0]
            return SimpleNamespace(st_mode=mode, st_uid=0)

        with mock.patch("rdinp_v3b0_capture_supervisor_v3.posixpath.realpath", side_effect=lambda path: path):
            with mock.patch("rdinp_v3b0_capture_supervisor_v3.os.lstat", side_effect=fake_lstat):
                with mock.patch("rdinp_v3b0_capture_supervisor_v3.os.access", return_value=True):
                    self.assertEqual(validate_capture_argv(argv), (46071, 46072))
                    with self.assertRaisesRegex(ValueError, "fixed tcpdump profile"):
                        validate_capture_argv(["/usr/bin/id"])
                    bad_filter = list(argv)
                    bad_filter[-1] = "udp port 46071"
                    with self.assertRaisesRegex(ValueError, "both V3-B0 ports"):
                        validate_capture_argv(bad_filter)
                    parent_mode[0] = 0o777
                    with self.assertRaisesRegex(ValueError, "parent directories"):
                        validate_capture_argv(argv)

    def test_linux_adapter_uses_preopened_files_and_root_parent_for_child_signals(self):
        launch_source = inspect.getsource(SubprocessLinuxBackend.launch)
        signal_source = inspect.getsource(SubprocessLinuxBackend.signal_if_identity_matches)
        helper_source = inspect.getsource(_privileged_supervise)
        self.assertIn("stdout=pcap_stream", launch_source)
        self.assertIn("stderr=log_stream", launch_source)
        self.assertIn("--_privileged-control", signal_source)
        self.assertNotIn("os.kill(", signal_source)
        self.assertIn("subprocess.Popen(argv, stdin=subprocess.DEVNULL, close_fds=True)", helper_source)
        self.assertNotIn("os.open(pcap_path", helper_source)
        self.assertNotIn("os.open(log_path", helper_source)

    def test_capture_readiness_requires_header_and_listening_line(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            pcap = os.path.join(temp_dir, "capture.pcap")
            log = os.path.join(temp_dir, "tcpdump.log")
            with open(pcap, "wb") as stream:
                stream.write(b"\xd4\xc3\xb2\xa1" + b"\0" * 20)
            with open(log, "wb") as stream:
                stream.write(b"tcpdump: listening on any, link-type LINUX_SLL\n")
            self.assertTrue(capture_files_ready(pcap, log))
            with open(log, "wb") as stream:
                stream.write(b"tcpdump starting but no readiness marker\n")
            self.assertFalse(capture_files_ready(pcap, log))
            with open(pcap, "wb") as stream:
                stream.write(b"not a pcap header".ljust(24, b"\0"))
            self.assertFalse(capture_files_ready(pcap, log))

    def test_deadline_parameters_must_be_positive(self):
        with self.assertRaises(ValueError):
            supervisor(FakeBackend(), ready_timeout_s=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
