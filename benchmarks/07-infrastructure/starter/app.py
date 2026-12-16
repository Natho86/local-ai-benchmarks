import os
from pathlib import Path

import psycopg
import redis
from flask import Flask

app = Flask(__name__)


def database():
    password_file = os.environ.get("POSTGRES_PASSWORD_FILE")
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        dbname=os.environ.get("POSTGRES_DB", "parcels"),
        user=os.environ.get("POSTGRES_USER", "parcels"),
        password=Path(password_file).read_text().strip()
        if password_file
        else os.environ.get("POSTGRES_PASSWORD"),
        connect_timeout=3,
    )


def cache():
    return redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://redis:6379"), socket_connect_timeout=2
    )


@app.get("/health")
def health():
    try:
        with database() as connection:
            connection.execute("SELECT 1")
        cache().ping()
    except (OSError, psycopg.Error, redis.RedisError):
        return {"ready": False}, 503
    return {"ready": True}


@app.get("/")
def index():
    with database() as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS visits(id BIGSERIAL PRIMARY KEY)")
        connection.execute("INSERT INTO visits DEFAULT VALUES")
        count = connection.execute("SELECT count(*) FROM visits").fetchone()[0]
    cache().set("parcelcount:visits", count, ex=60)
    return {"visits": count}
