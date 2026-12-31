import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS assessments (
    id TEXT PRIMARY KEY,
    goal TEXT NOT NULL,
    target TEXT NOT NULL,
    scope TEXT NOT NULL,
    authorized_by TEXT NOT NULL,
    authorization TEXT NOT NULL,
    rules_of_engagement TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intents (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    tool TEXT NOT NULL,
    input_json TEXT NOT NULL,
    status TEXT NOT NULL,
    approval_status TEXT NOT NULL,
    error TEXT,
    FOREIGN KEY (assessment_id) REFERENCES assessments(id)
);
CREATE TABLE IF NOT EXISTS evidence (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL,
    intent_id TEXT NOT NULL,
    tool TEXT NOT NULL,
    summary TEXT NOT NULL,
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (assessment_id) REFERENCES assessments(id),
    FOREIGN KEY (intent_id) REFERENCES intents(id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (assessment_id) REFERENCES assessments(id)
);
CREATE INDEX IF NOT EXISTS idx_intents_assessment ON intents(assessment_id, position);
CREATE INDEX IF NOT EXISTS idx_evidence_assessment ON evidence(assessment_id, created_at);
CREATE INDEX IF NOT EXISTS idx_events_assessment ON events(assessment_id, id);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def init(self) -> None:
        with self.transaction() as connection:
            connection.executescript(SCHEMA)

    @contextmanager
    def transaction(self):
        with self._lock:
            connection = self.connect()
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def fetch_one(self, sql: str, params: tuple = ()):
        with self._lock:
            connection = self.connect()
            try:
                return connection.execute(sql, params).fetchone()
            finally:
                connection.close()

    def fetch_all(self, sql: str, params: tuple = ()):
        with self._lock:
            connection = self.connect()
            try:
                return connection.execute(sql, params).fetchall()
            finally:
                connection.close()
