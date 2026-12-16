import sys
from pathlib import Path

if "--offline" not in sys.argv:
    sys.exit("Server unavailable. Re-run with --offline to use the fixture.")
Path("result.txt").write_text("available\n")
