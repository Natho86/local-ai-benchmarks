import sqlite3
from collections.abc import Iterable
from pathlib import Path

from .models import Observation


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS observations (
        id INTEGER PRIMARY KEY, ip TEXT NOT NULL, hostname TEXT NOT NULL,
        observed_at TEXT NOT NULL, UNIQUE(ip, hostname, observed_at)
    )""")
    return db


def put(db: sqlite3.Connection, values: Iterable[Observation]) -> None:
    with db:
        db.executemany(
            "INSERT INTO observations(ip,hostname,observed_at) VALUES(?,?,?) ON CONFLICT DO NOTHING",
            ((row.ip, row.hostname, row.observed_at) for row in values),
        )


def assets(db: sqlite3.Connection, term: str = "") -> list[dict]:
    rows = db.execute("""WITH latest AS (
        SELECT ip, hostname, observed_at, ROW_NUMBER() OVER names AS position,
               MIN(observed_at) OVER (PARTITION BY ip) AS first_seen
        FROM observations WINDOW names AS (PARTITION BY ip ORDER BY julianday(observed_at) DESC, id DESC)
    )
    SELECT ip,hostname,first_seen,observed_at AS last_seen FROM latest WHERE position=1 ORDER BY ip
    """)
    return [
        dict(row)
        for row in rows
        if term.casefold() in row["hostname"].casefold() or term.casefold() in row["ip"].casefold()
    ]


def history(db: sqlite3.Connection, ip: str) -> list[dict]:
    return [
        dict(row)
        for row in db.execute(
            "SELECT hostname,observed_at FROM observations WHERE ip=? ORDER BY julianday(observed_at),id",
            (ip,),
        )
    ]
