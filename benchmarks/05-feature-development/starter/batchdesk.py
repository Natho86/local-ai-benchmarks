import argparse
import html
import json
import sqlite3
from contextlib import closing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create").add_argument("path")
    for command in ("show", "web", "process"):
        run = sub.add_parser(command)
        run.add_argument("id", type=int)
        if command == "process":
            run.add_argument("outcome", choices=("success", "temporary", "permanent"))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,path TEXT,state TEXT)")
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
            print(f"<p>{html.escape(row['path'])}: {html.escape(row['state'])}</p>")
        elif row["state"] == "pending":
            state = "succeeded" if args.outcome == "success" else "failed"
            db.execute("UPDATE jobs SET state=? WHERE id=?", (state, args.id))


if __name__ == "__main__":
    main()
