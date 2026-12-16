"""Evaluate trusted check definitions against disposable candidate snapshots."""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .config import Task, document, duration, identifier, within
from .events import Redactor
from .execution import Backend, Interrupted, Invocation, IsolationError, clean_env, run_process
from .scoring import WEIGHTS, CheckResult, score
from .workspace import snapshot, stage


def assertions(text: str, rule: dict) -> bool:
    if "equals" in rule and text.strip() != rule["equals"]:
        return False
    if "contains" in rule and not all(value in text for value in rule["contains"]):
        return False
    if "excludes" in rule and any(value in text for value in rule["excludes"]):
        return False
    if "json" in rule:
        try:
            if json.dumps(json.loads(text), sort_keys=True) != json.dumps(
                rule["json"], sort_keys=True
            ):
                return False
        except (ValueError, RecursionError):
            return False
    return True


def inspect_file(work: Path, rule: dict) -> bool:
    relative = Path(rule["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Inspection path must be relative to the workspace")
    path = work / relative
    if any(parent.is_symlink() for parent in [path, *path.parents] if parent != work):
        return False
    exists = path.is_file()
    if rule.get("absent", False):
        return not path.exists()
    if rule.get("directory", False):
        return path.is_dir()
    if not exists:
        return False
    if {"equals", "contains", "excludes", "json"} & rule.keys():
        with path.open("rb") as stream:
            data = stream.read(2_000_001)
        return len(data) <= 2_000_000 and assertions(data.decode("utf-8", "replace"), rule)
    return True


def evaluate(
    task: Task,
    private: Path,
    candidate: Path,
    answer: str,
    execution: dict,
    settings: dict,
    redact: Redactor,
    artifacts: Path,
) -> dict:
    definition = document(private / "checks.yaml")
    results = []
    ids = set()
    selected_backend = settings.get("backend", execution.get("backend", "local"))
    backend = Backend(selected_backend, {**execution, **settings}, evaluation=True)
    for spec in definition["checks"]:
        check_id = identifier(spec["id"])
        if check_id in ids:
            raise ValueError(f"Duplicate check {check_id}")
        ids.add(check_id)
        category = spec.get("category", "functional")
        weight = spec.get("weight", 1)
        source = spec.get("source", "objective")
        if (
            category not in WEIGHTS
            or not isinstance(weight, int | float)
            or not 0 < weight < float("inf")
            or source not in {"objective", "static", "manual", "judge"}
        ):
            raise ValueError(f"Invalid scoring definition for {check_id}")
        result = CheckResult(
            check_id,
            spec["description"],
            spec.get("requirement", check_id),
            category,
            source,
            weight,
            "unsupported",
        )
        started = time.monotonic()
        try:
            if source in {"manual", "judge"}:
                result.reason = f"{source} review requires independent input"
            elif not settings.get("static_analysis" if source == "static" else "objective", True):
                result.reason = "Disabled in experiment configuration"
            elif spec.get("platform") and spec["platform"] != platform.system():
                result.reason = f"Requires {spec['platform']}"
            elif (
                spec.get("requires")
                and backend.kind == "local"
                and any(not shutil.which(tool) for tool in spec["requires"])
            ):
                result.reason = "Missing validation tools: " + ", ".join(spec["requires"])
            elif (
                spec.get("steps") and backend.kind == "local" and not settings.get("trusted_local")
            ):
                result.reason = (
                    "Executing generated code requires an isolated evaluator or explicit trust"
                )
            else:
                with tempfile.TemporaryDirectory(prefix="ai-bench-check-") as directory:
                    staging = Path(directory)
                    work = stage(candidate, staging)
                    verdicts = run_check(
                        spec, private, staging, work, answer, backend, result, redact
                    )
                    if verdicts and all(verdicts):
                        preserve_screenshots(
                            spec.get("screenshots", []), work, artifacts.parent / "screenshots"
                        )
                if "f1" in result.metrics:
                    result.fraction = result.metrics["f1"]
                    result.status = {0: "fail", 1: "pass"}.get(result.fraction, "partial")
                elif verdicts is not None:
                    fraction = sum(verdicts) / len(verdicts) if verdicts else 0
                    result.fraction = (
                        fraction if spec.get("partial") else float(all(verdicts) and bool(verdicts))
                    )
                    result.status = {0: "fail", 1: "pass"}.get(result.fraction, "partial")
                    if result.fraction < 1 and not result.reason:
                        result.reason = "One or more acceptance assertions failed"
        except (OSError, ValueError, IsolationError) as exc:
            result.reason = redact(str(exc))
        result.seconds = time.monotonic() - started
        results.append(result)
    artifacts.mkdir(parents=True, exist_ok=True)
    weights = {
        key: value
        for key, value in task.weights.items()
        if key in WEIGHTS and isinstance(value, int | float) and 0 <= value < float("inf")
    }
    if len(weights) != len(task.weights) or sum({**WEIGHTS, **weights}.values()) <= 0:
        raise ValueError(f"Invalid category weights for {task.id}")
    payload = {"checks": [asdict(result) for result in results], "scores": score(results, weights)}
    write_results(payload, artifacts)
    return payload


def run_check(
    spec: dict,
    private: Path,
    staging: Path,
    work: Path,
    answer: str,
    backend: Backend,
    result: CheckResult,
    redact: Redactor,
) -> list[bool] | None:
    verdicts = []
    if "answer" in spec:
        verdicts.append(assertions(answer, spec["answer"]))
    if "inputs" in spec:
        inputs = within(private, spec["inputs"])
        if not inputs.is_dir():
            raise ValueError("Probe input directory does not exist")
        snapshot(inputs, work)
    for step in spec.get("steps", []):
        backend.check(agent=False)
        outputs: dict[str, list[str]] = {"stdout": [], "stderr": []}

        def collect(stream: str, line: str) -> None:
            lines = outputs[stream]
            if len(lines) < 2000:
                lines.append(line[:4000])

        argv = list(step["argv"])
        if backend.kind == "local" and argv[0] == "python3":
            argv[0] = sys.executable
        if script := step.get("script"):
            argv.extend(["-c", within(private, script).read_text(encoding="utf-8")])
        env = clean_env(backend.home(staging))
        if backend.kind == "local" and spec.get("screenshots"):
            env.update(
                {
                    name: os.environ[name]
                    for name in (
                        "PLAYWRIGHT_BROWSERS_PATH",
                        "PLAYWRIGHT_CHROMIUM_EXECUTABLE",
                        "PLAYWRIGHT_NODEJS_PATH",
                        "LD_LIBRARY_PATH",
                    )
                    if name in os.environ
                }
            )
        invocation = Invocation(argv, env, step.get("stdin", ""))
        with backend.wrap(invocation, staging) as wrapped:
            process = run_process(
                wrapped,
                work,
                duration(step.get("timeout", "30s")),
                lambda line: collect("stdout", line),
                lambda line: collect("stderr", line),
            )
        if process.status == "cancelled":
            raise Interrupted
        if spec.get("supports_skip") and process.exit_code == 125:
            result.reason = "Optional tool or runtime is unavailable"
            return None
        transcript = {name: "\n".join(lines) for name, lines in outputs.items()}
        result.diagnostic = (result.diagnostic + "\n" + redact(transcript["stderr"]))[-4000:]
        passed = process.status in {"completed", "failed"} and process.exit_code == step.get(
            "exit", 0
        )
        for name in ("stdout", "stderr"):
            if name in step:
                passed = passed and assertions(transcript[name], step[name])
        verdicts.append(passed)
        if not passed:
            result.reason = f"Probe failed ({process.status}, exit code {process.exit_code})"
            if not spec.get("partial"):
                break
    verdicts.extend(inspect_file(work, rule) for rule in spec.get("files", []))
    if "findings" in spec:
        result.metrics = finding_metrics(work, spec["findings"])
    return verdicts


def finding_metrics(work: Path, definition: dict) -> dict:
    relative = definition["path"]
    if not inspect_file(work, {"path": relative}):
        answers = []
    else:
        try:
            with (work / relative).open("rb") as stream:
                answers = json.loads(stream.read(256_000))
        except (ValueError, RecursionError):
            answers = []
    if not isinstance(answers, list):
        answers = []
    remaining = list(definition["expected"])
    matches = 0
    for answer in answers:
        if not isinstance(answer, dict) or type(answer.get("line")) is not int:
            continue
        text_fields = (
            "title",
            "cwe",
            "file",
            "root_cause",
            "preconditions",
            "impact",
            "remediation",
        )
        if any(
            not isinstance(answer.get(key), str) or not answer[key].strip() for key in text_fields
        ):
            continue
        for item in remaining:
            if (
                answer["cwe"] == item["cwe"]
                and answer["file"] == item["file"]
                and abs(answer["line"] - item["line"]) <= 1
            ):
                remaining.remove(item)
                matches += 1
                break
    precision = matches / len(answers) if answers else 0
    recall = matches / len(definition["expected"]) if definition["expected"] else 0
    return {
        "true_positives": matches,
        "false_positives": len(answers) - matches,
        "false_negatives": len(remaining),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
    }


def preserve_screenshots(names: list[str], work: Path, target: Path) -> None:
    for name in names:
        if (
            not name.endswith(".png")
            or Path(name).name != name
            or not inspect_file(work, {"path": name})
        ):
            continue
        with (work / name).open("rb") as stream:
            data = stream.read(2_000_001)
        if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) <= 2_000_000:
            target.mkdir(parents=True, exist_ok=True)
            (target / name).write_bytes(data)


def write_results(payload: dict[str, Any], artifacts: Path) -> None:
    checks = payload["checks"]
    (artifacts / "results.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
    (artifacts / "static-analysis.json").write_text(
        json.dumps([check for check in checks if check["source"] == "static"], indent=2)
    )
    tree = ET.Element(
        "testsuite",
        tests=str(len(checks)),
        failures=str(sum(check["status"] in {"fail", "partial"} for check in checks)),
        skipped=str(sum(check["status"] == "unsupported" for check in checks)),
    )
    for check in checks:
        node = ET.SubElement(tree, "testcase", name=check["id"], time=f"{check['seconds']:.6f}")
        if check["status"] == "unsupported":
            ET.SubElement(node, "skipped", message=check["reason"])
        elif check["status"] != "pass":
            ET.SubElement(node, "failure", message=check["reason"])
    ET.ElementTree(tree).write(artifacts / "junit.xml", encoding="utf-8", xml_declaration=True)
