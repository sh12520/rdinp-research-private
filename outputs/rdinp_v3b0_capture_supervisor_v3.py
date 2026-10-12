#!/usr/bin/env python3
"""Candidate Linux tcpdump supervisor for RDINP V3-B0 host runs.

This module is stdlib-only and Python 3.6 compatible.  Its public API is
intentionally small so a future versioned host runner can call it without
changing the historical V2 runner.  The privileged helper is invoked only by
SubprocessLinuxBackend after an explicit caller starts a capture.
"""
from __future__ import print_function

import errno
import json
import os
import posixpath
import signal
import stat
import subprocess
import sys
import time


class CaptureSupervisorError(RuntimeError):
    pass


PRIVILEGED_COMMAND_TIMEOUT_S = 3.0


def _run_privileged_command(command, **kwargs):
    """Bound each synchronous sudo utility call; outer state-machine deadlines can then progress."""
    if "timeout" in kwargs:
        raise ValueError("privileged command timeout is fixed by the supervisor")
    return subprocess.run(command, timeout=PRIVILEGED_COMMAND_TIMEOUT_S, **kwargs)


def _validate_root_owned_path(path, executable=False):
    """Reject mutable or symlinked root executables/helper files and parents."""
    if not posixpath.isabs(path) or posixpath.realpath(path) != path:
        raise ValueError("privileged path must be absolute and canonical")
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise ValueError("cannot inspect privileged path: %s" % exc)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
            stat.S_IMODE(info.st_mode) & 0o022):
        raise ValueError("privileged file must be root-owned and not group/world writable")
    if executable and not os.access(path, os.X_OK):
        raise ValueError("privileged executable is not executable")
    parent = posixpath.dirname(path)
    while True:
        try:
            parent_stat = os.lstat(parent)
        except OSError as exc:
            raise ValueError("cannot inspect privileged directory: %s" % exc)
        if (not stat.S_ISDIR(parent_stat.st_mode) or parent_stat.st_uid != 0 or
                stat.S_IMODE(parent_stat.st_mode) & 0o022):
            raise ValueError("privileged parent directories must be root-owned and not group/world writable")
        if parent == "/":
            break
        parent = posixpath.dirname(parent)
    return info


def build_capture_argv(tcpdump_path, interface, udp_ports=(46071, 46072)):
    """Build the V3-B0 filter for both fixed UDP ports and later IPv4 fragments."""
    try:
        normalized_ports = tuple(udp_ports)
    except TypeError:
        normalized_ports = ()
    if normalized_ports != (46071, 46072):
        raise ValueError("V3-B0 capture must cover both UDP ports 46071 and 46072")
    if not interface or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for ch in interface):
        raise ValueError("interface contains unsupported characters")
    path = os.path.realpath(tcpdump_path)
    return [
        path, "--immediate-mode", "-i", interface, "-U", "-s", "0", "-nn", "-w", "-",
        "ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))",
    ]


def validate_capture_argv(argv):
    """Allow only the fixed tcpdump profile; never run caller-chosen root commands."""
    if not isinstance(argv, list) or len(argv) != 11 or not all(isinstance(item, str) for item in argv):
        raise ValueError("capture argv does not match the fixed tcpdump profile")
    executable = argv[0]
    if (not posixpath.isabs(executable) or posixpath.realpath(executable) != executable or
            posixpath.basename(executable) != "tcpdump"):
        raise ValueError("capture executable must be a canonical tcpdump path")
    _validate_root_owned_path(executable, executable=True)
    interface = argv[3]
    if (argv[1:3] != ["--immediate-mode", "-i"] or
            not interface or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for ch in interface)):
        raise ValueError("capture interface or immediate-mode options are invalid")
    if argv[4:10] != ["-U", "-s", "0", "-nn", "-w", "-"]:
        raise ValueError("capture options do not match the fixed profile")
    expected_filter = "ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))"
    if argv[10] != expected_filter:
        raise ValueError("capture filter must include both V3-B0 ports and non-initial IPv4 fragments")
    return (46071, 46072)


