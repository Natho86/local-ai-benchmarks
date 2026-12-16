"""Execute experiment jobs, collect artifacts, and resume interrupted work."""

from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from .config import Catalog, Model, identifier
from .database import Database
from .evaluation import evaluate, write_results
from .events import Events, Redactor
from .execution import Backend, Interrupted, clean_env, host_command, run_process
from .harnesses import Adapter, registry
from .judging import judge
from .scoring import CheckResult, score
from .telemetry import Telemetry, hardware
from .workspace import changes, manifest, reset_home, snapshot, stage

log = logging.getLogger(__name__)
PHASES = {
    "single": (("developer", ""),),
    "plan": (
        ("planner", "Only produce PLAN.md for the next agent. Do not implement code."),
        ("developer", "Read PLAN.md and implement the task."),
    ),
    "review": (
        ("developer", ""),
        (
            "reviewer",
            "Review the workspace against the task. Fix verified defects and update REPORT.md.",
        ),
    ),
    "team": (
        ("developer", ""),
        (
            "tester",
            "Add and run tests against the implemented requirements. Record findings in TEST_REVIEW.md.",
        ),
        ("reviewer", "Review the workspace and tests. Fix verified defects and update REPORT.md."),
    ),
}


def now() -> str:
    return datetime.now(UTC).isoformat()


def atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def redactor(model: Model, telemetry: dict) -> Redactor:
    return Redactor(
        [
            model.credential(required=False),
            os.environ.get(telemetry.get("remote", {}).get("token_env", ""), ""),
        ]
    )


def fingerprint(folder: Path) -> str:
    return hashlib.sha256(json.dumps(manifest(folder), sort_keys=True).encode()).hexdigest()


