import subprocess

from app.executor import DockerExecutor, LocalExecutor


def test_local_executor_runs_scope_review_in_subprocess(settings):
    executor = LocalExecutor(settings)
    result = executor.execute(
        "scope_review",
        {
            "tool": "scope_review",
            "input": {"target": "example.com", "host": "example.com"},
            "scope": ["example.com"],
        },
    )
    assert result.ok is True
    assert result.output["host"] == "example.com"


def test_local_executor_denies_out_of_scope_tool(settings):
    executor = LocalExecutor(settings)
    result = executor.execute(
        "http_probe",
        {
            "tool": "http_probe",
            "input": {"url": "http://example.com/"},
            "scope": ["127.0.0.1"],
        },
    )
    assert result.ok is False
    assert "outside the approved scope" in result.error


def test_docker_executor_uses_isolation_flags(settings, monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return subprocess.CompletedProcess(
            command,
            0,
            stdout='{"ok": true, "result": {"host": "example.com"}}',
            stderr="",
        )

    monkeypatch.setattr("app.executor.subprocess.run", fake_run)
    result = DockerExecutor(settings).execute(
        "scope_review",
        {
            "tool": "scope_review",
            "input": {"target": "example.com", "host": "example.com"},
            "scope": ["example.com"],
        },
    )
    assert result.ok is True
    command = captured["command"]
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert "--read-only" in command
    assert command[command.index("--user") + 1] == "65532:65532"
