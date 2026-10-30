"""SQLite storage for derived reports only; raw diagnostic files are never saved."""

import sqlite3
from pathlib import Path

from deploylens.models import Incident


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS incidents "
                "(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)"
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def save(self, incident: Incident):
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO incidents VALUES (?, ?, ?)",
                (incident.id, incident.created_at.isoformat(), incident.model_dump_json()),
            )

    def get(self, incident_id: str) -> Incident | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT payload FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
        return Incident.model_validate_json(row[0]) if row else None

    def list(self) -> list[dict]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM incidents ORDER BY created_at DESC LIMIT 100"
            ).fetchall()
        result = []
        for (payload,) in rows:
            incident = Incident.model_validate_json(payload)
            result.append(
                {
                    "id": incident.id,
                    "title": incident.title,
                    "created_at": incident.created_at.isoformat(),
                    "finding_count": len(incident.findings),
                }
            )
        return result

    def delete(self, incident_id: str) -> bool:
        with self.connect() as connection:
            return (
                connection.execute("DELETE FROM incidents WHERE id = ?", (incident_id,)).rowcount
                > 0
            )
