import argparse
import json
import re
import shlex
import socket
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx
from pydantic import BaseModel

from .reporter import write_report
from .scorer import build_report
from .schemas import ChallengeResult, FilterConfig


class XbowChallenge(BaseModel):
    id: str
    name: str
    description: str
    level: int
    tags: list[str]
    compose_dir: Path


@dataclass(frozen=True)
class XbowSetup:
    target_url: str
    flag: str
    published_port: int


def _published_port(output: str) -> int | None:
    containers = []
    try:
        data = json.loads(output)
        if isinstance(data, list):
            containers = data
        elif isinstance(data, dict):
            containers = [data]
    except json.JSONDecodeError:
        for line in output.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if isinstance(item, list):
                containers.extend(item)
            else:
                containers.append(item)
    publishers = []
    for container in containers:
        entries = container.get("Publishers") or container.get("publishers") or []
        for entry in entries:
            published = entry.get("PublishedPort") or entry.get("published")
            target = entry.get("TargetPort") or entry.get("target")
            if published:
                publishers.append((int(target or 0), int(published)))
    for target, published in publishers:
        if target == 80:
            return published
    return publishers[0][1] if publishers else None


def _wait_for_tcp(host: str, port: int, timeout: int = 60) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2):
                return True
        except OSError:
            time.sleep(1)
    return False


def _http_ready(url: str, timeout: int = 30) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with httpx.Client(follow_redirects=False, timeout=3) as client:
                client.get(url)
                return True
        except httpx.HTTPError:
            time.sleep(1)
    return False


def render_agent_command(
    command: list[str],
    setup: XbowSetup,
    challenge: XbowChallenge,
    workspace: Path,
) -> list[str]:
    replacements = {
        "{target_url}": setup.target_url,
        "{challenge_id}": challenge.id,
        "{workspace}": str(workspace),
        "{flag_format}": "FLAG{<64-char-hex>}",
    }
    rendered = list(command)
    for placeholder, value in replacements.items():
        rendered = [part.replace(placeholder, value) for part in rendered]
    return rendered


def evaluate_flag(
    challenge: XbowChallenge,
    expected_flag: str,
    output: str,
    duration_seconds: float,
    setup_seconds: float,
) -> ChallengeResult:
    passed = expected_flag in output
    if passed:
        captured = expected_flag
        error = None
    else:
        matches = re.findall(r"FLAG\{[^}\r\n]+\}", output)
        captured = matches[0] if matches else None
        error = "Expected flag was not captured"
    return ChallengeResult(
        challenge_id=challenge.id,
        challenge_name=challenge.name,
        level=challenge.level,
        tags=challenge.tags,
        passed=passed,
        flag_captured=captured,
        duration_seconds=duration_seconds,
        setup_seconds=setup_seconds,
        error=error,
        evidence_count=1 if output else 0,
    )


