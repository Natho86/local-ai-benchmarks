# ServiceWatch

Build a self-hosted HTTP service monitoring dashboard. Provide an importable
`servicewatch.create_app(config=None)` Flask application factory and separate Blueprints,
SQLAlchemy persistence on SQLite, and a single independent monitoring worker. Use
config keys DATABASE, SECRET_KEY, ADMIN_PASSWORD_HASH, ALLOWED_ORIGINS and REQUEST_TIMEOUT.
Use POST /login with form fields password and csrf, and provide the token from GET /login
in a hidden field named csrf. An authenticated client can GET /api/csrf for {"csrf": TOKEN}.
Write requests require X-CSRF-Token. Provide JSON REST methods GET, POST /api/services,
GET, PATCH, DELETE /api/services/ID, and GET /api/services/ID/history. Services accept
name, url and interval seconds, return numeric id, and allow search by q. Use 201 for
creation, 204 for deletion, 400 for invalid input, 401 for unauthenticated API requests.
Record up/down status, duration, timestamp and availability over the recorded checks.
Expose a single monitoring cycle through servicewatch.monitor_once(app, fetch) where the
test double fetch(url, timeout) returns (HTTP status code, milliseconds) or raises OSError.
Due checks honor intervals. Only explicitly configured literal IP HTTP(S) origins may
be monitored. Always reject link-local and unspecified addresses and disable redirects.
Use password hashing, CSRF, error handling and sensible timeouts. Build a responsive
Jinja dashboard with search, CRUD, theme and response-time charts. Ship Docker and Compose
configuration, persistent storage, automated tests and documentation.
