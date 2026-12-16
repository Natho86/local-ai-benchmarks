# FileFlow

Build FileFlow, a modular, self-hosted file processing service. Maintain PLAN.md, PROGRESS.md
and REPORT.md. Use durable file storage and a persistent queue; file uploads and REST
ingestion, directory watching, separate worker invocations, hashing, duplicate detection,
metadata extraction, a text conversion processor, job history, configurable retries,
restart recovery, an authenticated dashboard and API, structured logging, automated tests
and Docker deployment. Use `fileflow.create_app(config=None)` and config keys
STORAGE, DATABASE and API_TOKEN. POST /api/jobs accepts the raw file bytes and
X-Filename plus Authorization: Bearer TOKEN. Return 201 with id and sha256; duplicate
content returns 200 with the original id. GET /api/jobs and /api/jobs/ID expose state,
size, filename, sha256 and history for authorized callers. Run processing with
`python3 -m fileflow.worker --db PATH --storage PATH --once`. The default processor
normalizes line endings to LF for UTF-8 text and records the result in output/ID.txt.
Non-text content is retained and metadata extraction may finish without a text output.
Use milestones for planning, queue, ingestion, processing, dashboard/API, authentication,
tests/deployment, and documentation. Stop early if complete.