class Runner:
    def __init__(self, catalog: Catalog, state: Path):
        self.catalog = catalog
        self.state = state.resolve()
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.runs = self.state / "runs"
        self.runs.mkdir(mode=0o700, exist_ok=True)
        self.db = Database(self.state / "results.sqlite3")
        self.adapters = registry()

    def private(self, task_id: str) -> Path:
        return self.catalog.root / "private-evaluators" / task_id

    def preflight(self, plan: list[dict]) -> None:
        issues = {}
        checked_models = set()
        checked_tools = set()
        for job in plan:
            adapter = self.adapters[job["harness"]]
            model_name, task_id = job["model"], job["task"]
            settings = job["execution"]
            backend = Backend(settings.get("backend", "local"), settings)
            pair = (adapter.name, model_name)
            if pair not in checked_models:
                checked_models.add(pair)
                try:
                    backend.check(agent=adapter.name not in {"api", "mock"})
                    if backend.kind == "local" and not adapter.version():
                        raise ValueError(f"{adapter.executable} did not report its version")
                    adapter.validate_model(self.catalog.models[model_name])
                except (OSError, ValueError) as exc:
                    issues[f"{adapter.name} / {model_name}"] = str(exc)
            if (
                backend.kind == "local"
                and adapter.name not in {"api", "mock"}
                and task_id not in checked_tools
            ):
                checked_tools.add(task_id)
                if task_id == "06":
                    issues[f"Task {task_id}"] = (
                        "Security review requires isolated candidate execution"
                    )
                missing = self.missing_tools(task_id)
                if missing:
                    issues[f"Task {task_id}"] = "Missing candidate tools: " + ", ".join(missing)
        if issues:
            reasons = "\n".join(f"  {label} — {reason}" for label, reason in issues.items())
            raise ValueError(f"Benchmark preflight failed\n{reasons}")

    def missing_tools(self, task_id: str) -> list[str]:
        return [tool for tool in self.catalog.tasks[task_id].requirements if not shutil.which(tool)]

    def create(self, definition: dict, plan: list[dict]) -> str:
        fingerprints: dict[str, str] = {}
        secrets = set()
        for job in plan:
            task = self.catalog.tasks[job["task"]]
            if task.id not in fingerprints:
                fingerprints[task.id] = fingerprint(task.folder) + fingerprint(
                    self.private(task.id)
                )
            job["task_fingerprint"] = fingerprints[task.id]
            model = self.catalog.models[job["model"]]
            job["model_config"] = asdict(model)
            scrub = redactor(model, job["telemetry"])
            secrets.update(scrub.values)
            for key in ("conditions", "instructions"):
                job[key] = scrub.data(job[key])
            job["model_config"]["metadata"] = scrub.data(job["model_config"]["metadata"])
        scrub = Redactor(list(secrets))
        return self.db.experiment(scrub.data(definition), plan)

    def resume(self, experiment_id: str) -> bool:
        identifier(experiment_id)
        with (self.state / "execution.lock").open("a") as guard:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError(
                    "An experiment is already running in this state directory"
                ) from exc
            self.db.abandoned(experiment_id)
            for position, job in self.db.pending(experiment_id):
                task = self.catalog.tasks[job["task"]]
                if (
                    fingerprint(task.folder) + fingerprint(self.private(task.id))
                    != job["task_fingerprint"]
                ):
                    raise ValueError(f"Task {task.id} changed since the experiment was created")
                run_id = self.db.start(experiment_id, position)
                summary = self.run(run_id, experiment_id, job)
                result = {
                    "run_id": run_id,
                    "status": summary["status"],
                    "task": task.id,
                    "harness": job["harness"],
                }
                if "reason" in summary:
                    result["reason"] = summary["reason"]
                print(json.dumps(result), flush=True)
                if summary["status"] == "cancelled":
                    return False
        return True

    def run(self, run_id: str, experiment_id: str, job: dict) -> dict:
        task = self.catalog.tasks[job["task"]]
        model = Model(**job["model_config"])
        redact = redactor(model, job["telemetry"])
        adapter = self.adapters[job["harness"]]
        settings = job["execution"]
        backend = Backend(settings.get("backend", "local"), settings)
        path = self.runs / run_id
        path.mkdir(mode=0o700)
        candidate = path / "candidate"
        prompt = (task.folder / "prompt.md").read_text(encoding="utf-8")
        if adapter.name != "api":
            prompt += "\n\n" + job["instructions"]
        (path / "prompt.md").write_text(redact(prompt))
        (path / "config.yaml").write_text(yaml.safe_dump(job, sort_keys=False))
        summary: dict[str, Any] = {
            "id": run_id,
            "experiment_id": experiment_id,
            "task": task.id,
            "task_version": task.version,
            "task_name": task.name,
            "capabilities": task.capabilities,
            "model": model.name,
            "harness": adapter.name,
            "repetition": job["repetition"],
            "status": "incomplete",
            "started": now(),
            "agents": [],
            "hardware": hardware(),
            "requested_model": asdict(model),
            "protocol": adapter.protocol,
            "conditions": job.get("conditions", {}),
            "unsupported_parameters": sorted(
                param
                for param, value in model.parameters.items()
                if value is not None and param not in adapter.supported
            ),
            "unsupported_capabilities": ["session_resumption"],
        }
        atomic_json(path / "metadata.json", summary)
        started = time.monotonic()
        telemetry: Telemetry | None = None
        try:
            backend.check(agent=adapter.name not in {"api", "mock"})
            if task.id == "06" and backend.kind == "local" and adapter.name != "mock":
                raise ValueError("Security review requires isolated candidate execution")
            if backend.kind == "local":
                version = adapter.version()
                if adapter.executable and version is None:
                    raise ValueError(f"{adapter.executable} did not report its version")
                summary["harness_version"] = version
                if adapter.name not in {"api", "mock"}:
                    missing = self.missing_tools(task.id)
                    if missing:
                        raise ValueError("Missing candidate tools: " + ", ".join(missing))
            with tempfile.TemporaryDirectory(prefix="ai-bench-candidate-") as directory:
                staging = Path(directory)
                work = stage(task.folder / "starter", staging)
                before = path / "initial"
                snapshot(work, before)
                git_state = {}
                if shutil.which("git"):
                    git_state = initialize_git(self.catalog.root, work, staging)
                atomic_json(
                    path / "initial-manifest.json", {"files": manifest(before), **git_state}
                )
                telemetry = Telemetry(path / "telemetry", job["telemetry"])
                with telemetry:
                    try:
                        self.generate(
                            adapter,
                            model,
                            backend,
                            staging,
                            work,
                            prompt,
                            job,
                            path,
                            redact,
                            summary,
                            telemetry,
                        )
                    except (Interrupted, KeyboardInterrupt):
                        summary["status"] = "cancelled"
                # Only reach snapshotting if the candidate backend confirmed cleanup.
                summary["omitted_artifacts"] = redact.data(snapshot(work, candidate, redact.bytes))
                (path / "changes.diff").write_text(redact(changes(before, candidate)))
                shutil.rmtree(before)
            if summary["status"] != "cancelled":
                summary.update(self.evaluate_job(run_id, job, summary))
        except (Interrupted, KeyboardInterrupt):
            summary["status"] = "cancelled"
        except (OSError, ValueError, RuntimeError) as exc:
            summary["reason"] = redact(str(exc))
            if summary["status"] == "completed":
                summary["status"] = "incomplete"
            log.error(
                json.dumps({"event": "run_error", "run": run_id, "reason": summary["reason"]})
            )
        summary["finished"] = now()
        summary["seconds"] = time.monotonic() - started
        summary["candidate_seconds"] = sum(agent["seconds"] for agent in summary["agents"])
        summary["combined_observed_metrics"] = aggregate_metrics(summary["agents"])
        if telemetry:
            summary["telemetry"] = telemetry.summary
        atomic_json(path / "summary.json", summary)
        self.db.finish(run_id, summary)
        return summary

    def generate(
        self,
        adapter: Adapter,
        model: Model,
        backend: Backend,
        staging: Path,
        work: Path,
        prompt: str,
        job: dict,
        path: Path,
        redact: Redactor,
        summary: dict,
        telemetry: Telemetry,
    ) -> None:
        phases = PHASES[job["execution"].get("workflow", "single")]
        summary["workflow"] = job["execution"].get("workflow", "single")
        summary["handoff"] = "workspace files" if len(phases) > 1 else None
        deadline = time.monotonic() + job["timeout"]
        for index, (role, instruction) in enumerate(phases):
            reset_home(staging)
            invocation = adapter.prepare(
                model,
                backend,
                staging,
                prompt
                + (f"\n\nYour workflow role is {role}. {instruction}" if instruction else ""),
                job["execution"],
            )
            storage = path / "logs" if index == 0 else path / "logs" / role
            storage.mkdir(parents=True, exist_ok=True)
            for name in ("stdout.log", "stderr.log", "events.jsonl"):
                (storage / name).touch()
            events = Events(adapter.name, storage, redact)
            time_left = deadline - time.monotonic()
            if time_left <= 0:
                summary["status"] = "timed_out"
                return
            # Reserve part of the total budget for remaining roles.
            try:
                with backend.wrap(invocation, staging) as wrapped:
                    result = run_process(
                        wrapped,
                        work,
                        time_left / (len(phases) - index),
                        events.stdout,
                        events.stderr,
                        telemetry.track if backend.kind == "local" else None,
                    )
            finally:
                events.finish()
            status = result.status
            if status == "completed":
                if events.error_seen:
                    status = "failed"
                elif not events.result_seen:
                    status = "incomplete"
                elif adapter.name in {"api", "mock"} and events.metrics.get(
                    "observed_model"
                ) not in (None, model.model_id):
                    status = "incomplete"
                    summary["reason"] = "Reported model ID differs from the requested ID"
            summary["agents"].append(
                {
                    "role": role,
                    **asdict(result),
                    "status": status,
                    "metrics": events.metrics,
                }
            )
            summary["status"] = status
            if status != "completed":
                if status == "failed":
                    lines = (storage / "stderr.log").read_text().strip().splitlines()
                    details = lines[-1][:300] if lines else "See the run's harness logs"
                    message = (
                        f"{adapter.name} exited with code {result.exit_code}"
                        if result.exit_code
                        else f"{adapter.name} reported a failure"
                    )
                    summary["reason"] = f"{message}. {details}"
                elif status == "timed_out":
                    summary["reason"] = f"{adapter.name} reached its execution time limit"
                break

    def evaluate_job(self, run_id: str, job: dict, summary: dict, *, trusted: bool = False) -> dict:
        path = self.runs / identifier(run_id)
        candidate = path / "candidate"
        if not candidate.is_dir():
            raise ValueError("Run has no candidate snapshot available for evaluation")
        task = self.catalog.tasks[job["task"]]
        if task.version != job["version"]:
            raise ValueError("Task version changed since this run")
        if "task_fingerprint" in job and (
            fingerprint(task.folder) + fingerprint(self.private(task.id)) != job["task_fingerprint"]
        ):
            raise ValueError("Task or evaluator contents changed since this run")
        answer_file = path / "logs/stdout.log"
        answer = answer_file.read_text() if answer_file.exists() else ""
        model = Model(**job["model_config"])
        settings = dict(job["evaluation"])
        if trusted:
            settings.update(trusted_local=True)
        if task.id == "06":
            settings["trusted_local"] = False
        payload = evaluate(
            task,
            self.private(task.id),
            candidate,
            answer,
            job["execution"],
            settings,
            redactor(model, job["telemetry"]),
            path / "evaluation",
        )
        if settings.get("llm_judge"):
            try:
                options = settings["judge"]
                reviewer = self.catalog.models[options["model"]]
                if reviewer.model_id == model.model_id or reviewer.name == model.name:
                    raise ValueError("Judge model must differ from candidate model")
                rubric = judge(
                    reviewer,
                    candidate,
                    options["files"],
                    (task.folder / "prompt.md").read_text(),
                    redactor(reviewer, {}),
                    float(options.get("timeout_seconds", 120)),
                    options.get("allowed_origins", []),
                    options.get("allow_external", False),
                )
                checks = [*(CheckResult(**item) for item in payload["checks"]), *rubric]
                payload = {
                    "checks": [asdict(check) for check in checks],
                    "scores": score(checks, task.weights),
                    "judge_model": reviewer.name,
                }
                write_results(payload, path / "evaluation")
            except (KeyError, OSError, ValueError) as exc:
                payload["judge_error"] = str(exc)
        return payload


