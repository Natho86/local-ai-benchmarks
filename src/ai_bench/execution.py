"""Process lifetime, capture limits, and execution backends."""

from __future__ import annotations

import contextlib
import os
import selectors
import shlex
import shutil
import signal
import subprocess
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

MAX_LINE = 4 * 1024 * 1024


class Interrupted(Exception):
    pass


class IsolationError(RuntimeError):
    pass


@dataclass
class ProcessResult:
    status: str
    exit_code: int | None
    seconds: float


@dataclass
class Invocation:
    argv: list[str]
    env: dict[str, str]
    stdin: str = ""


def clean_env(home: str) -> dict[str, str]:
    keep = ("PATH", "LANG", "LC_ALL", "TERM", "SSL_CERT_FILE", "SSL_CERT_DIR")
    return {
        **{name: os.environ[name] for name in keep if name in os.environ},
        "HOME": home,
        "XDG_CONFIG_HOME": f"{home}/config",
        "XDG_CACHE_HOME": f"{home}/cache",
        "XDG_DATA_HOME": f"{home}/data",
        "XDG_STATE_HOME": f"{home}/state",
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _terminate(process: subprocess.Popen[bytes]) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            break
        if sig == signal.SIGTERM:
            try:
                process.wait(timeout=0.4)
            except subprocess.TimeoutExpired:
                pass
    process.wait(timeout=3)


def _emit(pending: bytes, data: bytes, emit: Callable[[str], None]) -> bytes:
    lines = (pending + data).split(b"\n")
    for line in lines[:-1]:
        if len(line) <= MAX_LINE:
            emit(line.decode("utf-8", "replace").removesuffix("\r"))
    tail = lines[-1]
    if len(tail) > MAX_LINE:
        # Retain a marker until the next newline so a suffix cannot become an event.
        return b" " * (MAX_LINE + 1)
    return tail


def run_process(
    invocation: Invocation,
    cwd: Path,
    timeout: float,
    stdout: Callable[[str], None],
    stderr: Callable[[str], None],
    on_start: Callable[[int], None] | None = None,
) -> ProcessResult:
    start = time.monotonic()
    with (
        subprocess.Popen(
            invocation.argv,
            cwd=cwd,
            env=invocation.env,
            start_new_session=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process,
        selectors.DefaultSelector() as selector,
    ):
        assert process.stdin and process.stdout and process.stderr
        remaining = invocation.stdin.encode()
        if remaining:
            os.set_blocking(process.stdin.fileno(), False)
            selector.register(process.stdin, selectors.EVENT_WRITE)
        else:
            process.stdin.close()
        streams = {process.stdout: stdout, process.stderr: stderr}
        pending = dict.fromkeys(streams, b"")
        for stream in streams:
            selector.register(stream, selectors.EVENT_READ)
        status = "completed"
        drain_until = None
        try:
            if on_start is not None:
                on_start(process.pid)
            while selector.get_map() or process.poll() is None:
                now = time.monotonic()
                if process.poll() is not None and drain_until is None:
                    drain_until = now + 0.2
                if drain_until is not None and now >= drain_until:
                    break
                left = min(start + timeout, drain_until or float("inf")) - now
                if left <= 0:
                    if drain_until is None:
                        status = "timed_out"
                    break
                for key, event in selector.select(min(left, 0.1)):
                    stream = key.fileobj
                    if event == selectors.EVENT_WRITE:
                        try:
                            remaining = remaining[os.write(key.fd, remaining[:65536]) :]
                        except BrokenPipeError:
                            remaining = b""
                        if not remaining:
                            selector.unregister(stream)
                            stream.close()
                        continue
                    data = os.read(key.fd, 65536)
                    if data:
                        pending[stream] = _emit(pending[stream], data, streams[stream])
                    else:
                        selector.unregister(stream)
        except (KeyboardInterrupt, Interrupted):
            status = "cancelled"
        finally:
            _terminate(process)
        for stream, line in pending.items():
            if 0 < len(line) <= MAX_LINE:
                streams[stream](line.decode("utf-8", "replace"))
        if status == "completed" and process.returncode:
            status = "failed"
        return ProcessResult(status, process.returncode, time.monotonic() - start)


@dataclass(frozen=True)
class Backend:
    kind: str
    settings: dict
    evaluation: bool = False

    def home(self, staging: Path) -> str:
        return str(staging / "home") if self.kind == "local" else "/bench/home"

    def check(self, *, agent: bool = True) -> None:
        if self.kind == "local":
            if agent and not self.settings.get("trusted_local"):
                raise ValueError("Local agents require explicit trusted_local opt-in")
        elif self.kind == "docker":
            if not shutil.which("docker"):
                raise ValueError("Docker CLI is unavailable")
            if os.getuid() == 0 or os.getgid() == 0:
                raise ValueError("Run this Docker backend with a non-root UID and GID")
            image = self.image()
            if not image or image.startswith("-"):
                raise ValueError("A preinstalled Docker image is required")
        elif self.kind == "vm":
            self.vm_launcher()
        else:
            raise ValueError(f"Unknown backend {self.kind}")

    def image(self) -> str | None:
        if self.evaluation:
            return self.settings.get("evaluation_image") or self.settings.get("image")
        return self.settings.get("image")

    def vm_launcher(self) -> list[str]:
        key = "vm_evaluator" if self.evaluation else "vm_launcher"
        argv = self.settings.get(key)
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise ValueError(f"Set {key} to a trusted external VM launcher command")
        if not shutil.which(argv[0]):
            raise ValueError(f"External VM launcher {argv[0]} is unavailable")
        return argv

    @contextlib.contextmanager
    def wrap(self, invocation: Invocation, staging: Path):
        if self.kind == "local":
            yield invocation
            return
        if self.kind == "vm":
            yield Invocation(
                [*self.vm_launcher(), str(staging), *invocation.argv],
                {**clean_env(str(staging / "home")), **invocation.env},
                invocation.stdin,
            )
            return

        image = self.image()
        name = f"ai-bench-{uuid.uuid4().hex}"
        if "," in str(staging):
            raise ValueError("Docker staging path cannot contain commas")
        network = "none" if self.evaluation else self.settings.get("docker_network", "none")
        if network == "host" or network.startswith("container:"):
            raise ValueError("Docker host or shared container network is unsupported")
        argv = [
            "docker",
            "run",
            "--rm",
            "-i",
            "--init",
            "--pull=never",
            "--name",
            name,
            "--network",
            network,
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=256m",
            "--pids-limit",
            str(self.settings.get("pids_limit", 128)),
            "--cpus",
            str(self.settings.get("cpus", 2)),
            "--memory",
            str(self.settings.get("memory", "2g")),
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--mount",
            f"type=bind,src={staging},dst=/bench",
            "--workdir",
            "/bench/work",
        ]
        for variable in invocation.env.keys() - {"PATH", "SSL_CERT_FILE", "SSL_CERT_DIR", "TERM"}:
            argv.extend(["--env", variable])
        env = dict(invocation.env)
        if "PATH" in os.environ:
            env["PATH"] = os.environ["PATH"]
        try:
            yield Invocation(
                [*argv, "--entrypoint", invocation.argv[0], image or "", *invocation.argv[1:]],
                env,
                invocation.stdin,
            )
        finally:
            try:
                removal = subprocess.run(
                    ["docker", "rm", "-f", name],
                    env=clean_env(str(staging / "home")),
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise IsolationError("Could not confirm Docker candidate cleanup") from exc
            if removal.returncode and b"No such container" not in removal.stderr:
                raise IsolationError("Could not confirm Docker candidate cleanup")


def host_command(
    argv: list[str], timeout: int = 5, *, env: dict[str, str] | None = None
) -> str | None:
    try:
        result = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout, check=False, env=env
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def command_line(argv: list[str]) -> str:
    return shlex.join(argv)
