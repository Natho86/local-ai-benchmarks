# Persistent job retry

Extend the existing BatchDesk file-processing job queue and web status view. Preserve the
current create, show and process commands. Add `configure ID --limit N`, `retry ID --now UNIX`,
and optional `--now UNIX` on the process command. The queue stores jobs and retries in
the existing SQLite file. A retry limit counts automatic retries after the first attempt.
Retry transient failures after 5 seconds, then 10, 20 and so on. Permanent failures
and exhausted jobs require explicit manual retry. Manual retry gives the job a fresh
retry budget and makes it immediately eligible. Successful processing clears the
retry schedule. Expose attempt count, retry limit, state and next_retry in JSON
and include state and timing in the web status page. States are pending, retrying,
succeeded and failed. Existing jobs need a safe database migration. Include tests and docs.