def initialize_git(catalog: Path, work: Path, staging: Path) -> dict:
    import subprocess

    env = clean_env(str(staging / "home"))
    commands = [
        ["init", "--quiet", "--initial-branch=main"],
        ["add", "--all"],
        [
            "-c",
            "user.name=Benchmark",
            "-c",
            "user.email=benchmark@localhost",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "--quiet",
            "--allow-empty",
            "-m",
            "Benchmark starter",
        ],
    ]
    head = None
    try:
        for args in commands:
            subprocess.run(
                ["git", "-C", str(work), *args], env=env, capture_output=True, timeout=4, check=True
            )
        head = host_command(["git", "-C", str(work), "rev-parse", "HEAD"])
    except (OSError, subprocess.SubprocessError):
        log.warning('{"event":"initial_git_unavailable"}')
    return {
        "workspace_git_head": head,
        "catalog_git_head": host_command(["git", "-C", str(catalog), "rev-parse", "HEAD"]),
    }


def aggregate_metrics(agents: list[dict]) -> dict:
    totals = {}
    for name in (
        "prompt_tokens",
        "output_tokens",
        "cached_tokens",
        "tool_calls",
        "failed_tool_calls",
        "retries",
        "context_compactions",
        "api_requests",
    ):
        values = [agent["metrics"][name] for agent in agents if name in agent["metrics"]]
        if values:
            totals[name] = {"observed_sum": sum(values), "agents_reporting": len(values)}
    return totals
