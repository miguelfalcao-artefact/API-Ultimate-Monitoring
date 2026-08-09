"""SQLite-backed incident lifecycle persistence."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

try:
    from .rules import IncidentCandidate
except ImportError:  # pragma: no cover - exercised by direct CLI execution.
    from rules import IncidentCandidate


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class IncidentStore:
    """Persist open incidents and append-only state transitions in SQLite."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY, incident_key TEXT UNIQUE NOT NULL,
                    rule_id TEXT NOT NULL, severity TEXT NOT NULL, title TEXT NOT NULL,
                    status TEXT NOT NULL, opened_at TEXT NOT NULL, last_seen_at TEXT NOT NULL,
                    resolved_at TEXT, evidence_json TEXT NOT NULL, routes_json TEXT NOT NULL,
                    recommendations_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS incident_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL,
                    status TEXT NOT NULL, at TEXT NOT NULL, details_json TEXT NOT NULL
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def observe(self, candidate: IncidentCandidate, now: datetime | None = None) -> dict[str, object]:
        """Open or update one incident and return its public representation."""
        timestamp = _iso(now or datetime.now(timezone.utc))
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM incidents WHERE incident_key = ?", (candidate.key,)).fetchone()
            if row is None or row["status"] == "RESOLVED":
                incident_id = f"INC-{uuid.uuid4().hex[:12].upper()}"
                connection.execute(
                    "INSERT INTO incidents VALUES (?, ?, ?, ?, ?, 'OPEN', ?, ?, NULL, ?, ?, ?)",
                    (
                        incident_id, candidate.key, candidate.rule_id, candidate.severity,
                        candidate.title, timestamp, timestamp, json.dumps(candidate.evidence),
                        json.dumps(candidate.impacted_routes), json.dumps(candidate.recommendations),
                    ),
                )
                connection.execute(
                    "INSERT INTO incident_history (incident_id,status,at,details_json) VALUES (?,?,?,?)",
                    (incident_id, "OPEN", timestamp, json.dumps(candidate.evidence)),
                )
            else:
                incident_id = row["incident_id"]
                connection.execute(
                    "UPDATE incidents SET severity=?, title=?, status=?, last_seen_at=?, "
                    "resolved_at=NULL, evidence_json=?, routes_json=?, recommendations_json=? "
                    "WHERE incident_id=?",
                    (
                        candidate.severity, candidate.title,
                        row["status"] if row["status"] == "ACKNOWLEDGED" else "OPEN",
                        timestamp, json.dumps(candidate.evidence),
                        json.dumps(candidate.impacted_routes), json.dumps(candidate.recommendations),
                        incident_id,
                    ),
                )
            return self.get(incident_id, connection)

    def resolve_recovered(
        self, active_keys: Iterable[str], now: datetime | None = None,
        recovery_seconds: int = 0,
    ) -> list[dict[str, object]]:
        """Resolve open incidents absent beyond the recovery grace period."""
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        cutoff = current.astimezone(timezone.utc) - timedelta(seconds=recovery_seconds)
        active = set(active_keys)
        resolved: list[dict[str, object]] = []
        timestamp = _iso(current)
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM incidents WHERE status IN ('OPEN','ACKNOWLEDGED')").fetchall()
            for row in rows:
                last_seen = datetime.fromisoformat(row["last_seen_at"].replace("Z", "+00:00"))
                if row["incident_key"] in active or last_seen > cutoff:
                    continue
                connection.execute(
                    "UPDATE incidents SET status='RESOLVED', resolved_at=? WHERE incident_id=?",
                    (timestamp, row["incident_id"]),
                )
                connection.execute(
                    "INSERT INTO incident_history (incident_id,status,at,details_json) VALUES (?,?,?,?)",
                    (row["incident_id"], "RESOLVED", timestamp, "{}"),
                )
                resolved.append(self.get(row["incident_id"], connection))
        return resolved

    def acknowledge(self, incident_id: str, now: datetime | None = None) -> dict[str, object]:
        timestamp = _iso(now or datetime.now(timezone.utc))
        with self._connect() as connection:
            connection.execute(
                "UPDATE incidents SET status='ACKNOWLEDGED' WHERE incident_id=? AND status='OPEN'",
                (incident_id,),
            )
            connection.execute(
                "INSERT INTO incident_history (incident_id,status,at,details_json) VALUES (?,?,?,?)",
                (incident_id, "ACKNOWLEDGED", timestamp, "{}"),
            )
            return self.get(incident_id, connection)

    def open_incidents(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM incidents WHERE status IN ('OPEN','ACKNOWLEDGED') ORDER BY opened_at"
            )
            return [self.get(row["incident_id"], connection) for row in rows]

    @staticmethod
    def get(incident_id: str, connection: sqlite3.Connection) -> dict[str, object]:
        row = connection.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
        if row is None:
            raise KeyError(incident_id)
        return {
            "incident_id": row["incident_id"], "incident_key": row["incident_key"],
            "rule_id": row["rule_id"], "severity": row["severity"],
            "title": row["title"], "status": row["status"],
            "opened_at": row["opened_at"], "last_seen_at": row["last_seen_at"],
            "resolved_at": row["resolved_at"], "evidence": json.loads(row["evidence_json"]),
            "impacted_routes": json.loads(row["routes_json"]),
            "recommendations": json.loads(row["recommendations_json"]),
        }
