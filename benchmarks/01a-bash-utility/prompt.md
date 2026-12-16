# Rsync backup utility

Implement an rsync-based backup utility at backup.sh using Bash. Invoke as
`bash backup.sh [--dry-run] [--verbose] [--exclude PATTERN ...] [--] SOURCE DEST`.
Include timestamped logging, flock-based mutual exclusion of writes to the same destination
and meaningful exit codes. Return 2 for invalid input and 3 if the destination is locked.
Preserve destination-only files, nested and empty directories and unusual names. Reject a
destination equal to or nested under the source, including path aliases. Dry-run must leave
the destination absent or unchanged. Put the destination lock at DEST.ai-bench.lock so a
supervisor can coordinate concurrent backup operations. Add automated tests and usage docs.
