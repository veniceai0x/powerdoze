from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AssessmentCreate(BaseModel):
    goal: str = Field(min_length=3, max_length=500)
    target: str = Field(min_length=1, max_length=2048)
    scope: list[str] = Field(min_length=1, max_length=50)
    authorized_by: str = Field(min_length=1, max_length=200)
    authorization: str = Field(min_length=10, max_length=2000)
    rules_of_engagement: str = Field(min_length=10, max_length=2000)

    @field_validator("goal", "target", "authorized_by", "authorization", "rules_of_engagement")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("scope")
    @classmethod
    def strip_scope(cls, values: list[str]) -> list[str]:
        return [value.strip() for value in values if value.strip()]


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
    authorization: str
    rules_of_engagement: str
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
