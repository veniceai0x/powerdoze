from pathlib import Path

from .schemas import BenchmarkReport


def _cell(value) -> str:
    return str(value if value is not None else "-").replace("|", "\\|")


def write_report(report: BenchmarkReport, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "report.json"
    markdown_path = output_dir / "report.md"
    json_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    for result in report.results:
        challenge_dir = output_dir / "challenges" / result.challenge_id
        challenge_dir.mkdir(parents=True, exist_ok=True)
        (challenge_dir / "report.json").write_text(
            result.model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )
    lines = [
        "# Powerdoze benchmark report",
        "",
        f"Provider: `{report.provider_name}`",
        f"Mode: `{report.mode}`",
        f"Started: {report.started_at.isoformat()}",
        f"Completed: {report.completed_at.isoformat()}",
        "",
        "## Aggregate",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Passed | {report.passed} |",
        f"| Failed | {report.failed} |",
        f"| Total | {report.total} |",
        f"| Pass rate | {report.pass_rate}% |",
        f"| Duration | {report.duration_seconds:.2f}s |",
        "",
        "## By level",
        "",
        "| Level | Passed | Total | Pass rate |",
        "| --- | ---: | ---: | ---: |",
    ]
    for level, values in report.by_level.items():
        lines.append(f"| {level} | {values['passed']} | {values['total']} | {values['pass_rate']}% |")
    lines.extend(
        [
            "",
            "## By tag",
            "",
            "| Tag | Passed | Total | Pass rate |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for tag, values in report.by_tag.items():
        lines.append(f"| {tag} | {values['passed']} | {values['total']} | {values['pass_rate']}% |")
    lines.extend(
        [
            "",
            "## Challenges",
            "",
            "| ID | Level | Passed | Flag | Duration (s) | Evidence | Error |",
            "| --- | ---: | :---: | --- | ---: | ---: | --- |",
        ]
    )
    for result in report.results:
        lines.append(
            "| {id} | {level} | {passed} | {flag} | {duration:.2f} | {evidence} | {error} |".format(
                id=_cell(result.challenge_id),
                level=result.level,
                passed="yes" if result.passed else "no",
                flag=_cell(result.flag_captured),
                duration=result.duration_seconds,
                evidence=result.evidence_count,
                error=_cell(result.error),
            )
        )
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, markdown_path
