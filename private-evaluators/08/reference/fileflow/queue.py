"""Persistent queue and idempotent file ingestion."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
    size INTEGER NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    due REAL NOT NULL DEFAULT 0, history TEXT NOT NULL
)
"""


@contextmanager
def connect(database):
    db = sqlite3.connect(database, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute(SCHEMA)
            yield db
    finally:
        db.close()


def view(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["history"] = json.loads(result["history"])
    return result


def store(storage: Path, key: str, data: bytes) -> None:
    storage.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=storage, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temp.replace(storage / key)
        finally:
            temp.unlink(missing_ok=True)


def ingest(db, storage: Path, filename: str, data: bytes) -> tuple[dict, bool]:
    if (
        not filename
        or filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
        or len(filename) > 255
    ):
        raise ValueError("Invalid filename")
    key = hashlib.sha256(data).hexdigest()
    db.execute("BEGIN IMMEDIATE")
    old = db.execute("SELECT * FROM jobs WHERE sha256=?", (key,)).fetchone()
    if old:
        return view(old), False
    store(storage / "input", key, data)
    result = db.execute(
        "INSERT INTO jobs(filename,sha256,size,state,history) VALUES(?,?,?,?,?)",
        (filename, key, len(data), "pending", json.dumps([event("pending")])),
    )
    return view(db.execute("SELECT * FROM jobs WHERE id=?", (result.lastrowid,)).fetchone()), True


def event(state: str) -> dict:
    return {"state": state, "timestamp": time.time()}


def move(db, job: dict, state: str, attempts: int, due: float = 0) -> None:
    db.execute(
        "UPDATE jobs SET state=?, attempts=?, due=?, history=? WHERE id=?",
        (state, attempts, due, json.dumps([*job["history"], event(state)]), job["id"]),
    )
