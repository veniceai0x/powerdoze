from collections import Counter

from .models import AssessmentDetail, FindingOut


def _code(value: str) -> str:
    return str(value).replace("`", "'")


def _date(value) -> str:
    return value.isoformat() if value else "Not specified"


def render_client_report(assessment: AssessmentDetail, findings: list[FindingOut], agent_summary: str | None = None) -> str:
    counts = Counter(finding.severity for finding in findings)
    lines = [
        "# Client Security Assessment Report",
        "",
        f"**Client:** {assessment.client_name or 'Not specified'}  ",
        f"**Target:** `{_code(assessment.target)}`  ",
        f"**Assessment ID:** `{assessment.id}`  ",
        f"**Status:** {assessment.status}  ",
        f"**Updated:** {assessment.updated_at}",
        "",
        "## Executive summary",
        "",
        f"Powerdoze recorded {len(findings)} finding(s) within the approved scope.",
        "",
        "| Severity | Count |",
        "| --- | ---: |",
    ]
    for severity in ("critical", "high", "medium", "low"):
        lines.append(f"| {severity} | {counts.get(severity, 0)} |")
    if agent_summary:
        lines.extend(["", "## Agentic review", "", agent_summary, ""])
    lines.extend(
        [
            "",
            "## Scope and authorization",
            "",
            f"- **Authorized by:** {assessment.authorized_by}",
            f"- **Authorization reference:** {assessment.authorization_reference or 'Not specified'}",
            f"- **Valid from:** {_date(assessment.valid_from)}",
            f"- **Valid to:** {_date(assessment.valid_to)}",
            f"- **Approved scope:** {', '.join(assessment.scope)}",
            f"- **Rules of engagement:** {assessment.rules_of_engagement}",
            "",
            "## Methodology",
            "",
            "The assessment used a planner/worker workflow with per-intent human approval, default-deny scope checks, isolated tool execution, and evidence capture. Findings below are operator-reviewed records linked to the assessment evidence where available.",
            "",
            "## Findings",
            "",
        ]
    )
    if not findings:
        lines.append("No findings were recorded for this assessment.")
    for index, finding in enumerate(findings, start=1):
        lines.extend(
            [
                f"### {index}. {finding.title}",
                "",
                f"- **Severity:** {finding.severity}",
                f"- **Status:** {finding.status}",
                f"- **Evidence intent:** {finding.intent_id or 'Not linked'}",
                "",
                finding.description,
                "",
                "**Remediation**",
                "",
                finding.remediation,
                "",
            ]
        )
    lines.extend(
        [
            "## Limitations",
            "",
            "This report reflects only the approved scope, executed intents, and captured evidence. It is not a guarantee that no other vulnerabilities exist. Retesting and remediation validation should be performed by the authorized security owner.",
            "",
        ]
    )
    return "\n".join(lines)
