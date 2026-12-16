"""Load catalog documents and resolve experiment matrices."""

from __future__ import annotations

import itertools
import math
import os
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
ENV = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
SECRET_KEYS = {"apikey", "authorization", "password", "secret", "token", "accesstoken"}


def reject_inline_secrets(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = re.sub("[^a-z]", "", str(key).lower())
            if normalized in SECRET_KEYS and item is not None:
                raise ValueError(f"Use environment references for credential field {key}")
            reject_inline_secrets(item)
    elif isinstance(value, list):
        for item in value:
            reject_inline_secrets(item)


def identifier(value: str) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError(f"Invalid identifier {value!r}")
    return value


def duration(value: str | float) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)([smh]?)", str(value))
    if not match:
        raise ValueError(f"Invalid duration {value!r}; use seconds, 30m or 8h")
    amount, unit = match.groups()
    seconds = float(amount) * {"": 1, "s": 1, "m": 60, "h": 3600}[unit]
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Duration must be positive and finite")
    return seconds


def document(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError(f"Expected a mapping in {path}")
    return value


def within(root: Path, name: str) -> Path:
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Path leaves {root}: {name}")
    return path


@dataclass(frozen=True)
class Task:
    id: str
    name: str
    description: str
    version: str
    difficulty: str
    capabilities: list[str]
    timeout: str
    folder: Path
    requirements: list[str] = field(default_factory=list)
    direct: bool = False
    weights: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Model:
    name: str
    model_id: str
    provider: str
    endpoint: dict[str, str] = field(default_factory=dict)
    parameters: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def credential(self, *, required: bool = True) -> str:
        variable = self.endpoint.get("api_key_env")
        if variable is not None and not ENV.fullmatch(variable):
            raise ValueError("Endpoint settings must reference environment variable names")
        key = os.environ.get(variable or "", "")
        config_path = self.endpoint.get("api_key_config_path")
        if not key and config_path:
            config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
            relative_path = Path(config_path)
            if relative_path.is_absolute() or ".." in relative_path.parts:
                raise ValueError(
                    "API key config paths must be relative to the user config directory"
                )
            path = config_home / relative_path
            try:
                key = path.read_text(encoding="utf-8").rstrip("\n")
            except FileNotFoundError:
                pass
        if required and not key and (variable or config_path):
            source = " or ".join(item for item in (variable, config_path) if item)
            raise ValueError(f"Configure {source} before running {self.name}")
        return key

    def connection(self, protocol: str) -> tuple[str, str]:
        url_var = self.endpoint.get(f"{protocol}_url_env", self.endpoint.get("base_url_env"))
        if url_var is not None and not ENV.fullmatch(url_var):
            raise ValueError("Endpoint settings must reference environment variable names")
        url = os.environ.get(url_var or "", "").rstrip("/")
        parts = urlsplit(url)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or any(char.isspace() for char in url)
        ):
            raise ValueError(f"Set {url_var or 'an endpoint variable'} to an explicit HTTP(S) URL")
        _ = parts.port
        return url, self.credential()


