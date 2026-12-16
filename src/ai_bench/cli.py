"""Installed command line for benchmark definitions, execution and reporting."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import sys
import tempfile
import time
from dataclasses import asdict, replace
from pathlib import Path

import yaml

from .config import Catalog, document, duration, identifier
from .evaluation import evaluate, write_results
from .events import Redactor
from .execution import Interrupted
from .harnesses import registry
from .judging import judge
from .orchestrator import Runner, atomic_json, redactor
from .reporting import render
from .scoring import CheckResult, score


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="ai-bench",
        description="Benchmark local models and coding-agent harnesses.",
        epilog="Try: ai-bench run --harness mock --task d01",
    )
    cli.add_argument(
        "--root", default=".", type=Path, help="Repository containing configs and tasks"
    )
    cli.add_argument("--state", type=Path, help="State directory (default: ROOT/.ai-bench)")
    commands = cli.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="Show the benchmark catalog")
    listing.add_argument("kind", choices=["tasks", "suites", "harnesses", "models"])
    doctor = commands.add_parser(
        "doctor", help="Check local executables and endpoint configuration"
    )
    doctor.add_argument("--harness")
    doctor.add_argument("--model")
    for kind in ("run", "compare"):
        execute = commands.add_parser(kind, help=f"{kind.capitalize()} benchmarks")
        execute.add_argument("--harness" if kind == "run" else "--harnesses", required=True)
        select = execute.add_mutually_exclusive_group(required=True)
        select.add_argument("--task", action="append")
        select.add_argument("--suite")
        execute.add_argument("--model", action="append")
        execute.add_argument("--repeat", type=int, default=1)
        execute.add_argument("--timeout")
        execute.add_argument("--backend", choices=["local", "docker"], default="local")
        execute.add_argument("--image")
        execute.add_argument("--docker-network")
        execute.add_argument("--trusted-local", action="store_true")
        execute.add_argument("--trusted-evaluation", action="store_true")
        execute.add_argument("--evaluation-image")
        execute.add_argument("--strict-local", action="store_true")
        execute.add_argument("--allow-origin", action="append", default=[])
        execute.add_argument("--dry-run", action="store_true")
    experiment = commands.add_parser("experiment", help="Execute a YAML experiment")
    experiment_sub = experiment.add_subparsers(dest="experiment_command", required=True)
    definition = experiment_sub.add_parser("run")
    definition.add_argument("definition", type=Path)
    definition.add_argument("--dry-run", action="store_true")
    resume = commands.add_parser("resume", help="Resume the remaining jobs in an experiment")
    resume.add_argument("experiment_id")
    evaluation = commands.add_parser("evaluate", help="Recheck a preserved candidate snapshot")
    evaluation.add_argument("--run-id", required=True)
    evaluation.add_argument("--trusted-local", action="store_true")
    manual = commands.add_parser(
        "review", help="Import human scores for the declared manual rubric"
    )
    manual.add_argument("--run-id", required=True)
    manual.add_argument("--scores", required=True, type=Path)
    judging = commands.add_parser("judge", help="Opt into independent model-assisted review")
    judging.add_argument("--run-id", required=True)
    judging.add_argument("--model", required=True)
    judging.add_argument("--file", action="append", required=True, help="Candidate file to submit")
    judging.add_argument("--allow-origin", action="append", default=[])
    judging.add_argument(
        "--allow-external",
        action="store_true",
        help="Permit transmission to the configured endpoint",
    )
    judging.add_argument("--timeout", default="2m")
    prune = commands.add_parser(
        "prune", help="Remove expired artifact bundles while keeping SQLite history"
    )
    prune.add_argument("--older-than", required=True, help="Minimum bundle age, e.g. 720h")
    prune.add_argument("--apply", action="store_true", help="Delete the listed artifact bundles")
    results = commands.add_parser("results", help="Inspect SQLite results")
    result_sub = results.add_subparsers(dest="results_command", required=True)
    result_sub.add_parser("list").add_argument("--experiment")
    result_sub.add_parser("show").add_argument("run_id")
    report = commands.add_parser("report", help="Export locally viewable reports")
    report.add_argument("--format", choices=["html", "json", "csv", "markdown"], default="html")
    report.add_argument("--experiment")
    report.add_argument("--output", type=Path)
    references = commands.add_parser(
        "validate-references", help="Run independent checks against trusted references"
    )
    references.add_argument("--task", action="append")
    references.add_argument(
        "--require-measured", action="store_true", help="Fail if any objective check is unavailable"
    )
    return cli


def output(value) -> None:
    print(json.dumps(value, indent=2, default=str))


def build_definition(args) -> dict:
    if args.command == "experiment":
        return document(args.definition)
    execution = {
        "backend": args.backend,
        "trusted_local": args.trusted_local,
        "strict_local": args.strict_local,
        "allowed_origins": args.allow_origin,
    }
    for key in ("timeout", "image", "docker_network"):
        value = getattr(args, key)
        if value is not None:
            execution[key] = value
    evaluation = {"trusted_local": args.trusted_evaluation}
    if args.evaluation_image:
        evaluation.update(backend="docker", evaluation_image=args.evaluation_image)
    harnesses = [args.harness] if args.command == "run" else args.harnesses.split(",")
    return {
        "harnesses": [name.strip() for name in harnesses],
        "tasks": args.task,
        "suite": args.suite,
        "models": args.model,
        "repetitions": args.repeat,
        "execution": execution,
        "evaluation": evaluation,
    }


def reference_validation(catalog: Catalog, tasks: list[str], require_measured: bool) -> int:
    failed = False
    for task_id in tasks:
        task = catalog.tasks[task_id]
        private = catalog.root / "private-evaluators" / task_id
        ref = private / "reference"
        if not ref.is_dir():
            raise ValueError(f"Reference for {task_id} is missing")
        answer = private / "answer.txt"
        with tempfile.TemporaryDirectory() as target:
            result = evaluate(
                task,
                private,
                ref,
                answer.read_text() if answer.exists() else "",
                {"backend": "local"},
                {"trusted_local": True},
                Redactor([]),
                Path(target) / "evaluation",
            )
        checks = result["checks"]
        for check in checks:
            print(
                json.dumps(
                    {
                        "task": task_id,
                        "id": check["id"],
                        "status": check["status"],
                        "reason": check["reason"],
                        "diagnostic": check["diagnostic"],
                    }
                )
            )
            failed = (
                failed
                or check["status"] in {"fail", "partial"}
                or (
                    require_measured
                    and check["source"] == "objective"
                    and check["status"] == "unsupported"
                )
            )
    return int(failed)


def dispatch(args: argparse.Namespace) -> int:
    catalog = Catalog(args.root)
    adapters = registry()
    if args.command == "list":
        fields = {
            "tasks": {
                task.id: {k: v for k, v in asdict(task).items() if k != "folder"}
                for task in catalog.tasks.values()
            },
            "suites": catalog.suites,
            "models": {name: asdict(model) for name, model in catalog.models.items()},
            "harnesses": {
                name: {
                    "executable": adapter.executable,
                    "protocol": adapter.protocol,
                    "settings": sorted(adapter.supported),
                }
                for name, adapter in adapters.items()
            },
        }
        output(fields[args.kind])
        return 0
    if args.command == "doctor":
        selected = [adapters[args.harness]] if args.harness else adapters.values()
        diagnostics = []
        for adapter in selected:
            version = adapter.version()
            message = None
            if adapter.protocol and (args.harness or args.model):
                try:
                    catalog.models[args.model or catalog.defaults["default_model"]].connection(
                        adapter.protocol
                    )
                except ValueError as exc:
                    message = str(exc)
            diagnostics.append(
                {"harness": adapter.name, "version": version, "configuration_error": message}
            )
        output(diagnostics)
        return int(
            bool(args.harness)
            and any(not row["version"] or row["configuration_error"] for row in diagnostics)
        )
    if args.command == "validate-references":
        return reference_validation(
            catalog, args.task or list(catalog.tasks), args.require_measured
        )
    if args.command in {"run", "compare", "experiment"}:
        definition = build_definition(args)
        plan = catalog.plan(definition, set(adapters))
        if args.dry_run:
            output(plan)
            return 0
    runner = Runner(catalog, args.state or catalog.root / ".ai-bench")
    if args.command in {"run", "compare", "experiment"}:
        experiment_id = runner.create(definition, plan)
        print(f"Experiment {experiment_id}", flush=True)
        if not runner.resume(experiment_id):
            return 130
        return (
            0
            if all(row["status"] == "completed" for row in runner.db.results(experiment_id))
            else 1
        )
    if args.command == "resume":
        return 0 if runner.resume(args.experiment_id) else 130
    if args.command == "results":
        if args.results_command == "show":
            output(runner.db.result(identifier(args.run_id)))
        else:
            output(runner.db.results(args.experiment))
        return 0
    if args.command == "evaluate":
        run_id = identifier(args.run_id)
        summary = runner.db.result(run_id)
        path = runner.runs / run_id
        job = document(path / "config.yaml")
        subjective = [
            CheckResult(**check)
            for check in summary.get("checks", [])
            if check["source"] in {"manual", "judge"} and check["status"] != "unsupported"
        ]
        summary.update(runner.evaluate_job(run_id, job, summary, trusted=args.trusted_local))
        if subjective:
            replace_checks(summary, subjective, catalog.tasks[job["task"]].weights, path)
        atomic_json(path / "summary.json", summary)
        runner.db.finish(run_id, summary)
        output(summary["scores"])
        return 0
    if args.command == "judge":
        run_id = identifier(args.run_id)
        summary = runner.db.result(run_id)
        if "scores" not in summary or "task" not in summary:
            raise ValueError("Judge review requires an independently evaluated run")
        model = catalog.models[args.model]
        candidate_model = summary["requested_model"]
        if model.name == summary["model"] or model.model_id == candidate_model["model_id"]:
            raise ValueError("Select a different judge model")
        path = runner.runs / run_id
        task = catalog.tasks[summary["task"]]
        rubric = judge(
            model,
            path / "candidate",
            args.file,
            (task.folder / "prompt.md").read_text(),
            redactor(model, {}),
            duration(args.timeout),
            args.allow_origin,
            args.allow_external,
        )
        replace_checks(summary, rubric, task.weights, path)
        summary["judge_model"] = model.name
        summary["judge_files"] = args.file
        atomic_json(path / "summary.json", summary)
        runner.db.finish(run_id, summary)
        output(summary["scores"]["judge"])
        return 0
    if args.command == "review":
        run_id = identifier(args.run_id)
        summary = runner.db.result(run_id)
        if "scores" not in summary or "task" not in summary:
            raise ValueError("Manual review requires an independently evaluated run")
        scores = document(args.scores)
        checks = manual_scores(summary, scores)
        path = runner.runs / run_id
        replace_checks(summary, checks, catalog.tasks[summary["task"]].weights, path)
        atomic_json(path / "summary.json", summary)
        runner.db.finish(run_id, summary)
        output(summary["scores"]["manual"])
        return 0
    if args.command == "prune":
        deadline = time.time() - duration(args.older_than)
        paths = []
        for row in runner.db.results():
            path = runner.runs / identifier(row["id"])
            if (
                row["status"] not in {"running"}
                and path.is_dir()
                and not path.is_symlink()
                and path.stat().st_mtime < deadline
            ):
                paths.append(path)
        if args.apply:
            for path in paths:
                shutil.rmtree(path)
        output({"applied": args.apply, "artifacts": paths})
        return 0
    suffix = "md" if args.format == "markdown" else args.format
    target = args.output or catalog.root / "reports" / f"benchmark.{suffix}"
    render(runner.db.results(args.experiment), args.format, target, runner.runs)
    print(target)
    return 0


def manual_scores(summary: dict, scores: dict) -> list[CheckResult]:
    manual = {
        check["id"]: CheckResult(**check)
        for check in summary["checks"]
        if check["source"] == "manual"
    }
    if not scores or scores.keys() - manual.keys():
        raise ValueError("Provide scores for declared manual IDs")
    model = summary["requested_model"]
    scrub = Redactor([os.environ.get(model.get("endpoint", {}).get("api_key_env", ""), "")])
    checks = []
    for name, response in scores.items():
        if not isinstance(response, dict):
            raise ValueError(f"Expected fraction and reason for {name}")
        fraction, reason = response.get("fraction"), response.get("reason")
        if (
            type(fraction) not in (int, float)
            or not 0 <= fraction <= 1
            or not isinstance(reason, str)
        ):
            raise ValueError(f"Invalid manual score for {name}")
        checks.append(
            replace(
                manual[name],
                fraction=fraction,
                reason=scrub(reason),
                status={0: "fail", 1: "pass"}.get(fraction, "partial"),
            )
        )
    return checks


def replace_checks(summary: dict, rubric: list[CheckResult], weights: dict, path: Path) -> None:
    checks = {check["id"]: CheckResult(**check) for check in summary["checks"]}
    checks.update((check.id, check) for check in rubric)
    all_checks = list(checks.values())
    summary["checks"] = [asdict(check) for check in all_checks]
    summary["scores"] = score(all_checks, weights)
    write_results({key: summary[key] for key in ("checks", "scores")}, path / "evaluation")


def interrupt(*_) -> None:
    raise Interrupted


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        return dispatch(args)
    except (Interrupted, KeyboardInterrupt):
        return 130
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as exc:
        print(f"ai-bench: {exc}", file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    raise SystemExit(main())
