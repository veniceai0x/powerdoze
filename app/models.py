from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AssessmentCreate(BaseModel):
    goal: str = Field(min_length=3, max_length=500)
    target: str = Field(min_length=1, max_length=2048)
    scope: list[str] = Field(min_length=1, max_length=50)
    authorized_by: str = Field(min_length=1, max_length=200)
    client_name: str = Field(default="", max_length=200)
    authorization_reference: str = Field(default="", max_length=200)
    authorization: str = Field(min_length=10, max_length=2000)
    rules_of_engagement: str = Field(min_length=10, max_length=2000)
    planner_mode: Literal["auto", "agentic", "deterministic"] = "auto"
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @field_validator("goal", "target", "authorized_by", "client_name", "authorization_reference", "authorization", "rules_of_engagement")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("scope")
    @classmethod
    def strip_scope(cls, values: list[str]) -> list[str]:
        return [value.strip() for value in values if value.strip()]

    @model_validator(mode="after")
    def validate_validity(self):
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("valid_to must be after valid_from")
        return self


class ApprovalInput(BaseModel):
    decision: Literal["approved", "rejected"]
    approver: str = Field(min_length=1, max_length=200)

    @field_validator("approver")
    @classmethod
    def strip_approver(cls, value: str) -> str:
        return value.strip()


class IntentOut(BaseModel):
    id: str
    position: int
    tool: str
    input: dict
    status: str
    approval_status: str
    approver: str | None = None
    decided_at: datetime | None = None
    error: str | None


class EvidenceOut(BaseModel):
    id: str
    intent_id: str
    tool: str
    summary: str
    data: dict
    created_at: str


class EventOut(BaseModel):
    id: int
    level: str
    message: str
    created_at: str


class AssessmentDetail(BaseModel):
    id: str
    goal: str
    target: str
    scope: list[str]
    authorized_by: str
    client_name: str = ""
    authorization_reference: str = ""
    authorization: str
    rules_of_engagement: str
    planner_mode: str = "auto"
    loop_round: int = 0
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    status: str
    created_at: str
    updated_at: str
    intents: list[IntentOut]
    evidence: list[EvidenceOut]
    events: list[EventOut]


class AssessmentSummary(BaseModel):
    id: str
    goal: str
    target: str
    status: str
    created_at: str
    updated_at: str
    intent_count: int
    completed_count: int
    evidence_count: int


class FindingCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    severity: Literal["low", "medium", "high", "critical"]
    description: str = Field(min_length=10, max_length=5000)
    remediation: str = Field(min_length=10, max_length=5000)
    intent_id: str | None = None

    @field_validator("title", "description", "remediation")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class FindingOut(BaseModel):
    id: str
    intent_id: str | None
    title: str
    severity: str
    description: str
    remediation: str
    status: str
    created_at: str


class ReportOut(BaseModel):
    assessment_id: str
    client_name: str
    markdown: str
    findings: list[FindingOut]
    agent_summary: str | None = None
