import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .config import Settings


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class ExecutionResult:
    ok: bool
    output: dict
    error: str | None
    duration_ms: int


def _decode_output(stdout: str) -> ExecutionResult:
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        return ExecutionResult(False, {}, "Tool runner returned no output", 0)
    try:
        envelope = json.loads(lines[-1])
    except json.JSONDecodeError:
        return ExecutionResult(False, {}, "Tool runner returned invalid JSON", 0)
    if envelope.get("ok"):
        return ExecutionResult(True, envelope.get("result", {}), None, 0)
    return ExecutionResult(False, {}, str(envelope.get("error", "Tool execution failed")), 0)


def _environment(workdir: str, settings: Settings) -> dict:
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": workdir,
        "PYTHONPATH": str(PROJECT_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
        "POWERDOZE_REQUEST_TIMEOUT": str(settings.request_timeout),
        "POWERDOZE_MAX_RESPONSE_BYTES": str(settings.max_response_bytes),
    }


class LocalExecutor:
    def __init__(self, settings: Settings):
        self.settings = settings

    def execute(self, tool: str, payload: dict, timeout: int = 30) -> ExecutionResult:
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="powerdoze-") as workdir:
            command = [sys.executable, "-m", "app.tool_runner", json.dumps(payload)]
            try:
                completed = subprocess.run(
                    command,
                    cwd=workdir,
                    env=_environment(workdir, self.settings),
                    capture_output=True,
                    text=True,
                    timeout=timeout + 5,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return ExecutionResult(False, {}, "Local tool execution timed out", int((time.monotonic() - started) * 1000))
        result = _decode_output(completed.stdout)
        if completed.returncode != 0:
            detail = completed.stderr.strip()[-2000:]
            if detail or result.ok:
                result = ExecutionResult(False, result.output, detail or "Tool runner failed", 0)
        return ExecutionResult(result.ok, result.output, result.error, int((time.monotonic() - started) * 1000))


class DockerExecutor:
    def __init__(self, settings: Settings):
        self.settings = settings

    def execute(self, tool: str, payload: dict, timeout: int = 30) -> ExecutionResult:
        started = time.monotonic()
        network = "none" if tool == "scope_review" else self.settings.docker_network
        command = [
            "docker",
            "run",
            "--rm",
            "--network",
            network,
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=16m",
            "--pids-limit",
            "64",
            "--memory",
            "256m",
            "--cpus",
            "0.5",
            "--user",
            "65532:65532",
            "--env",
            "PYTHONDONTWRITEBYTECODE=1",
            "--env",
            f"POWERDOZE_REQUEST_TIMEOUT={self.settings.request_timeout}",
            "--env",
            f"POWERDOZE_MAX_RESPONSE_BYTES={self.settings.max_response_bytes}",
            self.settings.docker_image,
            "python",
            "-m",
            "app.tool_runner",
            json.dumps(payload),
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=max(timeout + 15, 60),
                check=False,
            )
        except subprocess.TimeoutExpired:
            return ExecutionResult(False, {}, "Docker tool execution timed out", int((time.monotonic() - started) * 1000))
        except OSError as exc:
            return ExecutionResult(False, {}, f"Docker executor failed: {exc}", int((time.monotonic() - started) * 1000))
        result = _decode_output(completed.stdout)
        if completed.returncode != 0:
            detail = completed.stderr.strip()[-2000:]
            if detail or result.ok:
                result = ExecutionResult(False, result.output, detail or "Docker tool runner failed", 0)
        return ExecutionResult(result.ok, result.output, result.error, int((time.monotonic() - started) * 1000))


def get_executor(settings: Settings):
    if settings.executor == "docker":
        return DockerExecutor(settings)
    if settings.executor == "local":
        return LocalExecutor(settings)
    raise ValueError(f"Unsupported executor: {settings.executor}")
