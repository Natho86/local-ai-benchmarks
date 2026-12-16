"""Dashboard and authenticated FileFlow job API."""

from __future__ import annotations

import hmac
import os
from pathlib import Path

from flask import Flask, abort, jsonify, render_template_string, request
from werkzeug.utils import secure_filename

from .queue import connect, ingest, view

DASHBOARD = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>FileFlow</title><body><main><h1>FileFlow jobs</h1>
<form method="post" enctype="multipart/form-data"><label>File <input type="file" name="file" required></label>
<button>Upload</button></form><table><caption>Processing queue</caption>
<thead><tr><th>File</th><th>Status</th><th>Size</th></tr></thead><tbody>
{% for job in jobs %}<tr><td>{{ job.filename }}</td><td>{{ job.state }}</td><td>{{ job.size }}</td></tr>{% endfor %}
</tbody></table></main></body></html>"""


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.environ.get("DATABASE", "/data/queue.db"),
        STORAGE=os.environ.get("STORAGE", "/data/files"),
        API_TOKEN=os.environ.get("API_TOKEN", ""),
        MAX_CONTENT_LENGTH=16 * 1024 * 1024,
    )
    app.config.update(config or {})
    token = app.config["API_TOKEN"]
    if not token:
        raise ValueError("Set API_TOKEN")
    storage = Path(app.config["STORAGE"])
    database = app.config["DATABASE"]

    @app.before_request
    def authorize():
        if request.path == "/":
            auth = request.authorization
            valid = (
                auth
                and auth.username == "fileflow"
                and hmac.compare_digest((auth.password or "").encode(), token.encode())
            )
            if not valid:
                return "", 401, {"WWW-Authenticate": 'Basic realm="FileFlow"'}
            if request.method == "POST":
                origin = request.headers.get("Origin")
                if origin != request.host_url.rstrip("/"):
                    abort(403)
        elif not hmac.compare_digest(
            request.headers.get("Authorization", "").encode(), f"Bearer {token}".encode()
        ):
            abort(401)

    def add(name: str, data: bytes) -> tuple[dict, bool]:
        try:
            with connect(database) as db:
                return ingest(db, storage, secure_filename(name), data)
        except ValueError:
            abort(400)

    @app.route("/", methods=["GET", "POST"])
    def dashboard():
        if request.method == "POST":
            item = request.files.get("file")
            if not item:
                abort(400)
            add(item.filename or "", item.read())
        return render_template_string(DASHBOARD, jobs=list_jobs())

    def list_jobs() -> list[dict]:
        with connect(database) as db:
            return [view(row) for row in db.execute("SELECT * FROM jobs ORDER BY id")]

    @app.route("/api/jobs", methods=["GET", "POST"])
    def jobs():
        if request.method == "GET":
            return jsonify(list_jobs())
        job, created = add(request.headers.get("X-Filename", ""), request.get_data())
        return job, 201 if created else 200

    @app.get("/api/jobs/<int:job_id>")
    def job(job_id: int):
        with connect(database) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                abort(404)
            return view(row)

    return app