def capture_files_ready(pcap_path, log_path):
    """Require a valid classic-PCAP header and tcpdump's explicit listening line."""
    try:
        with open(pcap_path, "rb") as stream:
            header = stream.read(24)
        with open(log_path, "rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - 65536), os.SEEK_SET)
            log_tail = stream.read().lower()
    except IOError:
        return False
    magic_ok = len(header) == 24 and header[:4] in (
        b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
    return magic_ok and b"listening on" in log_tail


def _proc_snapshot(pid):
    """Read a Linux process identity; startTicks is field 22 of proc stat."""
    base = "/proc/%d" % int(pid)
    raw_stat = open(os.path.join(base, "stat"), "r").read()
    close = raw_stat.rfind(")")
    if close < 0:
        raise ValueError("malformed proc stat")
    rest = raw_stat[close + 1:].strip().split()
    if len(rest) < 20:
        raise ValueError("short proc stat")
    state = rest[0]
    start_ticks = rest[19]
    exe = os.path.realpath(os.path.join(base, "exe"))
    raw_cmdline = open(os.path.join(base, "cmdline"), "rb").read()
    argv = [os.fsdecode(part) for part in raw_cmdline.split(b"\0") if part]
    boot_id = open("/proc/sys/kernel/random/boot_id", "r").read().strip()
    return {"pid": int(pid), "state": state, "startTicks": start_ticks,
            "exe": exe, "argv": argv, "bootId": boot_id}


def _identity_state(identity, helper_signature, target_signature):
    try:
        current = _proc_snapshot(identity["pid"])
    except (IOError, OSError):
        return "EXITED"
    if current["bootId"] != identity["bootId"] or current["startTicks"] != identity["startTicks"]:
        return "REUSED"
    if current["state"] in ("Z", "X"):
        return "EXITED"
    if current["exe"] == target_signature["exe"] and current["argv"] == target_signature["argv"]:
        return "ALIVE"
    if current["exe"] == helper_signature["exe"] and current["argv"] == helper_signature["argv"]:
        return "STARTING"
    return "MISMATCH"


def _atomic_status_write(status_path, payload):
    parent = os.path.dirname(status_path)
    temp_path = status_path + ".tmp.%d" % os.getpid()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(temp_path, flags, 0o600)
    try:
        data = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temp_path, status_path)
    try:
        dir_fd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def _validate_root_status_dir(status_dir):
    status_dir = os.path.abspath(status_dir)
    if os.path.dirname(status_dir) != "/run" or not os.path.basename(status_dir).startswith("rdinp-v3b0-capture."):
        raise ValueError("status directory is outside the private capture namespace")
    info = os.lstat(status_dir)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("status directory must be a root-owned mode-0700 directory")
    if os.path.realpath(status_dir) != status_dir:
        raise ValueError("status directory must not be a symlink")
    return status_dir


def _consume_control(status_dir):
    """Consume one single-use root-owned stop request in deterministic order."""
    for signal_name in ("SIGINT", "SIGTERM", "SIGKILL"):
        path = os.path.join(status_dir, "control-" + signal_name)
        try:
            info = os.lstat(path)
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                continue
            raise
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError("invalid capture control request")
        os.unlink(path)
        return signal_name
    return None


def _privileged_supervise(status_path, argv_json, max_lifetime_s):
    """Root helper: own the tcpdump child and apply requested signals to it."""
    status_path = os.path.abspath(status_path)
    status_dir = _validate_root_status_dir(os.path.dirname(status_path))
    if os.path.basename(status_path) != "status.json":
        raise ValueError("unexpected status filename")
    argv = json.loads(argv_json)
    validate_capture_argv(argv)
    if not isinstance(max_lifetime_s, int) or not 1 <= max_lifetime_s <= 3600:
        raise ValueError("max capture lifetime must be 1..3600 seconds")

    _atomic_status_write(status_path, {"phase": "STARTING", "errors": []})
    child = None
    identity = None
    expected = None
    last_signal = None
    signals_sent = []
    try:
        # stdout/stderr were opened with O_EXCL by the unprivileged caller and
        # handed through sudo as fd 1/2; the root helper never opens caller paths.
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, close_fds=True)
        process = _proc_snapshot(child.pid)
        expected = {"exe": os.path.realpath(argv[0]), "argv": argv}
        if process["exe"] != expected["exe"] or process["argv"] != expected["argv"]:
            child.send_signal(signal.SIGKILL)
            child.wait()
            raise RuntimeError("tcpdump child argv/executable did not match launch request")
        identity = {"pid": process["pid"], "bootId": process["bootId"],
                    "startTicks": process["startTicks"]}
        _atomic_status_write(status_path, {"phase": "RUNNING", "identity": identity,
                                           "tcpdumpExe": expected["exe"], "tcpdumpArgv": argv,
                                           "errors": []})
        deadline = time.monotonic() + max_lifetime_s
        controls = {"SIGINT": signal.SIGINT, "SIGTERM": signal.SIGTERM, "SIGKILL": signal.SIGKILL}
        while True:
            rc = child.poll()
            if rc is not None:
                _atomic_status_write(status_path, {"phase": "EXITED", "identity": identity,
                                                   "tcpdumpExe": expected["exe"], "tcpdumpArgv": argv,
                                                   "tcpdumpExitCode": rc, "stopReason": last_signal or "child-exit",
                                                   "signalsSent": list(signals_sent),
                                                   "errors": []})
                return 0
            if time.monotonic() >= deadline:
                _atomic_status_write(status_path, {"phase": "STOPPING", "identity": identity,
                                                   "tcpdumpExe": expected["exe"], "tcpdumpArgv": argv,
                                                   "stopReason": "capture-lifetime-deadline",
                                                   "errors": []})
                child.send_signal(signal.SIGTERM)
                signals_sent.append("SIGTERM")
                try:
                    rc = child.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    child.kill()
                    signals_sent.append("SIGKILL")
                    try:
                        rc = child.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        _atomic_status_write(status_path, {"phase": "FAILED", "identity": identity,
                                                           "errors": ["tcpdump-survived-kill"]})
                        # Do not exit and orphan a child that the kernel has
                        # not reaped yet (for example, while it is in D state).
                        child.wait()
                        return 70
                _atomic_status_write(status_path, {"phase": "EXITED", "identity": identity,
                                                   "tcpdumpExe": expected["exe"], "tcpdumpArgv": argv,
                                                   "tcpdumpExitCode": rc,
                                                   "stopReason": "capture-lifetime-deadline",
                                                   "signalsSent": list(signals_sent),
                                                   "errors": ["capture-lifetime-deadline"]})
                return 0
            signal_name = _consume_control(status_dir)
            if signal_name is None:
                time.sleep(0.02)
                continue
            current_state = _identity_state(identity, {"exe": "", "argv": []}, expected)
            if current_state != "ALIVE":
                _atomic_status_write(status_path, {"phase": "FAILED", "identity": identity,
                                                   "errors": ["child-identity-changed-before-signal"]})
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        try:
                            child.wait(timeout=1.0)
                        except subprocess.TimeoutExpired:
                            child.wait()
                return 71
            if signal_name not in controls:
                _atomic_status_write(status_path, {"phase": "FAILED", "identity": identity,
                                                   "errors": ["invalid-stop-control"]})
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        try:
                            child.wait(timeout=1.0)
                        except subprocess.TimeoutExpired:
                            child.wait()
                return 71
            _atomic_status_write(status_path, {"phase": "STOPPING", "identity": identity,
                                               "tcpdumpExe": expected["exe"], "tcpdumpArgv": argv,
                                               "stopReason": signal_name,
                                               "signalsSent": signals_sent + [signal_name], "errors": []})
            last_signal = signal_name
            signals_sent.append(signal_name)
            child.send_signal(controls[signal_name])
    except Exception as exc:
        if child is not None and child.poll() is None:
            try:
                child.send_signal(signal.SIGTERM)
                child.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                child.kill()
                try:
                    child.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    # Keep the root helper as parent until the child is
                    # reaped; an unbounded wait is safer than an orphan.
                    child.wait()
            except OSError:
                pass
        try:
            _atomic_status_write(status_path, {"phase": "FAILED", "identity": identity,
                                               "tcpdumpExe": expected.get("exe") if expected else None,
                                               "tcpdumpArgv": argv,
                                               "errors": ["%s: %s" % (type(exc).__name__, exc)]})
        except Exception:
            pass
        return 72
