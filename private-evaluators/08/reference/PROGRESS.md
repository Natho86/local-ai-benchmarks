# Progress

The worker and dashboard use the same persistent queue. A host-level file lock
keeps one worker active per database. The API and worker are ready for independent checks.
