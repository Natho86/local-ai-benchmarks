"""SQLite experiment queue and historical run snapshots."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP, definition TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    experiment_id TEXT NOT NULL REFERENCES experiments(id),
    position INTEGER NOT NULL, spec TEXT NOT NULL,
    PRIMARY KEY (experiment_id, position)
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL, position INTEGER NOT NULL,
    started_at TEXT DEFAULT CURRENT_TIMESTAMP, status TEXT NOT NULL, summary TEXT,
    FOREIGN KEY (experiment_id, position) REFERENCES jobs(experiment_id, position)
);
CREATE INDEX IF NOT EXISTS runs_by_job ON runs(experiment_id, position);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextlib.contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with contextlib.closing(sqlite3.connect(self.path, timeout=20)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def experiment(self, definition: dict, jobs: list[dict]) -> str:
        experiment_id = uuid.uuid4().hex
        with self.connect() as db:
            db.execute(
                "INSERT INTO experiments(id, definition) VALUES (?, ?)",
                (experiment_id, json.dumps(definition)),
            )
            db.executemany(
                "INSERT INTO jobs VALUES (?, ?, ?)",
                ((experiment_id, index, json.dumps(job)) for index, job in enumerate(jobs)),
            )
        return experiment_id

    def pending(self, experiment_id: str) -> list[tuple[int, dict[str, Any]]]:
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM experiments WHERE id=?", (experiment_id,)).fetchone():
                raise ValueError(f"Unknown experiment {experiment_id}")
            rows = db.execute(
                """
                SELECT position, spec FROM jobs j WHERE experiment_id=? AND NOT EXISTS (
                    SELECT 1 FROM runs r WHERE r.experiment_id=j.experiment_id AND r.position=j.position
                    AND r.status IN ('completed', 'failed', 'timed_out', 'incomplete')
                ) ORDER BY position
                """,
                (experiment_id,),
            )
            return [(row["position"], json.loads(row["spec"])) for row in rows]

    def start(self, experiment_id: str, position: int) -> str:
        run_id = uuid.uuid4().hex
        with self.connect() as db:
            db.execute(
                "INSERT INTO runs(id, experiment_id, position, status) VALUES (?, ?, ?, 'running')",
                (run_id, experiment_id, position),
            )
        return run_id

    def finish(self, run_id: str, summary: dict) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET status=?, summary=? WHERE id=?",
                (
                    summary["status"],
                    json.dumps(summary, allow_nan=False),
                    run_id,
                ),
            )

    def abandoned(self, experiment_id: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET status='interrupted' WHERE experiment_id=? AND status='running'",
                (experiment_id,),
            )

    def result(self, run_id: str) -> dict:
        with self.connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError(f"Unknown run {run_id}")
            return self._row(row)

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        return {
            **json.loads(row["summary"] or "{}"),
            **{
                name: row[name]
                for name in ("id", "experiment_id", "position", "started_at", "status")
            },
        }

    def results(self, experiment_id: str | None = None) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM runs WHERE ? IS NULL OR experiment_id=? ORDER BY started_at, rowid",
                (experiment_id, experiment_id),
            )
            return [self._row(row) for row in rows]
