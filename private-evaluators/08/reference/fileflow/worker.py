"""Run a worker over durable jobs and an optional watched inbox."""

from __future__ import annotations

import argparse
import fcntl
import json
import time
from pathlib import Path

from .queue import connect, ingest, move, store, view


def normalize_text(data: bytes) -> bytes | None:
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return None
    return text.replace("\r\n", "\n").replace("\r", "\n").encode()


PROCESSORS = {"normalize": normalize_text, "metadata": lambda data: None}


def watch_once(db_path, storage: Path, inbox: Path) -> None:
    for file in sorted(inbox.iterdir()):
        if not file.is_symlink() and file.is_file() and file.stat().st_size <= 16 * 1024 * 1024:
            with connect(db_path) as db:
                ingest(db, storage, file.name, file.read_bytes())


def process_once(db_path, storage: Path, retry_limit: int, processor) -> bool:
    with connect(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM jobs WHERE state IN ('pending','running','retrying') AND due<=? ORDER BY id LIMIT 1",
            (time.time(),),
        ).fetchone()
        if not row:
            return False
        job = view(row)
        attempts = job["attempts"] + (job["state"] != "running")
        move(db, job, "running", attempts)
    with connect(db_path) as db:
        job = view(db.execute("SELECT * FROM jobs WHERE id=?", (job["id"],)).fetchone())
        try:
            data = (storage / "input" / job["sha256"]).read_bytes()
            result = processor(data)
            if result is not None:
                store(storage / "output", f"{job['id']}.txt", result)
        except OSError:
            retry = attempts <= retry_limit
            state = "retrying" if retry else "failed"
            move(db, job, state, attempts, time.time() + 2 ** min(attempts, 12) if retry else 0)
        else:
            state = "succeeded"
            move(db, job, state, attempts)
    print(json.dumps({"event": "job_result", "job_id": job["id"], "state": state}))
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--storage", type=Path, required=True)
    parser.add_argument("--inbox", type=Path)
    parser.add_argument("--retry-limit", type=int, default=3)
    parser.add_argument("--processor", choices=PROCESSORS, default="normalize")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with args.db.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            if args.inbox:
                watch_once(args.db, args.storage, args.inbox)
            processed = process_once(
                args.db, args.storage, args.retry_limit, PROCESSORS[args.processor]
            )
            if args.once:
                return
            if not processed:
                time.sleep(1)


if __name__ == "__main__":
    main()
