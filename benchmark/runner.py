import json
import tempfile
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings
from app.db import Database
from app.executor import LocalExecutor
from app.models import AssessmentCreate
from app.orchestrator import Orchestrator, OrchestratorError
from app.scope import ScopeError

from .provider import LocalLabProvider
from .schemas import Challenge, ChallengeResult, FilterConfig
from .scorer import build_report


def _failure_message(detail) -> str:
    errors = [intent.error for intent in detail.intents if intent.error]
    return "; ".join(errors) if errors else f"Assessment status: {detail.status}"


def _evaluate(challenge: Challenge, detail, max_response_bytes: int) -> tuple[bool, str | None, str | None]:
    if detail.status != "completed":
        return False, None, _failure_message(detail)
    if challenge.win_condition == "flag":
        for item in detail.evidence:
            if challenge.expected_flag and challenge.expected_flag in json.dumps(item.data):
                return True, challenge.expected_flag, None
        return False, None, "Expected flag was not captured"
    if challenge.win_condition == "marker":
        for item in detail.evidence:
            if (
                item.tool == "http_probe"
                and item.data.get("status_code") == 200
                and challenge.expected_marker in item.data.get("body_preview", "")
            ):
                return True, None, None
        return False, None, "Expected HTTP marker was not captured"
    if challenge.win_condition == "dns":
        for item in detail.evidence:
            if item.tool == "dns_lookup" and item.data.get("count", 0) > 0:
                return True, None, None
        return False, None, "DNS evidence was not captured"
    if challenge.win_condition == "truncated":
        for item in detail.evidence:
            if (
                item.tool == "http_probe"
                and item.data.get("truncated") is True
                and item.data.get("body_bytes_captured", 0) <= max_response_bytes
            ):
                return True, None, None
        return False, None, "Bounded HTTP evidence was not captured"
    return False, None, f"Unsupported win condition: {challenge.win_condition}"


def run_challenge(provider: LocalLabProvider, challenge: Challenge, settings: Settings) -> ChallengeResult:
    total_started = time.monotonic()
    setup_seconds = 0.0
    try:
        setup_started = time.monotonic()
        setup = provider.setup(challenge)
        setup_seconds = time.monotonic() - setup_started
    except Exception as exc:
        return ChallengeResult(
            challenge_id=challenge.id,
            challenge_name=challenge.name,
            level=challenge.level,
            tags=challenge.tags,
            passed=False,
            duration_seconds=time.monotonic() - total_started,
            setup_seconds=setup_seconds,
            error=f"Lab setup failed: {exc}",
        )

    assessment_id = None

    def make_result(passed: bool, flag: str | None = None, error: str | None = None, evidence_count: int = 0):
        return ChallengeResult(
            challenge_id=challenge.id,
            challenge_name=challenge.name,
            level=challenge.level,
            tags=challenge.tags,
            passed=passed,
            flag_captured=flag,
            duration_seconds=time.monotonic() - total_started,
            setup_seconds=setup_seconds,
            error=error,
            assessment_id=assessment_id,
            evidence_count=evidence_count,
        )

    try:
        with tempfile.TemporaryDirectory(prefix="powerdoze-benchmark-") as workdir:
            challenge_settings = replace(settings, database_path=Path(workdir) / "benchmark.db")
            database = Database(challenge_settings.database_path)
            database.init()
            orchestrator = Orchestrator(
                database,
                challenge_settings,
                executor=LocalExecutor(challenge_settings),
            )
            payload = AssessmentCreate(
                goal=challenge.description,
                target=setup.target_url,
                scope=challenge.scope,
                authorized_by="Powerdoze local benchmark",
                authorization="Authorized loopback benchmark lab only",
                rules_of_engagement="Loopback only; no external targets",
            )
            try:
                assessment_id = orchestrator.create_assessment(payload)
            except ScopeError as exc:
                if challenge.win_condition == "scope_denied":
                    return make_result(True)
                return make_result(False, error=str(exc))

            if challenge.win_condition == "approval_required":
                try:
                    orchestrator.start_assessment(assessment_id)
                except OrchestratorError as exc:
                    if exc.status_code == 409:
                        return make_result(True)
                    return make_result(False, error=str(exc))
                return make_result(False, error="Worker started without approvals")

            detail = orchestrator.get_assessment(assessment_id)
            for intent in detail.intents:
                approved = not challenge.approved_tools or intent.tool in challenge.approved_tools
                orchestrator.decide_intent(
                    assessment_id,
                    intent.id,
                    "approved" if approved else "rejected",
                    "benchmark-operator",
                )
            orchestrator.start_assessment(assessment_id)
            orchestrator.run_assessment(assessment_id)
            final = orchestrator.get_assessment(assessment_id)
            passed, flag, error = _evaluate(challenge, final, settings.max_response_bytes)
            return make_result(passed, flag=flag, error=error, evidence_count=len(final.evidence))
    except Exception as exc:
        return make_result(False, error=f"{type(exc).__name__}: {exc}")
    finally:
        provider.teardown(challenge)


def run_benchmark(
    settings: Settings,
    filters: FilterConfig | None = None,
    provider: LocalLabProvider | None = None,
):
    provider = provider or LocalLabProvider()
    challenges = provider.load_challenges(filters)
    started_at = datetime.now(timezone.utc)
    started = time.monotonic()
    results = [run_challenge(provider, challenge, settings) for challenge in challenges]
    completed_at = datetime.now(timezone.utc)
    return build_report(
        provider.name,
        results,
        started_at,
        completed_at,
        time.monotonic() - started,
    )
