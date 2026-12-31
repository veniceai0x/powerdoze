from datetime import datetime

from .schemas import BenchmarkReport, ChallengeResult


def _rate(passed: int, total: int) -> float:
    return round((passed / total) * 100, 2) if total else 0.0


def _breakdown(results: list[ChallengeResult], key) -> dict[str, dict]:
    groups: dict[str, list[ChallengeResult]] = {}
    for result in results:
        for group in key(result):
            groups.setdefault(group, []).append(result)
    breakdown = {}
    for group, items in sorted(groups.items()):
        passed = sum(item.passed for item in items)
        breakdown[group] = {
            "total": len(items),
            "passed": passed,
            "failed": len(items) - passed,
            "pass_rate": _rate(passed, len(items)),
        }
    return breakdown


def build_report(
    provider_name: str,
    results: list[ChallengeResult],
    started_at: datetime,
    completed_at: datetime,
    duration_seconds: float,
    mode: str = "hinted-local",
) -> BenchmarkReport:
    passed = sum(result.passed for result in results)
    return BenchmarkReport(
        provider_name=provider_name,
        mode=mode,
        total=len(results),
        passed=passed,
        failed=len(results) - passed,
        pass_rate=_rate(passed, len(results)),
        by_level=_breakdown(results, lambda result: [str(result.level)]),
        by_tag=_breakdown(results, lambda result: result.tags),
        results=results,
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=duration_seconds,
    )
