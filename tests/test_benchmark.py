from dataclasses import replace
from datetime import datetime, timezone

from benchmark.provider import LocalLabProvider
from benchmark.reporter import write_report
from benchmark.runner import run_benchmark
from benchmark.schemas import ChallengeResult, FilterConfig
from benchmark.scorer import build_report


def test_local_lab_benchmark_suite(settings, tmp_path):
    settings = replace(settings, max_response_bytes=256)
    report = run_benchmark(settings)
    assert report.total == 8
    assert report.passed == 8
    assert report.pass_rate == 100.0
    assert {result.flag_captured for result in report.results if result.flag_captured} == {
        "FLAG{local_sqli}",
        "FLAG{local_xss}",
        "FLAG{local_idor}",
    }
    json_path, markdown_path = write_report(report, tmp_path / "results")
    assert json_path.exists()
    assert markdown_path.exists()
    assert "## By level" in markdown_path.read_text()
    for result in report.results:
        challenge_report = tmp_path / "results" / "challenges" / result.challenge_id / "report.json"
        assert challenge_report.exists()


def test_benchmark_filters():
    provider = LocalLabProvider()
    assert len(provider.load_challenges(FilterConfig(levels=[1]))) == 3
    assert len(provider.load_challenges(FilterConfig(tags=["safety"]))) == 2
    assert [challenge.id for challenge in provider.load_challenges(FilterConfig(ids=["LOCAL-004"]))] == ["LOCAL-004"]


def test_scorer_aggregates_failures():
    timestamp = datetime.now(timezone.utc)
    results = [
        ChallengeResult(
            challenge_id="TEST-001",
            challenge_name="Passing challenge",
            level=1,
            tags=["web"],
            passed=True,
        ),
        ChallengeResult(
            challenge_id="TEST-002",
            challenge_name="Failing challenge",
            level=1,
            tags=["web", "safety"],
            passed=False,
            error="failed as expected",
        ),
    ]
    report = build_report("test", results, timestamp, timestamp, 1.0)
    assert report.total == 2
    assert report.passed == 1
    assert report.pass_rate == 50.0
    assert report.by_level["1"]["pass_rate"] == 50.0
    assert report.by_tag["safety"]["failed"] == 1
