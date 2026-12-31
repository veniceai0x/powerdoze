import uuid

from .db import Database
from .scope import target_host


class GraphStore:
    def __init__(self, db: Database):
        self.db = db

    def _asset(self, connection, kind: str, value: str, parent_id: str | None = None) -> str | None:
        value = str(value).strip()
        if kind in {"host", "ip"}:
            value = value.lower()
        if not value:
            return None
        row = connection.execute(
            "SELECT id FROM assets WHERE kind = ? AND value = ?", (kind, value)
        ).fetchone()
        if row:
            return row["id"]
        asset_id = uuid.uuid4().hex
        connection.execute(
            "INSERT INTO assets (id, kind, value, parent_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (asset_id, kind, value, parent_id, self._now()),
        )
        return asset_id

    def _node(self, connection, assessment_id: str, kind: str, ref_id: str | None, label: str) -> str:
        if ref_id:
            row = connection.execute(
                "SELECT id FROM exploration_nodes WHERE assessment_id = ? AND kind = ? AND ref_id = ?",
                (assessment_id, kind, ref_id),
            ).fetchone()
            if row:
                return row["id"]
        node_id = uuid.uuid4().hex
        connection.execute(
            "INSERT INTO exploration_nodes (id, assessment_id, kind, ref_id, label, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (node_id, assessment_id, kind, ref_id, label, self._now()),
        )
        return node_id

    def _edge(self, connection, assessment_id: str, from_node: str, to_node: str, relation: str):
        row = connection.execute(
            "SELECT id FROM exploration_edges WHERE assessment_id = ? AND from_node_id = ? AND to_node_id = ? AND relation = ?",
            (assessment_id, from_node, to_node, relation),
        ).fetchone()
        if row:
            return
        connection.execute(
            "INSERT INTO exploration_edges (id, assessment_id, from_node_id, to_node_id, relation, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, assessment_id, from_node, to_node, relation, self._now()),
        )

    def _anchor(self, connection, node_id: str, asset_id: str):
        connection.execute(
            "INSERT OR IGNORE INTO exploration_anchors (exploration_node_id, asset_id) VALUES (?, ?)",
            (node_id, asset_id),
        )

    def _host_asset(self, connection, assessment_id: str) -> str | None:
        row = connection.execute("SELECT target FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
        if row is None:
            return None
        try:
            host = target_host(row["target"])
        except ValueError:
            return None
        return self._asset(connection, "host", host)

    def _goal_node(self, connection, assessment_id: str):
        return connection.execute(
            "SELECT id FROM exploration_nodes WHERE assessment_id = ? AND kind = 'goal'",
            (assessment_id,),
        ).fetchone()

    def _intent_node(self, connection, assessment_id: str, intent_id: str):
        return connection.execute(
            "SELECT id FROM exploration_nodes WHERE assessment_id = ? AND kind = 'intent' AND ref_id = ?",
            (assessment_id, intent_id),
        ).fetchone()

    @staticmethod
    def _now() -> str:
        from datetime import datetime, timezone

        return datetime.now(timezone.utc).isoformat()

    def assessment_created(self, assessment_id: str, goal: str):
        with self.db.transaction() as connection:
            host = self._host_asset(connection, assessment_id)
            node = self._node(connection, assessment_id, "goal", None, goal)
            if host:
                self._anchor(connection, node, host)

    def intent_created(self, assessment_id: str, intent_id: str, position: int, tool: str):
        with self.db.transaction() as connection:
            host = self._host_asset(connection, assessment_id)
            node = self._node(connection, assessment_id, "intent", intent_id, tool)
            if position == 0:
                goal = self._goal_node(connection, assessment_id)
                if goal:
                    self._edge(connection, assessment_id, goal["id"], node, "spawns")
            else:
                previous = connection.execute(
                    "SELECT id FROM intents WHERE assessment_id = ? AND position = ?",
                    (assessment_id, position - 1),
                ).fetchone()
                if previous:
                    previous_node = self._intent_node(connection, assessment_id, previous["id"])
                    if previous_node:
                        self._edge(connection, assessment_id, previous_node["id"], node, "spawns")
            if host:
                self._anchor(connection, node, host)

    def evidence_recorded(self, assessment_id: str, intent_id: str, evidence_id: str, tool: str, output: dict):
        output = output or {}
        with self.db.transaction() as connection:
            intent_node = self._intent_node(connection, assessment_id, intent_id)
            fact = self._node(connection, assessment_id, "fact", evidence_id, f"{tool} evidence")
            if intent_node:
                self._edge(connection, assessment_id, intent_node["id"], fact, "yields")
            host_value = output.get("host") or output.get("hostname")
            host = self._asset(connection, "host", host_value) if host_value else self._host_asset(connection, assessment_id)
            assets = [host] if host else []
            if tool == "dns_lookup":
                for address in output.get("addresses", []):
                    ip = self._asset(connection, "ip", address, parent_id=host)
                    if ip:
                        assets.append(ip)
            elif tool == "http_probe" and output.get("url"):
                endpoint = self._asset(connection, "endpoint", output["url"], parent_id=host)
                if endpoint:
                    assets.append(endpoint)
            for asset in assets:
                self._anchor(connection, fact, asset)

    def finding_recorded(self, assessment_id: str, finding_id: str, intent_id: str | None, title: str):
        with self.db.transaction() as connection:
            node = self._node(connection, assessment_id, "finding", finding_id, title)
            if intent_id:
                intent_node = self._intent_node(connection, assessment_id, intent_id)
                if intent_node:
                    self._edge(connection, assessment_id, intent_node["id"], node, "proves")
            else:
                goal = self._goal_node(connection, assessment_id)
                if goal:
                    self._edge(connection, assessment_id, goal["id"], node, "proves")
            host = self._host_asset(connection, assessment_id)
            if host:
                self._anchor(connection, node, host)

    def get_graph(self, assessment_id: str) -> dict:
        return {
            "assets": [dict(row) for row in self.db.fetch_all("SELECT * FROM assets ORDER BY created_at, id LIMIT 200")],
            "nodes": [dict(row) for row in self.db.fetch_all("SELECT * FROM exploration_nodes WHERE assessment_id = ? ORDER BY created_at, id", (assessment_id,))],
            "edges": [dict(row) for row in self.db.fetch_all("SELECT * FROM exploration_edges WHERE assessment_id = ? ORDER BY created_at, id", (assessment_id,))],
            "anchors": [dict(row) for row in self.db.fetch_all("SELECT ea.* FROM exploration_anchors ea JOIN exploration_nodes en ON en.id = ea.exploration_node_id WHERE en.assessment_id = ?", (assessment_id,))],
        }
