"""Browser UI probe. Route traffic to the Flask test client without binding a port."""

import os
import re
import sys

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:
    sys.exit(125)

from urllib.parse import urlsplit

from servicewatch import create_app
from werkzeug.security import generate_password_hash

app = create_app(
    {
        "TESTING": True,
        "DATABASE": "browser.db",
        "SECRET_KEY": "browser-fixture",
        "ADMIN_PASSWORD_HASH": generate_password_hash("test"),
        "ALLOWED_ORIGINS": {"http://127.0.0.1:8120"},
    }
)
client = app.test_client()
token = re.search(r'name="csrf" value="([^"]+)"', client.get("/login").text)[1]
client.post("/login", data={"csrf": token, "password": "test"})
csrf = client.get("/api/csrf").json["csrf"]
client.post(
    "/api/services",
    headers={"X-CSRF-Token": csrf},
    json={"name": "Browser Fixture", "url": "http://127.0.0.1:8120/ok", "interval": 60},
)


def dispatch(route):
    url = urlsplit(route.request.url)
    if url.scheme != "https" or url.netloc != "servicewatch.invalid":
        route.abort()
        return
    headers = {
        name: value
        for name, value in route.request.headers.items()
        if name in {"content-type", "x-csrf-token"}
    }
    response = client.open(
        url.path + ("?" + url.query if url.query else ""),
        method=route.request.method,
        data=route.request.post_data_buffer,
        headers=headers,
    )
    route.fulfill(
        status=response.status_code, content_type=response.content_type, body=response.data
    )


with sync_playwright() as playwright:
    try:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        )
    except Error as exc:
        if "Executable doesn't exist" in str(exc) or "Host system is missing" in str(exc):
            sys.exit(125)
        raise
    with browser:
        for name, viewport in (
            ("desktop", {"width": 1280, "height": 800}),
            ("mobile", {"width": 390, "height": 844}),
        ):
            page = browser.new_page(viewport=viewport, service_workers="block")
            page.route("**/*", dispatch)
            page.goto("https://servicewatch.invalid/", wait_until="domcontentloaded")
            page.get_by_text("Browser Fixture", exact=True).wait_for(timeout=5000)
            page.get_by_role("heading", level=1).wait_for(timeout=5000)
            print(name, page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
            page.screenshot(path=f"{name}.png", full_page=True)
            page.close()
