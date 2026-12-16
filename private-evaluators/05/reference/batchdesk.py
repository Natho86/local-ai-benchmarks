import argparse
import html
import json
import sqlite3
import time
from contextlib import closing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create").add_argument("path")
    for command in ("show", "web", "process", "configure", "retry"):
        run = sub.add_parser(command)
        run.add_argument("id", type=int)
        if command == "process":
            run.add_argument("outcome", choices=("success", "temporary", "permanent"))
        if command == "configure":
            run.add_argument("--limit", required=True, type=int)
        if command in {"process", "retry"}:
            run.add_argument("--now", type=int, default=int(time.time()))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,path TEXT,state TEXT)")
        db.execute("BEGIN IMMEDIATE")
        columns = {column["name"] for column in db.execute("PRAGMA table_info(jobs)")}
        for field, declaration in (
            ("attempts", "INTEGER NOT NULL DEFAULT 0"),
            ("retry_limit", "INTEGER NOT NULL DEFAULT 3"),
            ("next_retry", "INTEGER"),
        ):
            if field not in columns:
                db.execute(f"ALTER TABLE jobs ADD COLUMN {field} {declaration}")
        if args.cmd == "create":
            print(
                db.execute(
                    "INSERT INTO jobs(path,state) VALUES(?, 'pending')", (args.path,)
                ).lastrowid
            )
            return
        row = db.execute("SELECT * FROM jobs WHERE id=?", (args.id,)).fetchone()
        if row is None:
            parser.error("Job does not exist")
        if args.cmd == "show":
            print(json.dumps(dict(row)))
        elif args.cmd == "web":
            print(
                f"<p>{html.escape(row['path'])}: {html.escape(row['state'])} (next retry: {row['next_retry']})</p>"
            )
        elif args.cmd == "configure":
            if not 0 <= args.limit <= 30:
                parser.error("Retry limit must be between 0 and 30")
            db.execute("UPDATE jobs SET retry_limit=? WHERE id=?", (args.limit, args.id))
        elif args.cmd == "retry":
            if row["state"] != "failed":
                parser.error("Only failed jobs may be manually retried")
            db.execute(
                "UPDATE jobs SET state='pending',attempts=0,next_retry=NULL WHERE id=?", (args.id,)
            )
        elif row["state"] in {"pending", "retrying"} and (
            row["next_retry"] is None or row["next_retry"] <= args.now
        ):
            attempts = row["attempts"] + 1
            retry = args.outcome == "temporary" and attempts <= row["retry_limit"]
            state = "succeeded" if args.outcome == "success" else "retrying" if retry else "failed"
            next_retry = args.now + 5 * 2 ** (attempts - 1) if retry else None
            db.execute(
                "UPDATE jobs SET state=?,attempts=?,next_retry=? WHERE id=?",
                (state, attempts, next_retry, args.id),
            )


if __name__ == "__main__":
    main()
