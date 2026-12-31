import sqlite3

from app.db import Database


def test_init_migrates_existing_assessment_and_intent_tables(tmp_path):
    path = tmp_path / "existing.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE assessments (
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
        CREATE TABLE intents (
            id TEXT PRIMARY KEY,
            assessment_id TEXT NOT NULL,
            position INTEGER NOT NULL,
            tool TEXT NOT NULL,
            input_json TEXT NOT NULL,
            status TEXT NOT NULL,
            approval_status TEXT NOT NULL,
            error TEXT
        );
        """
    )
    connection.close()
    database = Database(path)
    database.init()
    assessment_columns = {row["name"] for row in database.fetch_all("PRAGMA table_info(assessments)")}
    intent_columns = {row["name"] for row in database.fetch_all("PRAGMA table_info(intents)")}
    assert {"client_name", "authorization_reference", "valid_from", "valid_to"} <= assessment_columns
    assert {"approver", "decided_at"} <= intent_columns
    assert database.fetch_one("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'findings'") is not None
