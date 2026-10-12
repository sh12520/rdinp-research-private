from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


class RpcError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def request(url: str, payload=None, timeout=2):
    try:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RpcError(json.loads(exc.read().decode("utf-8")).get("error", {}).get("code", "RPC_HTTP_ERROR")) from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
        raise RpcError("RESOURCE_AGENT_UNAVAILABLE") from exc


class QuorumResourceHarness:
    def __init__(self, directory: Path, members_path: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.members_path = members_path
        self.ports = {participant: self.free_port() for participant in ("radio.tx", "agent.buffer")}
        self.processes = {}
        self.handles = {}

    @staticmethod
    def free_port():
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def url(self, participant):
        return f"http://127.0.0.1:{self.ports[participant]}"

    def start(self, participant):
        self.stop(participant)
        ready = self.directory / f"{participant}.ready"
        ready.unlink(missing_ok=True)
        stdout = (self.directory / f"{participant}.stdout.log").open("ab")
        stderr = (self.directory / f"{participant}.stderr.log").open("ab")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        process = subprocess.Popen([
            sys.executable, str(HERE / "quorum_resource_agent_server.py"),
            "--participant-id", participant,
            "--db", str(self.directory / f"{participant}.sqlite"),
            "--port", str(self.ports[participant]),
            "--ready", str(ready),
            "--members", str(self.members_path),
            "--receipt-cli", str(ROOT / "security" / "accept_receipt_cli.js"),
        ], stdout=stdout, stderr=stderr, creationflags=flags)
        self.processes[participant] = process
        self.handles[participant] = (stdout, stderr)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"resource {participant} exited during startup")
            if ready.exists():
                try:
                    request(self.url(participant) + "/health", timeout=0.2)
                    return
                except RpcError:
                    pass
            time.sleep(0.03)
        raise TimeoutError(f"resource {participant} did not become ready")

    def start_all(self):
        for participant in self.ports:
            self.start(participant)

    def stop(self, participant):
        process = self.processes.get(participant)
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        for handle in self.handles.pop(participant, ()):
            handle.close()

    def post(self, participant, message):
        return request(self.url(participant) + "/event", message)

    def get(self, participant, transaction_id):
        return request(self.url(participant) + f"/transactions/{transaction_id}")

    def write_config(self, path: Path):
        path.write_text(json.dumps({"endpoints": {p: self.url(p) for p in self.ports}}, indent=2), encoding="utf-8")

    def close(self):
        for participant in self.ports:
            self.stop(participant)
