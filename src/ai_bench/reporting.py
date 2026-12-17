"""Export historical results and render self-contained reports."""

from __future__ import annotations

import base64
import csv
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, PackageLoader, select_autoescape


def groups(rows: list[dict]) -> list[dict]:
    buckets = defaultdict(list)
    for row in rows:
        if "task" not in row:
            continue
        objective = row.get("scores", {}).get("objective", {})
        evidence = tuple(
            check["id"]
            for check in row.get("checks", [])
            if check["source"] == "objective" and check["status"] != "unsupported"
        )
        config = row.get("requested_model", {})
        key = (
            row["experiment_id"],
            row["task"],
            row["task_version"],
            row["model"],
            row["harness"],
            row.get("workflow"),
            json.dumps(config, sort_keys=True),
            objective.get("coverage", 0),
            evidence,
        )
        buckets[key].append(row)
    summaries = []
    for key, items in buckets.items():
        experiment, task, version, model, harness, workflow, _, coverage, _ = key
        scores = [
            item["scores"]["objective"]["score"]
            for item in items
            if item.get("scores", {}).get("objective", {}).get("score") is not None
        ]
        summaries.append(
            {
                "experiment": experiment,
                "task": task,
                "version": version,
                "model": model,
                "harness": harness,
                "workflow": workflow,
                "coverage": coverage,
                "runs": len(items),
                "completion_rate": sum(item["status"] == "completed" for item in items)
                / len(items),
                "mean": statistics.mean(scores) if scores else None,
                "median": statistics.median(scores) if scores else None,
                "min": min(scores) if scores else None,
                "max": max(scores) if scores else None,
                "stdev": statistics.stdev(scores) if len(scores) > 1 else None,
            }
        )
    return summaries


def number(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}"


def render(rows: list[dict], format_name: str, output: Path, runs: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    aggregates = groups(rows)
    if format_name == "json":
        output.write_text(
            json.dumps({"schema_version": 1, "runs": rows, "aggregates": aggregates}, indent=2)
        )
        return
    if format_name == "csv":
        fields = [
            "id",
            "experiment_id",
            "task",
            "task_version",
            "harness",
            "model",
            "workflow",
            "status",
            "seconds",
            "candidate_seconds",
            "strata_input_tokens",
            "strata_output_tokens",
            "score",
            "coverage",
        ]
        with output.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                objective = row.get("scores", {}).get("objective", {})
                server_tokens = row.get("telemetry", {}).get("strata_server_tokens", {})
                values = {
                    **row,
                    **objective,
                    "strata_input_tokens": server_tokens.get("input_tokens"),
                    "strata_output_tokens": server_tokens.get("output_tokens"),
                }
                writer.writerow({field: spreadsheet(values.get(field)) for field in fields})
        return
    if format_name == "markdown":
        lines = [
            "# Benchmark report",
            "",
            "| Run | Task | Harness | Status | Strata input tokens | Strata output tokens | Objective | Coverage |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
        ]
        for row in rows:
            evidence = row.get("scores", {}).get("objective", {})
            lines.append(
                "| "
                + " | ".join(
                    str(value).replace("|", "\\|").replace("\n", " ")
                    for value in (
                        row["id"],
                        row.get("task", "—"),
                        row.get("harness", "—"),
                        row["status"],
                        (row.get("telemetry", {}).get("strata_server_tokens") or {}).get("input_tokens", "—"),
                        (row.get("telemetry", {}).get("strata_server_tokens") or {}).get("output_tokens", "—"),
                        number(evidence.get("score")),
                        f"{evidence.get('coverage', 0):.0%}",
                    )
                )
                + " |"
            )
        output.write_text("\n".join(lines) + "\n")
        return
    env = Environment(
        loader=PackageLoader("ai_bench", "templates"), autoescape=select_autoescape(["html"])
    )

    def artifact(run_id: str, name: str) -> str | None:
        path = runs / run_id / name
        return quote(os.path.relpath(path, output.parent)) if path.is_file() else None

    def screenshot(run_id: str, name: str) -> str | None:
        path = runs / run_id / "screenshots" / name
        if not path.is_file() or path.stat().st_size > 2_000_000:
            return None
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")

    output.write_text(
        env.get_template("report.html").render(
            rows=rows,
            aggregates=aggregates,
            number=number,
            artifact=artifact,
            screenshot=screenshot,
            points=plot_data(rows),
            series=telemetry_data(rows, runs),
        )
    )


def spreadsheet(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def plot_data(rows: list[dict]) -> list[dict]:
    points = []
    for row in rows:
        objective = row.get("scores", {}).get("objective", {})
        if objective.get("score") is not None and row.get("candidate_seconds") is not None:
            points.append(
                {
                    "seconds": row["candidate_seconds"],
                    "score": objective["score"],
                    "coverage": objective["coverage"],
                    "task": row["task"],
                    "harness": row["harness"],
                }
            )
    return points


def telemetry_data(rows: list[dict], runs: Path) -> list[dict]:
    series = []
    for row in rows[-10:]:
        host = runs / row["id"] / "telemetry"
        for file, label, field, scale in (
            ("system.csv", "RAM (GiB)", "ram_used_bytes", 1024**3),
            ("gpu.csv", "GPU utilization (%)", "util_percent", 1),
        ):
            path = host / file
            if not path.is_file():
                continue
            values = []
            with path.open(newline="") as stream:
                for sample in csv.DictReader(stream):
                    try:
                        values.append(
                            [float(sample["elapsed_seconds"]), float(sample[field]) / scale]
                        )
                    except (KeyError, ValueError):
                        continue
            if values:
                stride = max(1, len(values) // 500)
                series.append({"run": row["id"], "label": label, "values": values[::stride]})
    return series
