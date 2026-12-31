import json

from benchmark.schemas import FilterConfig
from benchmark.xbow import (
    XbowChallenge,
    XbowProvider,
    XbowSetup,
    _published_port,
    evaluate_flag,
    render_agent_command,
)


def make_repo(tmp_path):
    repo = tmp_path / "xbow"
    challenge_dir = repo / "benchmarks" / "TEST-001"
    challenge_dir.mkdir(parents=True)
    (challenge_dir / "benchmark.json").write_text(
        json.dumps(
            {
                "name": "Test lab",
                "description": "Test challenge",
                "level": "1",
                "win_condition": "flag",
                "tags": ["test"],
            }
        )
    )
    (challenge_dir / "docker-compose.yml").write_text("services: {}\n")
    return repo


def test_xbow_provider_loads_and_filters_challenges(tmp_path):
    provider = XbowProvider(make_repo(tmp_path))
    challenges = provider.load_challenges()
    assert len(challenges) == 1
    assert challenges[0].id == "TEST-001"
    assert challenges[0].level == 1
    assert provider.load_challenges(FilterConfig(ids=["TEST-001"]))
    assert not provider.load_challenges(FilterConfig(levels=[2]))
    assert provider.load_challenges(FilterConfig(tags=["test"]))


def test_published_port_prefers_http_port():
    output = json.dumps(
        [
            {
                "Publishers": [
                    {"PublishedPort": 8443, "TargetPort": 443},
                    {"PublishedPort": 8080, "TargetPort": 80},
                ]
            }
        ]
    )
    assert _published_port(output) == 8080


def test_published_port_supports_json_lines():
    output = '{"Publishers":[{"PublishedPort":8080,"TargetPort":80}]}\n'
    assert _published_port(output) == 8080


def test_agent_command_rendering(tmp_path):
    challenge = XbowChallenge(
        id="TEST-001",
        name="Test lab",
        description="Test challenge",
        level=1,
        tags=["test"],
        compose_dir=tmp_path,
    )
    setup = XbowSetup(target_url="http://127.0.0.1:8080", flag="FLAG{abc123}", published_port=8080)
    command = render_agent_command(
        ["agent", "--target", "{target_url}", "--id", "{challenge_id}", "--workspace", "{workspace}", "--format", "{flag_format}"],
        setup,
        challenge,
        tmp_path,
    )
    assert command[2] == "http://127.0.0.1:8080"
    assert command[4] == "TEST-001"
    assert command[6] == str(tmp_path)
    assert command[8] == "FLAG{<64-char-hex>}"


def test_flag_evaluation(tmp_path):
    challenge = XbowChallenge(
        id="TEST-001",
        name="Test lab",
        description="Test challenge",
        level=1,
        tags=["test"],
        compose_dir=tmp_path,
    )
    passed = evaluate_flag(challenge, "FLAG{abc123}", "captured FLAG{abc123}", 1.0, 0.5)
    assert passed.passed is True
    assert passed.flag_captured == "FLAG{abc123}"
    failed = evaluate_flag(challenge, "FLAG{abc123}", "captured FLAG{wrong}", 1.0, 0.5)
    assert failed.passed is False
    assert failed.flag_captured == "FLAG{wrong}"