class Catalog:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.defaults = document(self.root / "configs/default.yaml")
        self.tasks: dict[str, Task] = {}
        for path in sorted(self.root.glob("benchmarks/*/task.yaml")):
            task = Task(folder=path.parent, **document(path))
            identifier(task.id)
            duration(task.timeout)
            if task.id in self.tasks:
                raise ValueError(f"Duplicate task {task.id}")
            self.tasks[task.id] = task
        self.models: dict[str, Model] = {}
        for path in sorted(self.root.glob("configs/models/*.yaml")):
            settings = document(path)
            reject_inline_secrets(settings)
            model = Model(**settings)
            identifier(model.name)
            if not model.model_id or model.name in self.models:
                raise ValueError(f"Invalid or duplicate model {model.name}")
            self.models[model.name] = model
        self.suites: dict[str, list[str]] = self.defaults["suites"]
        for name, tasks in self.suites.items():
            identifier(name)
            if not tasks or len(tasks) != len(set(tasks)) or set(tasks) - self.tasks.keys():
                raise ValueError(f"Invalid task list in suite {name}")

    def default_model(self, harness: str) -> str:
        if harness == "mock":
            return "mock"
        return self.defaults.get("harness_models", {}).get(harness, self.defaults["default_model"])

    def plan(self, experiment: dict[str, Any], harnesses: set[str]) -> list[dict[str, Any]]:
        reject_inline_secrets(experiment)
        suite, tasks = experiment.get("suite"), experiment.get("tasks")
        if bool(suite) == bool(tasks):
            raise ValueError("Select exactly one suite or task list")
        tasks = self.suites[suite] if suite else tasks
        execution = experiment.get("execution", {})
        repetitions = experiment.get("repetitions", 1)
        if type(repetitions) is not int or repetitions < 1:
            raise ValueError("Repetitions must be a positive integer")
        if execution.get("parallelism", 1) != 1 or not execution.get("fresh_workspace", True):
            raise ValueError("Execution requires sequential runs and fresh workspaces")
        multiplier = execution.get("timeout_multiplier", 1)
        if (
            not isinstance(multiplier, int | float)
            or not math.isfinite(multiplier)
            or multiplier <= 0
        ):
            raise ValueError("timeout_multiplier must be positive and finite")
        workflow = execution.get("workflow", "single")
        if workflow not in {"single", "plan", "review", "team"}:
            raise ValueError(f"Unknown workflow {workflow}")
        backend = execution.get("backend", "local")
        if backend not in {"local", "docker", "vm"}:
            raise ValueError(f"Unknown backend {backend}")
        models = experiment.get("models")
        adapters = experiment.get("harnesses")
        if not adapters or not tasks:
            raise ValueError("Select at least one task and harness")
        entries = []
        versions = {key: self.tasks[key].version for key in tasks}
        for harness, task_id, rep in itertools.product(adapters, tasks, range(1, repetitions + 1)):
            if harness not in harnesses:
                raise ValueError(f"Unknown harness {harness}")
            task = self.tasks[task_id]
            if harness == "api" and (not task.direct or workflow != "single" or backend != "local"):
                raise ValueError(
                    "Direct API requires a text diagnostic, single workflow and local client"
                )
            for name in models or [self.default_model(harness)]:
                if name not in self.models:
                    raise ValueError(f"Unknown model {name}")
                if name == "mock" and harness != "mock":
                    raise ValueError("The mock model requires the mock harness")
                launcher = self.models[name].metadata.get("launcher")
                if (launcher and launcher != harness) or (
                    harness == "codex-strata" and launcher != harness
                ):
                    raise ValueError(f"Model {name} is incompatible with harness {harness}")
                if harness == "codex-strata" and backend != "local":
                    raise ValueError("The codex-strata launcher requires the local backend")
                seconds = duration(execution.get("timeout", task.timeout)) * multiplier
                if not math.isfinite(seconds):
                    raise ValueError("Effective timeout must be finite")
                entries.append(
                    {
                        "harness": harness,
                        "task": task_id,
                        "version": versions[task_id],
                        "model": name,
                        "repetition": rep,
                        "timeout": seconds,
                        "execution": execution,
                        "evaluation": experiment.get("evaluation", {}),
                        "telemetry": experiment.get(
                            "telemetry", self.defaults.get("telemetry", {})
                        ),
                        "conditions": experiment.get("conditions", {}),
                        "instructions": experiment.get(
                            "instructions", self.defaults["instructions"]
                        ),
                        "instruction_version": experiment.get(
                            "instruction_version", self.defaults["instruction_version"]
                        ),
                    }
                )
        if execution.get("randomise_order"):
            random.Random(execution.get("random_seed", 42)).shuffle(entries)
        return entries
