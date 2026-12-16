"""ServiceWatch HTTP dashboard and JSON API."""

from __future__ import annotations

import hmac
import ipaddress
import os
import secrets
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    Flask,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
)
from sqlalchemy import (
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    insert,
    select,
    update,
)
from sqlalchemy.engine import URL
from werkzeug.exceptions import BadRequest
from werkzeug.security import check_password_hash

schema = MetaData()
services = Table(
    "services",
    schema,
    Column("id", Integer, primary_key=True),
    Column("name", String),
    Column("url", String),
    Column("interval", Integer),
    Column("last_check", Float),
)
observations = Table(
    "observations",
    schema,
    Column("id", Integer, primary_key=True),
    Column("service_id", Integer),
    Column("observed_at", Float),
    Column("status", String),
    Column("response_ms", Float),
)
ui = Blueprint("ui", __name__)
api = Blueprint("api", __name__, url_prefix="/api")


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.environ.get("DATABASE", "/data/servicewatch.db"),
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        ADMIN_PASSWORD_HASH=os.environ.get("ADMIN_PASSWORD_HASH", ""),
        ALLOWED_ORIGINS=set(os.environ.get("ALLOWED_ORIGINS", "").split()),
        REQUEST_TIMEOUT=float(os.environ.get("REQUEST_TIMEOUT", "3")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SECURE_COOKIE") == "1",
    )
    app.config.update(config or {})
    if not app.secret_key or not app.config["ADMIN_PASSWORD_HASH"]:
        raise ValueError("Set SECRET_KEY and ADMIN_PASSWORD_HASH")
    engine = create_engine(URL.create("sqlite", database=app.config["DATABASE"]))
    schema.create_all(engine)
    app.extensions["servicewatch_db"] = engine
    app.register_blueprint(ui)
    app.register_blueprint(api)
    return app


def csrf() -> str:
    return session.setdefault("csrf", secrets.token_urlsafe(32))


def verify(token: str | None) -> None:
    saved = session.get("csrf")
    if not saved or not token or not hmac.compare_digest(saved.encode(), token.encode()):
        abort(400)


@ui.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html", csrf=csrf())
    verify(request.form.get("csrf"))
    if not check_password_hash(
        current_app.config["ADMIN_PASSWORD_HASH"], request.form.get("password", "")
    ):
        return render_template("login.html", csrf=csrf(), error="Invalid password"), 401
    session.clear()
    session["authenticated"] = True
    return redirect("/")


@ui.get("/")
def dashboard():
    if not session.get("authenticated"):
        return redirect("/login")
    return render_template("dashboard.html")


@api.before_request
def authorize() -> None:
    if not session.get("authenticated"):
        abort(401)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        verify(request.headers.get("X-CSRF-Token"))


@api.get("/csrf")
def get_csrf():
    return {"csrf": csrf()}


def validate_url(url: str, permitted: set[str]) -> None:
    try:
        parts = urlsplit(url)
        host = ipaddress.ip_address(parts.hostname or "")
        _ = parts.port
    except ValueError:
        abort(400)
    if (
        parts.scheme not in {"http", "https"}
        or parts.username
        or parts.password
        or parts.fragment
        or host.is_link_local
        or host.is_unspecified
        or host.is_multicast
        or "%" in str(host)
        or getattr(host, "ipv4_mapped", None) is not None
        or f"{parts.scheme}://{parts.netloc}" not in permitted
    ):
        abort(400)


def fields(original: dict | None = None) -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400)
    values = {**(original or {}), **body}
    name, url, interval = (values.get(key) for key in ("name", "url", "interval"))
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 120
        or not isinstance(url, str)
        or not 0 < len(url) < 2048
        or type(interval) is not int
        or not 1 <= interval <= 86400
    ):
        abort(400)
    validate_url(url, current_app.config["ALLOWED_ORIGINS"])
    return {"name": name.strip(), "url": url, "interval": interval}


def storage():
    return current_app.extensions["servicewatch_db"]


def service(db, service_id: int) -> dict:
    row = db.execute(select(services).where(services.c.id == service_id)).mappings().one_or_none()
    if row is None:
        abort(404)
    return dict(row)


def readings(db, service_id: int) -> list[dict]:
    return [
        dict(row)
        for row in db.execute(
            select(observations)
            .where(observations.c.service_id == service_id)
            .order_by(observations.c.id.desc())
        ).mappings()
    ]


def add_status(db, row: dict) -> dict:
    history = readings(db, row["id"])
    return {
        **row,
        "status": history[0]["status"] if history else "pending",
        "availability": sum(item["status"] == "up" for item in history) / len(history)
        if history
        else None,
    }


@api.route("/services", methods=["GET", "POST"])
def collection():
    with storage().begin() as db:
        if request.method == "POST":
            values = fields()
            result = db.execute(insert(services).values(**values))
            return {**values, "id": result.inserted_primary_key[0]}, 201
        query = request.args.get("q", "").casefold()
        rows = db.execute(select(services).order_by(services.c.id)).mappings()
        return jsonify(
            [add_status(db, dict(row)) for row in rows if query in row["name"].casefold()]
        )


@api.route("/services/<int:service_id>", methods=["GET", "PATCH", "DELETE"])
def resource(service_id: int):
    with storage().begin() as db:
        row = service(db, service_id)
        if request.method == "PATCH":
            values = fields(row)
            db.execute(update(services).where(services.c.id == service_id).values(**values))
            row.update(values)
        if request.method == "DELETE":
            db.execute(delete(observations).where(observations.c.service_id == service_id))
            db.execute(delete(services).where(services.c.id == service_id))
            return "", 204
        return add_status(db, row)


@api.get("/services/<int:service_id>/history")
def history(service_id: int):
    with storage().connect() as db:
        service(db, service_id)
        return jsonify(readings(db, service_id))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_http(url: str, timeout: float) -> tuple[int, float]:
    started = time.monotonic()
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as response:
            return response.status, 1000 * (time.monotonic() - started)
    except urllib.error.HTTPError as exc:
        return exc.code, 1000 * (time.monotonic() - started)


def monitor_once(app: Flask, fetch=fetch_http) -> None:
    with app.app_context(), storage().begin() as db:
        now = time.time()
        due = (
            db.execute(
                select(services).where(
                    services.c.last_check.is_(None)
                    | (services.c.last_check + services.c.interval <= now)
                )
            )
            .mappings()
            .all()
        )
        for row in due:
            try:
                validate_url(row["url"], app.config["ALLOWED_ORIGINS"])
                status, elapsed = fetch(row["url"], app.config["REQUEST_TIMEOUT"])
            except (BadRequest, OSError):
                status, elapsed = 0, None
            db.execute(
                insert(observations).values(
                    service_id=row["id"],
                    observed_at=now,
                    status="up" if 200 <= status < 300 else "down",
                    response_ms=elapsed,
                )
            )
            db.execute(update(services).where(services.c.id == row["id"]).values(last_check=now))
