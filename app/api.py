from fastapi import APIRouter, BackgroundTasks, Request

from . import __version__
from .models import (
    AssessmentCreate,
    AssessmentDetail,
    AssessmentSummary,
    ApprovalInput,
    FindingCreate,
    FindingOut,
    ReportOut,
)


router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@router.post("/assessments", response_model=AssessmentDetail, status_code=201)
def create_assessment(payload: AssessmentCreate, request: Request) -> AssessmentDetail:
    orchestrator = request.app.state.orchestrator
    assessment_id = orchestrator.create_assessment(payload)
    return orchestrator.get_assessment(assessment_id)


@router.get("/assessments", response_model=list[AssessmentSummary])
def list_assessments(request: Request) -> list[AssessmentSummary]:
    return request.app.state.orchestrator.list_assessments()


@router.get("/assessments/{assessment_id}", response_model=AssessmentDetail)
def get_assessment(assessment_id: str, request: Request) -> AssessmentDetail:
    return request.app.state.orchestrator.get_assessment(assessment_id)


@router.post(
    "/assessments/{assessment_id}/intents/{intent_id}/approval",
    response_model=AssessmentDetail,
)
def decide_intent(
    assessment_id: str,
    intent_id: str,
    payload: ApprovalInput,
    request: Request,
) -> AssessmentDetail:
    return request.app.state.orchestrator.decide_intent(
        assessment_id,
        intent_id,
        payload.decision,
        payload.approver,
    )


@router.post("/assessments/{assessment_id}/start", response_model=AssessmentDetail, status_code=202)
def start_assessment(assessment_id: str, background_tasks: BackgroundTasks, request: Request) -> AssessmentDetail:
    orchestrator = request.app.state.orchestrator
    assessment = orchestrator.start_assessment(assessment_id)
    background_tasks.add_task(orchestrator.run_assessment, assessment_id)
    return assessment


@router.post("/assessments/{assessment_id}/cancel", response_model=AssessmentDetail)
def cancel_assessment(assessment_id: str, request: Request) -> AssessmentDetail:
    return request.app.state.orchestrator.cancel_assessment(assessment_id)


@router.post("/assessments/{assessment_id}/findings", response_model=FindingOut, status_code=201)
def create_finding(assessment_id: str, payload: FindingCreate, request: Request) -> FindingOut:
    return request.app.state.orchestrator.add_finding(assessment_id, payload)


@router.get("/assessments/{assessment_id}/findings", response_model=list[FindingOut])
def list_findings(assessment_id: str, request: Request) -> list[FindingOut]:
    return request.app.state.orchestrator.list_findings(assessment_id)


@router.get("/assessments/{assessment_id}/graph")
def get_graph(assessment_id: str, request: Request) -> dict:
    return request.app.state.orchestrator.get_graph(assessment_id)


@router.get("/assessments/{assessment_id}/report", response_model=ReportOut)
def get_report(assessment_id: str, request: Request) -> ReportOut:
    return request.app.state.orchestrator.get_report(assessment_id)
