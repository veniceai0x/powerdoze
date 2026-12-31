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
    client_name TEXT NOT NULL DEFAULT '',
    authorization_reference TEXT NOT NULL DEFAULT '',
    authorization TEXT NOT NULL,
    rules_of_engagement TEXT NOT NULL,
    planner_mode TEXT NOT NULL DEFAULT 'auto',
    loop_round INTEGER NOT NULL DEFAULT 0,
    valid_from TEXT,
    valid_to TEXT,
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
    approver TEXT,
    decided_at TEXT,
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
CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL,
    intent_id TEXT,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    description TEXT NOT NULL,
    remediation TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    FOREIGN KEY (assessment_id) REFERENCES assessments(id),
    FOREIGN KEY (intent_id) REFERENCES intents(id)
);
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    parent_id TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(kind, value),
    FOREIGN KEY (parent_id) REFERENCES assets(id)
);
CREATE TABLE IF NOT EXISTS exploration_nodes (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    ref_id TEXT,
    label TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (assessment_id) REFERENCES assessments(id)
);
CREATE TABLE IF NOT EXISTS exploration_edges (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL,
    from_node_id TEXT NOT NULL,
    to_node_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (assessment_id) REFERENCES assessments(id),
    FOREIGN KEY (from_node_id) REFERENCES exploration_nodes(id),
    FOREIGN KEY (to_node_id) REFERENCES exploration_nodes(id)
);
CREATE TABLE IF NOT EXISTS exploration_anchors (
    exploration_node_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    PRIMARY KEY (exploration_node_id, asset_id),
    FOREIGN KEY (exploration_node_id) REFERENCES exploration_nodes(id),
    FOREIGN KEY (asset_id) REFERENCES assets(id)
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
CREATE INDEX IF NOT EXISTS idx_findings_assessment ON findings(assessment_id, created_at);
CREATE INDEX IF NOT EXISTS idx_events_assessment ON events(assessment_id, id);
"""


def _ensure_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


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
            _ensure_column(connection, "assessments", "planner_mode", "TEXT NOT NULL DEFAULT 'auto'")
            _ensure_column(connection, "assessments", "loop_round", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(connection, "assessments", "client_name", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(connection, "assessments", "authorization_reference", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(connection, "assessments", "valid_from", "TEXT")
            _ensure_column(connection, "assessments", "valid_to", "TEXT")
            _ensure_column(connection, "intents", "approver", "TEXT")
            _ensure_column(connection, "intents", "decided_at", "TEXT")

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
