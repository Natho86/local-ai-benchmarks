# Plan

Build atomic content-addressed ingestion and a SQLite queue. Separate the worker
from the web process and commit a claim before starting file conversion. Expose an
authenticated dashboard and JSON API. Check persistence, deduplication and worker recovery.
