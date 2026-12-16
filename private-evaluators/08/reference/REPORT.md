# Reference implementation

The API, dashboard and worker share a local SQLite job store. The inbox polls and
deduplicates by content digest. The worker supports newline normalization and a
metadata-only mode. See the independent evaluation for verification results.
