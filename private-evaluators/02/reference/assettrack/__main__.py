import argparse
import contextlib
import csv
import json
import logging
import sqlite3
import sys
import xml.etree.ElementTree as ET
from ipaddress import ip_address
from pathlib import Path

from .database import assets, connect, history, put
from .parsers import observations


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("import").add_argument("file", type=Path)
    sub.add_parser("list")
    sub.add_parser("search").add_argument("term")
    sub.add_parser("history").add_argument("ip")
    sub.add_parser("export").add_argument("--format", choices=("csv", "json"), default="json")
    args = parser.parse_args()
    try:
        with contextlib.closing(connect(args.db)) as db:
            match args.command:
                case "import":
                    put(db, observations(args.file))
                    return 0
                case "history":
                    rows = history(db, str(ip_address(args.ip)))
                case _:
                    rows = assets(db, getattr(args, "term", ""))
        if getattr(args, "format", "json") == "csv":
            writer = csv.DictWriter(sys.stdout, ("ip", "hostname", "first_seen", "last_seen"))
            writer.writeheader()
            writer.writerows(rows)
        else:
            print(json.dumps(rows))
        return 0
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ET.ParseError) as exc:
        logging.error(json.dumps({"event": "request_failed", "error": str(exc)}))
        return 2


raise SystemExit(main())
