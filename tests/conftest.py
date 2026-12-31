import pytest

from app.config import Settings
from app.db import Database
from app.executor import ExecutionResult
from app.orchestrator import Orchestrator


class FakeExecutor:
    def __init__(self, fail: bool = False):
        self.fail = fail

    def execute(self, tool: str, payload: dict, timeout: int = 30) -> ExecutionResult:
        del timeout
        if self.fail:
            return ExecutionResult(False, {}, "simulated worker failure", 1)
        if tool == "scope_review":
            output = {"host": payload["input"]["host"], "authorized": True}
        else:
            output = {"tool": tool, "result": "ok"}
        return ExecutionResult(True, output, None, 1)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_path=tmp_path / "powerdoze-test.db",
        executor="local",
        docker_image="powerdoze-worker:test",
        docker_network="powerdoze-test",
        request_timeout=2,
        max_response_bytes=1024,
    )


@pytest.fixture
def db(settings) -> Database:
    database = Database(settings.database_path)
    database.init()
    return database


@pytest.fixture
def fake_executor() -> FakeExecutor:
    return FakeExecutor()


@pytest.fixture
def orchestrator(db, settings, fake_executor) -> Orchestrator:
    return Orchestrator(db, settings, executor=fake_executor)


@pytest.fixture
def assessment_data() -> dict:
    return {
        "goal": "Validate the approved web endpoint",
        "target": "example.com",
        "scope": ["example.com"],
        "authorized_by": "Security owner",
        "authorization": "Written authorization for the example assessment",
        "rules_of_engagement": "Read-only checks with no disruption",
    }
