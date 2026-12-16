"""Copy, fingerprint and compare candidate files without following links."""

from __future__ import annotations

import difflib
import hashlib
import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path

MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_FILES = 10000
IGNORE = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "node_modules"}


def snapshot(
    source: Path, target: Path, redact: Callable[[bytes], bytes] | None = None
) -> list[str]:
    target.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        return []
    if source.is_symlink() or not source.is_dir():
        raise ValueError(f"Expected a real workspace directory: {source.name}")
    omissions: list[str] = []
    total = 0
    count = 0
    for directory, children, files in os.walk(source, followlinks=False):
        base = Path(directory)
        relative = base.relative_to(source)
        (target / relative).mkdir(parents=True, exist_ok=True)
        children[:] = sorted(
            name for name in children if name not in IGNORE and not (base / name).is_symlink()
        )
        for name in sorted(files):
            path = base / name
            rel = relative / name
            info = path.lstat()
            count += 1
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE:
                omissions.append(str(rel))
                continue
            if total + info.st_size > MAX_TOTAL or count > MAX_FILES:
                omissions.append("workspace snapshot limit reached")
                return omissions
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(
                os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
            ) as stream:
                content = stream.read(MAX_FILE + 1)
            if len(content) > MAX_FILE:
                omissions.append(str(rel))
                continue
            dest.write_bytes(redact(content) if redact else content)
            dest.chmod(0o700 if info.st_mode & stat.S_IXUSR else 0o600)
            total += len(content)
    return omissions


def stage(starter: Path, staging: Path) -> Path:
    work = staging / "work"
    (staging / "home").mkdir(mode=0o700)
    snapshot(starter, work)
    return work


def reset_home(staging: Path) -> None:
    home = staging / "home"
    if home.is_symlink():
        home.unlink()
    elif home.is_dir():
        shutil.rmtree(home)
    elif home.exists():
        home.unlink()
    home.mkdir(mode=0o700)


def manifest(path: Path) -> dict[str, str]:
    return {
        str(file.relative_to(path)): hashlib.sha256(file.read_bytes()).hexdigest()
        for file in sorted(path.rglob("*"))
        if not (set(file.relative_to(path).parts) & IGNORE)
        and not file.is_symlink()
        and file.is_file()
    }


def changes(before: Path, after: Path) -> str:
    left, right = manifest(before), manifest(after)
    output = []
    for name in sorted(left.keys() | right.keys()):
        if left.get(name) == right.get(name):
            continue
        old = (before / name).read_bytes() if name in left else b""
        new = (after / name).read_bytes() if name in right else b""
        if max(len(old), len(new)) > 128000 or b"\0" in old + new:
            output.append(f"Binary or large file changed: {name}\n")
            continue
        output.extend(
            difflib.unified_diff(
                old.decode("utf-8", "replace").splitlines(keepends=True),
                new.decode("utf-8", "replace").splitlines(keepends=True),
                fromfile=f"a/{name}" if name in left else "/dev/null",
                tofile=f"b/{name}" if name in right else "/dev/null",
            )
        )
    return "".join(output)
