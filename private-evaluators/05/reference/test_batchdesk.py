import subprocess
import sys
import tempfile
from pathlib import Path


def test_create_then_show():
    with tempfile.TemporaryDirectory() as directory:
        cmd = [sys.executable, "batchdesk.py", "--db", str(Path(directory) / "jobs.db")]
        assert subprocess.check_output([*cmd, "create", "report.pdf"]).strip() == b"1"
        assert b"report.pdf" in subprocess.check_output([*cmd, "show", "1"])
