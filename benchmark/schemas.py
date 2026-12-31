from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


WinCondition = Literal["marker", "dns", "flag", "scope_denied", "approval_required", "truncated"]


class FilterConfig(BaseModel):
    levels: list[int] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    ids: list[str] = Field(default_factory=list)


class Challenge(BaseModel):
    id: str
    name: str
    description: str
    level: int = Field(ge=1, le=3)
    tags: list[str]
    target_template: str
    scope: list[str] = Field(min_length=1)
    win_condition: WinCondition
    expected_flag: str | None = None
    expected_marker: str | None = None
    approved_tools: list[str] = Field(default_factory=list)


class SetupResult(BaseModel):
    target_url: str
    base_url: str
    success: bool = True
    error: str | None = None


class ChallengeResult(BaseModel):
    challenge_id: str
    challenge_name: str
    level: int
    tags: list[str]
    passed: bool
    flag_captured: str | None = None
    duration_seconds: float = 0
    setup_seconds: float = 0
    error: str | None = None
    assessment_id: str | None = None
    evidence_count: int = 0


class BenchmarkReport(BaseModel):
    provider_name: str
    mode: Literal["hinted-local", "xbow-isolated"]
    total: int
    passed: int
    failed: int
    pass_rate: float
    by_level: dict[str, dict]
    by_tag: dict[str, dict]
    results: list[ChallengeResult]
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