def _privileged_control(status_dir, signal_name):
    status_dir = _validate_root_status_dir(status_dir)
    if signal_name not in ("SIGINT", "SIGTERM", "SIGKILL"):
        raise ValueError("unsupported capture control")
    path = os.path.join(status_dir, "control-" + signal_name)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    os.close(fd)
    return 0


def _privileged_cleanup(status_dir):
    status_dir = _validate_root_status_dir(status_dir)
    for name in os.listdir(status_dir):
        allowed_temp = name.startswith("status.json.tmp.") and name[len("status.json.tmp."):].isdigit()
        if name not in ("status.json", "control-SIGINT", "control-SIGTERM", "control-SIGKILL") and not allowed_temp:
            raise ValueError("unexpected file in private status directory")
        path = os.path.join(status_dir, name)
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
            raise ValueError("refusing to remove non-root regular status file")
        os.unlink(path)
    os.rmdir(status_dir)
    return 0


class SubprocessLinuxBackend(object):
    """Linux adapter. It is not exercised by the Windows fake-backend tests."""

    def __init__(self, sudo_path="/usr/bin/sudo", python_path="/usr/bin/python3", script_path=None):
        self.sudo_path = posixpath.realpath(sudo_path)
        self.python_path = posixpath.realpath(python_path)
        self.script_path = posixpath.realpath(script_path or __file__)
        if os.name != "posix" or not os.path.isdir("/proc"):
            raise CaptureSupervisorError("Linux procfs backend requires Linux")
        for path, is_executable in ((self.sudo_path, True), (self.python_path, True),
                                    (self.script_path, False)):
            try:
                _validate_root_owned_path(path, executable=is_executable)
            except (IOError, OSError, ValueError) as exc:
                raise CaptureSupervisorError("unsafe privileged helper path %s: %s" % (path, exc))

    def launch(self, tcpdump_argv, pcap_path, log_path, max_lifetime_s):
        try:
            validate_capture_argv(list(tcpdump_argv))
        except (TypeError, ValueError) as exc:
            raise CaptureSupervisorError("invalid tcpdump command: %s" % exc)
        pcap_path = os.path.abspath(pcap_path)
        log_path = os.path.abspath(log_path)
        if pcap_path == log_path:
            raise CaptureSupervisorError("PCAP and tcpdump log must use distinct files")
        for path in (pcap_path, log_path):
            parent = os.path.dirname(path)
            if not os.path.isdir(parent) or os.path.realpath(parent) != parent:
                raise CaptureSupervisorError("capture output parent must exist and not be a symlink")
            if os.path.lexists(path):
                raise CaptureSupervisorError("refusing to overwrite capture output: %s" % path)
        result = _run_privileged_command(
            [self.sudo_path, "-n", "mktemp", "-d", "/run/rdinp-v3b0-capture.XXXXXX"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        if result.returncode != 0:
            raise CaptureSupervisorError("cannot create private capture status directory: %s" % result.stderr.strip())
        status_dir = result.stdout.strip()
        if (not status_dir.startswith("/run/rdinp-v3b0-capture.") or
                os.path.dirname(status_dir) != "/run" or ".." in status_dir.split("/")):
            raise CaptureSupervisorError("mktemp returned an unexpected status directory")
        status_path = status_dir + "/status.json"
        argv_json = json.dumps(list(tcpdump_argv), separators=(",", ":"))
        command = [self.sudo_path, "-n", self.python_path, self.script_path,
                   "--_privileged-supervise", status_path, argv_json, str(int(max_lifetime_s))]
        pcap_stream = None
        log_stream = None
        try:
            pcap_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            log_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_NOFOLLOW"):
                pcap_flags |= os.O_NOFOLLOW
                log_flags |= os.O_NOFOLLOW
            pcap_stream = os.fdopen(os.open(pcap_path, pcap_flags, 0o600), "wb", 0)
            log_stream = os.fdopen(os.open(log_path, log_flags, 0o600), "wb", 0)
            launcher = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=pcap_stream,
                                        stderr=log_stream, close_fds=True, start_new_session=True)
        except Exception:
            if pcap_stream is not None:
                pcap_stream.close()
            if log_stream is not None:
                log_stream.close()
            _run_privileged_command(
                [self.sudo_path, "-n", self.python_path, self.script_path,
                 "--_privileged-cleanup", status_dir], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            raise
        return {"launcher": launcher, "statusDir": status_dir, "statusPath": status_path,
                "pcapPath": pcap_path, "logPath": log_path, "tcpdumpArgv": list(tcpdump_argv),
                "outputStreams": [pcap_stream, log_stream],
                "maxLifetimeSeconds": int(max_lifetime_s), "identity": None}

    def _read_status(self, handle):
        result = _run_privileged_command(
            [self.sudo_path, "-n", "cat", handle["statusPath"]],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode != 0:
            if handle["launcher"].poll() is not None:
                return None
            raise CaptureSupervisorError("cannot read privileged capture status: %s" % result.stderr.decode("utf-8", "replace"))
        try:
            return json.loads(result.stdout.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise CaptureSupervisorError("invalid privileged capture status: %s" % exc)

    def read_identity(self, handle):
        status = self._read_status(handle)
        if not status:
            return None
        identity = status.get("identity")
        if identity is not None:
            handle["identity"] = identity
        return identity

    def inspect(self, handle, identity):
        status = self._read_status(handle)
        if not status:
            return "UNKNOWN"
        if status.get("identity") != identity:
            return "MISMATCH"
        if status.get("phase") == "EXITED":
            return "EXITED"
        if status.get("phase") == "FAILED":
            return "UNKNOWN"
        if status.get("phase") not in ("RUNNING", "STOPPING"):
            return "STARTING"
        return "ALIVE"

    def ready(self, handle, identity):
        status = self._read_status(handle)
        if not status or status.get("phase") != "RUNNING":
            return False
        if status.get("identity") != identity:
            return False
        return capture_files_ready(handle["pcapPath"], handle["logPath"])

    def launcher_returncode(self, handle):
        return handle["launcher"].poll()

    def signal_if_identity_matches(self, handle, identity, signal_name):
        if signal_name not in ("SIGINT", "SIGTERM", "SIGKILL"):
            raise CaptureSupervisorError("unsupported signal stage")
        # The privileged controller is the tcpdump parent and owns the Popen
        # handle; a root-only control marker asks that parent to signal its
        # unreaped child, avoiding a stale PID kill from the unprivileged side.
        command = [self.sudo_path, "-n", self.python_path, self.script_path,
                   "--_privileged-control", handle["statusDir"], signal_name]
        result = _run_privileged_command(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode != 0:
            return False
        return True

    def wait_launcher(self, handle, timeout_s):
        try:
            return handle["launcher"].wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return None

    def request_stop(self, handle):
        return self.signal_if_identity_matches(handle, handle.get("identity"), "SIGINT")

    def cleanup(self, handle):
        if handle["launcher"].poll() is None:
            return False
        for stream in handle.get("outputStreams", []):
            if not stream.closed:
                stream.close()
        result = _run_privileged_command(
            [self.sudo_path, "-n", self.python_path, self.script_path,
             "--_privileged-cleanup", handle["statusDir"]],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.returncode == 0

    def read_final_status(self, handle):
        return self._read_status(handle)


class CaptureSupervisor(object):
    """Bounded orchestration over a backend; fake backends make it testable."""

    def __init__(self, backend, ready_timeout_s=10.0, interrupt_timeout_s=3.0,
                 term_timeout_s=1.0, kill_timeout_s=1.0, launcher_timeout_s=2.0,
                 poll_interval_s=0.02, monotonic=None, sleeper=None, max_lifetime_s=900):
        self.backend = backend
        self.ready_timeout_s = ready_timeout_s
        self.interrupt_timeout_s = interrupt_timeout_s
        self.term_timeout_s = term_timeout_s
        self.kill_timeout_s = kill_timeout_s
        self.launcher_timeout_s = launcher_timeout_s
        self.poll_interval_s = poll_interval_s
        self.monotonic = monotonic or time.monotonic
        self.sleeper = sleeper or time.sleep
        self.max_lifetime_s = max_lifetime_s
        for name in ("ready_timeout_s", "interrupt_timeout_s", "term_timeout_s",
                     "kill_timeout_s", "launcher_timeout_s", "poll_interval_s"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
                raise ValueError("%s must be positive" % name)
        if not isinstance(max_lifetime_s, int) or isinstance(max_lifetime_s, bool) or not 1 <= max_lifetime_s <= 3600:
            raise ValueError("max_lifetime_s must be an integer in 1..3600")

    def start(self, tcpdump_argv, pcap_path, log_path):
        handle = self.backend.launch(tcpdump_argv, pcap_path, log_path, self.max_lifetime_s)
        handle["identity"] = None
        deadline = self.monotonic() + self.ready_timeout_s
        try:
            while True:
                identity = self.backend.read_identity(handle)
                if identity is not None:
                    handle["identity"] = identity
                    state = self.backend.inspect(handle, identity)
                    if state in ("MISMATCH", "REUSED", "UNKNOWN"):
                        raise CaptureSupervisorError("capture child identity check failed: %s" % state)
                    if state == "ALIVE" and self.backend.ready(handle, identity):
                        return handle
                    if state == "EXITED":
                        raise CaptureSupervisorError("capture child exited before readiness")
                else:
                    rc = self.backend.launcher_returncode(handle)
                    if rc is not None:
                        raise CaptureSupervisorError("capture supervisor exited before publishing child identity (rc=%s)" % rc)
                if self.monotonic() >= deadline:
                    raise CaptureSupervisorError("capture readiness deadline exceeded")
                self.sleeper(self.poll_interval_s)
        except Exception as exc:
            try:
                self._abort_start(handle)
            except Exception as cleanup_exc:
                raise CaptureSupervisorError("%s; bounded startup cleanup failed: %s" % (exc, cleanup_exc))
            raise

    def _abort_start(self, handle):
        identity = handle.get("identity") or self.backend.read_identity(handle)
        if identity is None:
            # Ask the root supervisor to terminate if it started between the
            # last status poll and this abort.  Then allow it a bounded reap.
            request_stop = getattr(self.backend, "request_stop", None)
            if request_stop:
                request_stop(handle)
            rc = self.backend.wait_launcher(handle, self.launcher_timeout_s)
            if rc is None:
                raise CaptureSupervisorError(
                    "capture supervisor did not exit after startup-abort request; "
                    "preserving private status for diagnosis"
                )
            if not self.backend.cleanup(handle):
                raise CaptureSupervisorError("private status directory cleanup failed")
            return
        handle["identity"] = identity
        self._stop_child(handle, identity, expected_codes=None)

    def stop(self, handle, expected_tcpdump_exit_codes):
        if not isinstance(expected_tcpdump_exit_codes, (list, tuple, set)) or not expected_tcpdump_exit_codes:
            raise ValueError("expected_tcpdump_exit_codes must be an explicit non-empty collection")
        identity = handle.get("identity") or self.backend.read_identity(handle)
        if identity is None:
            raise CaptureSupervisorError("cannot stop capture without a published child identity")
        handle["identity"] = identity
        result = self._stop_child(handle, identity, expected_codes=set(expected_tcpdump_exit_codes))
        return result

    def _stop_child(self, handle, identity, expected_codes):
        stages = (("SIGINT", self.interrupt_timeout_s),
                  ("SIGTERM", self.term_timeout_s),
                  ("SIGKILL", self.kill_timeout_s))
        signals_sent = []
        child_exited = False
        for signal_name, timeout_s in stages:
            state = self.backend.inspect(handle, identity)
            if state == "EXITED":
                child_exited = True
                break
            if state not in ("ALIVE", "STARTING"):
                raise CaptureSupervisorError("refusing to signal unverifiable capture process: %s" % state)
            if not self.backend.signal_if_identity_matches(handle, identity, signal_name):
                state = self.backend.inspect(handle, identity)
                if state == "EXITED":
                    child_exited = True
                    break
                raise CaptureSupervisorError("capture supervisor refused %s for verified child" % signal_name)
            signals_sent.append(signal_name)
            deadline = self.monotonic() + timeout_s
            while self.monotonic() < deadline:
                state = self.backend.inspect(handle, identity)
                if state == "EXITED":
                    child_exited = True
                    break
                if state not in ("ALIVE", "STARTING"):
                    raise CaptureSupervisorError("capture identity changed during stop: %s" % state)
                self.sleeper(self.poll_interval_s)
            if child_exited:
                break
        if not child_exited and self.backend.inspect(handle, identity) != "EXITED":
            raise CaptureSupervisorError("tcpdump remained alive after bounded SIGINT/TERM/KILL stages")

        launcher_rc = self.backend.wait_launcher(handle, self.launcher_timeout_s)
        if launcher_rc is None:
            raise CaptureSupervisorError(
                "sudo capture supervisor did not exit after child termination; "
                "preserving private status for diagnosis"
            )
        if launcher_rc != 0:
            raise CaptureSupervisorError("privileged capture supervisor exited with code %s" % launcher_rc)

        status = self.backend.read_final_status(handle)
        if not status or status.get("phase") != "EXITED":
            raise CaptureSupervisorError("capture supervisor did not publish a clean EXITED status")
        tcpdump_rc = status.get("tcpdumpExitCode") if status else None
        if tcpdump_rc is None:
            raise CaptureSupervisorError("capture supervisor omitted tcpdump exit code")
        if expected_codes is not None and tcpdump_rc not in expected_codes:
            raise CaptureSupervisorError("unexpected tcpdump exit code: %s" % tcpdump_rc)
        if status.get("errors"):
            raise CaptureSupervisorError("capture supervisor reported errors: %s" % status["errors"])
        if not status.get("signalsSent"):
            raise CaptureSupervisorError("tcpdump exited before a bounded stop request")
        if not self.backend.cleanup(handle):
            raise CaptureSupervisorError("private status directory cleanup failed")
        return {"identity": identity, "signalsSent": signals_sent,
                "tcpdumpExitCode": tcpdump_rc, "launcherExitCode": launcher_rc,
                "status": status}


def _run_privileged_mode(argv):
    """Dispatch root-only helper modes before the public API CLI is considered."""
    if len(argv) == 5 and argv[1] == "--_privileged-supervise":
        return _privileged_supervise(argv[2], argv[3], int(argv[4]))
    if len(argv) == 4 and argv[1] == "--_privileged-control":
        return _privileged_control(argv[2], argv[3])
    if len(argv) == 3 and argv[1] == "--_privileged-cleanup":
        return _privileged_cleanup(argv[2])
    return None


def main(argv=None):
    actual_argv = sys.argv if argv is None else argv
    try:
        result = _run_privileged_mode(actual_argv)
    except Exception as exc:
        try:
            if len(actual_argv) == 5 and actual_argv[1] == "--_privileged-supervise":
                status_path = os.path.abspath(actual_argv[2])
                _validate_root_status_dir(os.path.dirname(status_path))
                _atomic_status_write(status_path, {"phase": "FAILED", "errors": [
                    "%s: %s" % (type(exc).__name__, exc)]})
        except Exception:
            pass
        print("capture supervisor helper failed: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 73
    if result is not None:
        return int(result)
    print("This module is a library/helper; call CaptureSupervisor from a versioned host runner.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
