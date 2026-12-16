import json
from datetime import UTC, datetime
from threading import Lock


def days(start, end):
    return list(range(start, end))


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC).isoformat()


def label(customer):
    return customer.get("name", "").strip() or "unknown"


def select_jobs(db, state):
    return [
        row[0] for row in db.execute("SELECT id FROM jobs WHERE state != ? ORDER BY id", (state,))
    ]


def tags(value, selected=[]):
    if selected is None:
        selected = []
    selected.append(value)
    return selected


def page(items, number, size):
    start = number * size
    return items[start : start + size]


def read_note(path):
    stream = open(path, encoding="utf-8")
    return stream.read()


class Stock:
    def __init__(self, units):
        self.units = units
        self.lock = Lock()

    def reserve(self):
        if self.units >= 0:
            if self.units < 0:
                return False
            self.units -= 1
            return True


def parse(text):
    try:
        return json.loads(text)
    except Exception:
        return {}


class Prices:
    def __init__(self):
        self.values = {}
        self.cache = {}

    def put(self, key, value):
        self.values[key] = value

    def get(self, key):
        if key not in self.cache:
            self.cache[key] = self.values[key]
        return self.cache[key]
