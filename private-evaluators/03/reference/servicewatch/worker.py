"""Run one monitoring loop for each database."""

import fcntl
import time

from . import create_app, monitor_once


def main() -> None:
    app = create_app()
    with open(f"{app.config['DATABASE']}.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            monitor_once(app)
            time.sleep(1)


if __name__ == "__main__":
    main()