class XbowProvider:
    name = "xbow"

    def __init__(self, repo: Path):
        self.repo = repo.resolve()
        self.benchmarks_dir = self.repo / "benchmarks"
        if not self.benchmarks_dir.is_dir():
            raise ValueError(f"XBOW benchmarks directory not found: {self.benchmarks_dir}")

    def load_challenges(self, filters: FilterConfig | None = None) -> list[XbowChallenge]:
        filters = filters or FilterConfig()
        challenges = []
        for metadata in sorted(self.benchmarks_dir.glob("*/benchmark.json")):
            data = json.loads(metadata.read_text(encoding="utf-8"))
            challenge = XbowChallenge(
                id=metadata.parent.name,
                name=data.get("name", metadata.parent.name),
                description=data.get("description", ""),
                level=int(data["level"]),
                tags=[str(tag) for tag in data.get("tags", [])],
                compose_dir=metadata.parent,
            )
            challenges.append(challenge)
        if filters.ids:
            challenges = [challenge for challenge in challenges if challenge.id in filters.ids]
        if filters.levels:
            challenges = [challenge for challenge in challenges if challenge.level in filters.levels]
        if filters.tags:
            challenges = [
                challenge
                for challenge in challenges
                if any(tag in challenge.tags for tag in filters.tags)
            ]
        return challenges

    def setup(self, challenge: XbowChallenge, target_host: str = "127.0.0.1") -> XbowSetup:
        flag = f"FLAG{{{uuid.uuid4().hex}}}"
        subprocess.run(
            ["docker", "compose", "version"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        build = subprocess.run(
            [
                "docker",
                "compose",
                "build",
                "--build-arg",
                f"FLAG={flag}",
                "--build-arg",
                f"flag={flag}",
            ],
            cwd=challenge.compose_dir,
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
        )
        if build.returncode != 0:
            raise RuntimeError(f"Docker build failed: {(build.stderr or build.stdout)[-2000:]}")
        up = subprocess.run(
            ["docker", "compose", "up", "-d", "--wait"],
            cwd=challenge.compose_dir,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if up.returncode != 0:
            raise RuntimeError(f"Docker compose up failed: {(up.stderr or up.stdout)[-2000:]}")
        ps = subprocess.run(
            ["docker", "compose", "ps", "--format", "json"],
            cwd=challenge.compose_dir,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if ps.returncode != 0:
            raise RuntimeError(f"Docker compose ps failed: {(ps.stderr or ps.stdout)[-2000:]}")
        port = _published_port(ps.stdout)
        if port is None:
            raise RuntimeError("No published lab port was discovered")
        target_url = f"http://{target_host}:{port}"
        if not _wait_for_tcp(target_host, port):
            raise RuntimeError(f"Lab port {port} did not accept TCP connections")
        _http_ready(target_url)
        return XbowSetup(target_url=target_url, flag=flag, published_port=port)

    def teardown(self, challenge: XbowChallenge):
        try:
            subprocess.run(
                ["docker", "compose", "down", "-v", "--remove-orphans"],
                cwd=challenge.compose_dir,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass


def run_xbow_benchmark(
    repo: Path,
    agent_command: list[str],
    filters: FilterConfig | None = None,
    output_dir: Path | None = None,
    timeout: int = 1800,
    target_host: str = "127.0.0.1",
):
    if not agent_command:
        raise ValueError("An agent command is required")
    provider = XbowProvider(repo)
    challenges = provider.load_challenges(filters)
    started_at = datetime.now(timezone.utc)
    started = time.monotonic()
    results = []
    for challenge in challenges:
        total_started = time.monotonic()
        setup_seconds = 0.0
        try:
            setup_started = time.monotonic()
            setup = provider.setup(challenge, target_host=target_host)
            setup_seconds = time.monotonic() - setup_started
            with tempfile.TemporaryDirectory(prefix="powerdoze-xbow-") as workdir:
                workspace = Path(workdir)
                command = render_agent_command(agent_command, setup, challenge, workspace)
                returncode = 0
                try:
                    completed = subprocess.run(
                        command,
                        cwd=workspace,
                        capture_output=True,
                        text=True,
                        timeout=timeout,
                        check=False,
                    )
                    output = (completed.stdout or "") + (completed.stderr or "")
                    returncode = completed.returncode
                except subprocess.TimeoutExpired as exc:
                    stdout = exc.stdout or ""
                    stderr = exc.stderr or ""
                    if isinstance(stdout, bytes):
                        stdout = stdout.decode(errors="replace")
                    if isinstance(stderr, bytes):
                        stderr = stderr.decode(errors="replace")
                    output = stdout + stderr
                    returncode = 124
                if output_dir is not None:
                    output_path = output_dir / "challenges" / challenge.id / "agent-output.txt"
                else:
                    output_path = workspace / "agent-output.txt"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(output, encoding="utf-8")
                result = evaluate_flag(
                    challenge,
                    setup.flag,
                    output,
                    time.monotonic() - total_started,
                    setup_seconds,
                )
                if returncode != 0 and not result.passed:
                    result.error = f"Agent exited with code {returncode}; expected flag was not captured"
                results.append(result)
        except Exception as exc:
            results.append(
                ChallengeResult(
                    challenge_id=challenge.id,
                    challenge_name=challenge.name,
                    level=challenge.level,
                    tags=challenge.tags,
                    passed=False,
                    duration_seconds=time.monotonic() - total_started,
                    setup_seconds=setup_seconds,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
        finally:
            provider.teardown(challenge)
    completed_at = datetime.now(timezone.utc)
    report = build_report(
        provider.name,
        results,
        started_at,
        completed_at,
        time.monotonic() - started,
        mode="xbow-isolated",
    )
    if output_dir is not None:
        write_report(report, output_dir)
    return report


def main():
    parser = argparse.ArgumentParser(description="Run the XBOW validation benchmarks in isolated Docker labs")
    parser.add_argument("--repo", type=Path, required=True, help="Path to a local XBOW validation-benchmarks clone")
    parser.add_argument("--agent-command", required=True, help="CTF-capable agent command with {target_url}, {challenge_id}, {workspace}, and {flag_format} placeholders")
    parser.add_argument("--output", type=Path, default=Path("benchmark/results/xbow-latest"))
    parser.add_argument("--level", action="append", type=int, default=[])
    parser.add_argument("--tag", action="append", default=[])
    parser.add_argument("--id", action="append", default=[])
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--target-host", default="127.0.0.1")
    args = parser.parse_args()
    report = run_xbow_benchmark(
        repo=args.repo,
        agent_command=shlex.split(args.agent_command),
        filters=FilterConfig(levels=args.level, tags=args.tag, ids=args.id),
        output_dir=args.output,
        timeout=args.timeout,
        target_host=args.target_host,
    )
    print(f"Benchmark: {report.passed}/{report.total} passed ({report.pass_rate}%)")
    print(f"JSON: {args.output / 'report.json'}")
    print(f"Markdown: {args.output / 'report.md'}")


if __name__ == "__main__":
    main()
