import json
import uuid
from datetime import datetime, timezone

from .agent import AgentError, plan_with_agent, review_assessment
from .config import Settings
from .db import Database
from .executor import ExecutionResult, get_executor
from .graph import GraphStore
from .models import (
    AssessmentCreate,
    AssessmentDetail,
    AssessmentSummary,
    EvidenceOut,
    EventOut,
    FindingCreate,
    FindingOut,
    IntentOut,
    ReportOut,
)
from .planner import plan_assessment
from .reporting import render_client_report
from .scope import Scope, ScopeError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _parse_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class OrchestratorError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class Orchestrator:
    def __init__(self, db: Database, settings: Settings, executor=None):
        self.db = db
        self.settings = settings
        self.executor = executor or get_executor(settings)
        self.graph = GraphStore(db)

    def create_assessment(self, data: AssessmentCreate) -> str:
        Scope(data.scope)
        planner_note = "deterministic"
        if data.planner_mode == "agentic" and not self.settings.llm_url:
            raise OrchestratorError("Agentic planner requested but LLM is not configured", 422)
        if data.planner_mode != "deterministic" and self.settings.llm_url:
            try:
                specs = plan_with_agent(data, self.settings)
                planner_note = "agentic"
            except (AgentError, ScopeError) as exc:
                specs = plan_assessment(data.target, data.scope)
                planner_note = f"deterministic fallback: {exc}"
        else:
            specs = plan_assessment(data.target, data.scope)
        assessment_id = _new_id()
        timestamp = _now()
        with self.db.transaction() as connection:
            connection.execute(
                """
                INSERT INTO assessments (
                    id, goal, target, scope, authorized_by, client_name,
                    authorization_reference, authorization, rules_of_engagement,
                    planner_mode, loop_round, valid_from, valid_to, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assessment_id,
                    data.goal,
                    data.target,
                    json.dumps(data.scope),
                    data.authorized_by,
                    data.client_name,
                    data.authorization_reference,
                    data.authorization,
                    data.rules_of_engagement,
                    data.planner_mode,
                    0,
                    _iso(data.valid_from),
                    _iso(data.valid_to),
                    "pending_approval",
                    timestamp,
                    timestamp,
                ),
            )
            intent_ids = []
            for position, spec in enumerate(specs):
                intent_id = _new_id()
                intent_ids.append(intent_id)
                connection.execute(
                    """
                    INSERT INTO intents (
                        id, assessment_id, position, tool, input_json,
                        status, approval_status, error
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        intent_id,
                        assessment_id,
                        position,
                        spec.tool,
                        json.dumps(spec.input),
                        "pending",
                        "pending",
                    ),
                )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "info", f"Planner proposed {len(specs)} intents ({planner_note}); approval required", timestamp),
            )
        self.graph.assessment_created(assessment_id, data.goal)
        for position, intent_id in enumerate(intent_ids):
            self.graph.intent_created(assessment_id, intent_id, position, specs[position].tool)
        return assessment_id

    def list_assessments(self) -> list[AssessmentSummary]:
        rows = self.db.fetch_all(
            """
            SELECT a.*,
                   COUNT(DISTINCT i.id) AS intent_count,
                   COUNT(DISTINCT CASE WHEN i.status = 'completed' THEN i.id END) AS completed_count,
                   COUNT(DISTINCT e.id) AS evidence_count
            FROM assessments a
            LEFT JOIN intents i ON i.assessment_id = a.id
            LEFT JOIN evidence e ON e.assessment_id = a.id
            GROUP BY a.id
            ORDER BY a.created_at DESC
            """
        )
        return [
            AssessmentSummary(
                id=row["id"],
                goal=row["goal"],
                target=row["target"],
                status=row["status"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                intent_count=row["intent_count"],
                completed_count=row["completed_count"],
                evidence_count=row["evidence_count"],
            )
            for row in rows
        ]

    def get_assessment(self, assessment_id: str) -> AssessmentDetail:
        row = self.db.fetch_one("SELECT * FROM assessments WHERE id = ?", (assessment_id,))
        if row is None:
            raise OrchestratorError("Assessment not found", 404)
        intents = [
            IntentOut(
                id=item["id"],
                position=item["position"],
                tool=item["tool"],
                input=json.loads(item["input_json"]),
                status=item["status"],
                approval_status=item["approval_status"],
                approver=item["approver"],
                decided_at=_parse_datetime(item["decided_at"]),
                error=item["error"],
            )
            for item in self.db.fetch_all(
                "SELECT * FROM intents WHERE assessment_id = ? ORDER BY position", (assessment_id,)
            )
        ]
        evidence = [
            EvidenceOut(
                id=item["id"],
                intent_id=item["intent_id"],
                tool=item["tool"],
                summary=item["summary"],
                data=json.loads(item["data_json"]),
                created_at=item["created_at"],
            )
            for item in self.db.fetch_all(
                "SELECT * FROM evidence WHERE assessment_id = ? ORDER BY created_at, id", (assessment_id,)
            )
        ]
        events = [
            EventOut(id=item["id"], level=item["level"], message=item["message"], created_at=item["created_at"])
            for item in self.db.fetch_all(
                "SELECT * FROM events WHERE assessment_id = ? ORDER BY id", (assessment_id,)
            )
        ]
        return AssessmentDetail(
            id=row["id"],
            goal=row["goal"],
            target=row["target"],
            scope=json.loads(row["scope"]),
            authorized_by=row["authorized_by"],
            client_name=row["client_name"],
            authorization_reference=row["authorization_reference"],
            authorization=row["authorization"],
            rules_of_engagement=row["rules_of_engagement"],
            planner_mode=row["planner_mode"],
            loop_round=row["loop_round"],
            valid_from=_parse_datetime(row["valid_from"]),
            valid_to=_parse_datetime(row["valid_to"]),
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            intents=intents,
            evidence=evidence,
            events=events,
        )

    def decide_intent(self, assessment_id: str, intent_id: str, decision: str, approver: str) -> AssessmentDetail:
        assessment = self.get_assessment(assessment_id)
        if assessment.status != "pending_approval":
            raise OrchestratorError("Approvals can only be changed while an assessment is pending", 409)
        intent = next((item for item in assessment.intents if item.id == intent_id), None)
        if intent is None:
            raise OrchestratorError("Intent not found", 404)
        if intent.approval_status != "pending":
            raise OrchestratorError("Intent already has a decision", 409)
        timestamp = _now()
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE intents SET approval_status = ?, approver = ?, decided_at = ? WHERE id = ?",
                (decision, approver, timestamp, intent_id),
            )
            connection.execute(
                "UPDATE assessments SET updated_at = ? WHERE id = ?",
                (_now(), assessment_id),
            )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (
                    assessment_id,
                    "info",
                    f"Intent {intent.position + 1} ({intent.tool}) was {decision} by {approver}",
                    _now(),
                ),
            )
        return self.get_assessment(assessment_id)

    def start_assessment(self, assessment_id: str) -> AssessmentDetail:
        assessment = self.get_assessment(assessment_id)
        if assessment.status != "pending_approval":
            raise OrchestratorError("Only a pending assessment can be started", 409)
        if not assessment.intents:
            raise OrchestratorError("Assessment has no intents", 409)
        pending = [item for item in assessment.intents if item.approval_status == "pending"]
        if pending:
            raise OrchestratorError("Every intent must be approved or rejected before starting", 409)
        approved = [item for item in assessment.intents if item.approval_status == "approved" and item.status == "pending"]
        if not approved:
            raise OrchestratorError("At least one intent must be approved", 409)
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE assessments SET status = ?, updated_at = ? WHERE id = ?",
                ("running", _now(), assessment_id),
            )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "info", "Worker started with approved intents", _now()),
            )
        return self.get_assessment(assessment_id)

    def cancel_assessment(self, assessment_id: str) -> AssessmentDetail:
        assessment = self.get_assessment(assessment_id)
        if assessment.status in {"completed", "failed", "cancelled"}:
            raise OrchestratorError("Assessment is already finished", 409)
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE assessments SET status = ?, updated_at = ? WHERE id = ?",
                ("cancelled", _now(), assessment_id),
            )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "warning", "Assessment cancelled by operator", _now()),
            )
        return self.get_assessment(assessment_id)

    def add_finding(self, assessment_id: str, data: FindingCreate) -> FindingOut:
        self.get_assessment(assessment_id)
        if data.intent_id:
            intent = self.db.fetch_one(
                "SELECT id FROM intents WHERE id = ? AND assessment_id = ?",
                (data.intent_id, assessment_id),
            )
            if intent is None:
                raise OrchestratorError("Intent not found in this assessment", 404)
        finding_id = _new_id()
        timestamp = _now()
        with self.db.transaction() as connection:
            connection.execute(
                """
                INSERT INTO findings (
                    id, assessment_id, intent_id, title, severity,
                    description, remediation, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    finding_id,
                    assessment_id,
                    data.intent_id,
                    data.title,
                    data.severity,
                    data.description,
                    data.remediation,
                    "open",
                    timestamp,
                ),
            )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "info", f"Finding recorded: {data.title} ({data.severity})", timestamp),
            )
        self.graph.finding_recorded(assessment_id, finding_id, data.intent_id, data.title)
        return FindingOut(
            id=finding_id,
            intent_id=data.intent_id,
            title=data.title,
            severity=data.severity,
            description=data.description,
            remediation=data.remediation,
            status="open",
            created_at=timestamp,
        )

    def _findings_for_assessment(self, assessment_id: str) -> list[FindingOut]:
        return [
            FindingOut(
                id=row["id"],
                intent_id=row["intent_id"],
                title=row["title"],
                severity=row["severity"],
                description=row["description"],
                remediation=row["remediation"],
                status=row["status"],
                created_at=row["created_at"],
            )
            for row in self.db.fetch_all(
                "SELECT * FROM findings WHERE assessment_id = ? ORDER BY created_at, id",
                (assessment_id,),
            )
        ]

    def list_findings(self, assessment_id: str) -> list[FindingOut]:
        self.get_assessment(assessment_id)
        return self._findings_for_assessment(assessment_id)

    def get_graph(self, assessment_id: str) -> dict:
        self.get_assessment(assessment_id)
        return self.graph.get_graph(assessment_id)

    def get_report(self, assessment_id: str) -> ReportOut:
        detail = self.get_assessment(assessment_id)
        findings = self._findings_for_assessment(assessment_id)
        agent_summary = None
        if self.settings.llm_url:
            try:
                agent_summary = review_assessment(detail, findings, self.settings)
            except AgentError:
                agent_summary = None
        return ReportOut(
            assessment_id=assessment_id,
            client_name=detail.client_name,
            markdown=render_client_report(detail, findings, agent_summary),
            findings=findings,
            agent_summary=agent_summary,
        )

    def _follow_up_data(self, detail: AssessmentDetail) -> AssessmentCreate:
        return AssessmentCreate(
            goal=detail.goal,
            target=detail.target,
            scope=detail.scope,
            authorized_by=detail.authorized_by,
            client_name=detail.client_name,
            authorization_reference=detail.authorization_reference,
            authorization=detail.authorization,
            rules_of_engagement=detail.rules_of_engagement,
            planner_mode=detail.planner_mode,
            valid_from=detail.valid_from,
            valid_to=detail.valid_to,
        )

    def _append_follow_up(self, assessment_id: str, specs) -> None:
        detail = self.get_assessment(assessment_id)
        position = max((intent.position for intent in detail.intents), default=-1) + 1
        new_intents = []
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE assessments SET loop_round = loop_round + 1, status = 'pending_approval', updated_at = ? WHERE id = ?",
                (_now(), assessment_id),
            )
            for spec in specs:
                intent_id = _new_id()
                new_intents.append((intent_id, position, spec.tool))
                connection.execute(
                    """
                    INSERT INTO intents (
                        id, assessment_id, position, tool, input_json,
                        status, approval_status, error
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (intent_id, assessment_id, position, spec.tool, json.dumps(spec.input), "pending", "pending"),
                )
                position += 1
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "info", f"Agentic loop proposed {len(specs)} follow-up intents; approval required", _now()),
            )
        for intent_id, intent_position, tool in new_intents:
            self.graph.intent_created(assessment_id, intent_id, intent_position, tool)

    def run_assessment(self, assessment_id: str) -> None:
        assessment = self.get_assessment(assessment_id)
        if assessment.status != "running":
            return
        intents = self.db.fetch_all(
            "SELECT * FROM intents WHERE assessment_id = ? ORDER BY position", (assessment_id,)
        )
        for intent in intents:
            current = self.db.fetch_one("SELECT status FROM assessments WHERE id = ?", (assessment_id,))
            if current is None or current["status"] == "cancelled":
                return
            if intent["approval_status"] == "rejected":
                with self.db.transaction() as connection:
                    connection.execute("UPDATE intents SET status = 'skipped' WHERE id = ?", (intent["id"],))
                continue
            if intent["approval_status"] != "approved" or intent["status"] != "pending":
                continue
            with self.db.transaction() as connection:
                connection.execute(
                    "UPDATE intents SET status = 'running', error = NULL WHERE id = ?", (intent["id"],)
                )
                connection.execute(
                    "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                    (assessment_id, "info", f"Worker executing intent {intent['position'] + 1}: {intent['tool']}", _now()),
                )
            payload = {
                "tool": intent["tool"],
                "input": json.loads(intent["input_json"]),
                "scope": assessment.scope,
            }
            try:
                result = self.executor.execute(intent["tool"], payload)
            except Exception as exc:
                result = ExecutionResult(False, {}, f"Worker executor error: {exc}", 0)
            if result.ok:
                self._record_success(assessment_id, intent["id"], intent["tool"], result)
            else:
                self._record_failure(assessment_id, intent["id"], result)
        final = self.db.fetch_one("SELECT status FROM assessments WHERE id = ?", (assessment_id,))
        if final is None or final["status"] == "cancelled":
            return
        failed = self.db.fetch_one(
            "SELECT COUNT(*) AS count FROM intents WHERE assessment_id = ? AND status = 'failed'",
            (assessment_id,),
        )
        status = "failed" if failed and failed["count"] else "completed"
        if status != "failed" and assessment.planner_mode in {"auto", "agentic"} and self.settings.llm_url and assessment.loop_round < 3:
            current = self.get_assessment(assessment_id)
            context = {
                "evidence": [item.summary for item in current.evidence],
                "existing_intents": [{"tool": item.tool, "status": item.status} for item in current.intents],
                "next_round": current.loop_round + 1,
            }
            try:
                specs = plan_with_agent(
                    self._follow_up_data(current),
                    self.settings,
                    context=context,
                    include_scope_review=False,
                )
            except (AgentError, ScopeError) as exc:
                specs = []
                with self.db.transaction() as connection:
                    connection.execute(
                        "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                        (assessment_id, "warning", f"Agentic follow-up unavailable: {exc}", _now()),
                    )
            if specs:
                self._append_follow_up(assessment_id, specs)
                return
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE assessments SET status = ?, updated_at = ? WHERE id = ?",
                (status, _now(), assessment_id),
            )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "info" if status == "completed" else "error", f"Assessment {status}", _now()),
            )

    def _record_success(self, assessment_id: str, intent_id: str, tool: str, result: ExecutionResult) -> None:
        timestamp = _now()
        evidence_id = _new_id()
        with self.db.transaction() as connection:
            connection.execute(
                """
                INSERT INTO evidence (id, assessment_id, intent_id, tool, summary, data_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    assessment_id,
                    intent_id,
                    tool,
                    self._summarize(tool, result.output),
                    json.dumps(result.output),
                    timestamp,
                ),
            )
            connection.execute("UPDATE intents SET status = 'completed', error = NULL WHERE id = ?", (intent_id,))
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "info", f"Evidence captured for {tool}", timestamp),
            )
        self.graph.evidence_recorded(assessment_id, intent_id, evidence_id, tool, result.output)

    def _record_failure(self, assessment_id: str, intent_id: str, result: ExecutionResult) -> None:
        message = result.error or "Tool execution failed"
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE intents SET status = 'failed', error = ? WHERE id = ?",
                (message, intent_id),
            )
            connection.execute(
                "INSERT INTO events (assessment_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (assessment_id, "error", message, _now()),
            )

    @staticmethod
    def _summarize(tool: str, output: dict) -> str:
        if tool == "scope_review":
            return f"Authorization scope verified for {output.get('host', 'target')}"
        if tool == "dns_lookup":
            return f"DNS lookup returned {output.get('count', 0)} address(es)"
        if tool == "http_probe":
            return f"HTTP probe returned status {output.get('status_code', 'unknown')}"
        return "Tool completed"
