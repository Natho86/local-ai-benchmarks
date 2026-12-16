# AssetTrack

Build AssetTrack, a packaged local asset inventory. Provide `python3 -m assettrack --db PATH`
with commands `import FILE`, `list`, `search TERM`, `history IP`, and `export --format json|csv`.
CSV and JSON accept rows with ip, hostname and observed_at (ISO-8601 with an explicit
offset). For Nmap XML use each host's first IPv4 or IPv6 address, first hostname and
its endtime, falling back to nmaprun start. Identity is canonical IP. Convert all
observations to UTC using the Z suffix. First/last seen are chronological min/max.
The most recent observation sets the current hostname, with the latest imported
winning at a timestamp tie. Track each unique (IP, timestamp, hostname) and display
history in timestamp then import order. Reimporting a row is idempotent. Roll back the
entire file when any row is invalid. Search matches literal case-insensitive substrings
in hostname or IP. List/search/export JSON emit sorted rows with ip, hostname, first_seen
and last_seen. History returns rows with hostname and observed_at. Errors go to stderr
with a nonzero exit. Use modules for database, parsing, models and CLI, parameterised
SQL, transaction handling, type hints, structured logging, automated tests and docs.
