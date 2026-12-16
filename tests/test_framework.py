from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from ai_bench.cli import main
from ai_bench.config import Catalog, duration, within
from ai_bench.evaluation import evaluate, finding_metrics
from ai_bench.events import Redactor
from ai_bench.orchestrator import Runner
from ai_bench.scoring import CheckResult, score
from ai_bench.workspace import snapshot

ROOT = Path(__file__).resolve().parents[1]


def test_duration_and_paths(tmp_path):
    assert duration("8h") == 28800
    assert duration("0.5m") == 30
    for value in ("NaN", "-1", "0", "2d"):
        with pytest.raises(ValueError):
            duration(value)
    with pytest.raises(ValueError):
        within(tmp_path, "../outside")


def test_catalog_and_repeat_order():
    catalog = Catalog(ROOT)
    assert len(catalog.tasks) == 23
    experiment = {
        "harnesses": ["mock"],
        "suite": "utilities",
        "repetitions": 3,
        "execution": {"randomise_order": True, "random_seed": 55},
    }
    first = catalog.plan(experiment, {"mock"})
    assert len(first) == 9
    assert first == catalog.plan(experiment, {"mock"})
    for invalid in (
        {**experiment, "repetitions": True},
        {**experiment, "tasks": ["d01"]},
        {**experiment, "execution": {"parallelism": 2}},
        {**experiment, "harnesses": ["api"]},
    ):
        with pytest.raises(ValueError):
            catalog.plan(invalid, {"mock", "api"})


def test_fresh_workspace_drops_unsafe_files(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "ordinary").write_text("keep")
    (source / "empty").mkdir()
    (source / "link").symlink_to("/etc/passwd")
    os.mkfifo(source / "fifo")
    outside = tmp_path / "outside"
    outside.write_text("secret")
    os.link(outside, source / "hardlink")
    target = tmp_path / "candidate"
    skipped = snapshot(source, target)
    assert not (target / "link").exists()
    assert not (target / "hardlink").exists()
    assert not (target / "fifo").exists()
    assert len(skipped) == 3
    assert (target / "ordinary").read_text() == "keep"
    assert (target / "empty").is_dir()


@pytest.mark.parametrize(
    ("mode", "status", "metric"),
    [
        ("success", "completed", "output_tokens"),
        ("failed", "failed", "harness_errors"),
        ("partial", "failed", None),
        ("malformed", "incomplete", "malformed_events"),
        ("invalid-tokens", "completed", "invalid_metrics"),
        ("tool-failure", "completed", "failed_tool_calls"),
        ("child", "timed_out", None),
    ],
)
def test_mock_modes(tmp_path, mode, status, metric):
    runner = Runner(Catalog(ROOT), tmp_path)
    definition = {
        "harnesses": ["mock"],
        "tasks": ["d01"],
        "telemetry": {"enabled": False},
        "execution": {"mock_mode": mode, "timeout": "0.3s" if mode == "child" else "3s"},
    }
    jobs = runner.catalog.plan(definition, {"mock"})
    experiment = runner.create(definition, jobs)
    assert runner.resume(experiment)
    (row,) = runner.db.results(experiment)
    assert row["status"] == status
    path = runner.runs / row["id"]
    assert (path / "evaluation" / "junit.xml").exists()
    if status == "completed":
        assert row["scores"]["objective"]["score"] == 100
        assert row["combined_observed_metrics"]["output_tokens"] == {
            "observed_sum": 3,
            "agents_reporting": 1,
        }
    if metric:
        assert row["agents"][0]["metrics"][metric] >= 1
    if mode == "invalid-tokens":
        assert "prompt_tokens" not in row["agents"][0]["metrics"]
    if mode == "child":
        pid = int((path / "candidate" / "child.pid").read_text())
        if psutil.pid_exists(pid):
            assert psutil.Process(pid).status() == psutil.STATUS_ZOMBIE


def test_resume_skips_completed_jobs_and_recovers_running_rows(tmp_path):
    runner = Runner(Catalog(ROOT), tmp_path)
    definition = {"harnesses": ["mock"], "tasks": ["d01"], "repetitions": 2}
    plan = runner.catalog.plan(definition, {"mock"})
    experiment = runner.create(definition, plan)
    initial = runner.db.start(experiment, 0)
    runner.db.finish(initial, {"status": "completed"})
    abandoned = runner.db.start(experiment, 1)
    assert runner.resume(experiment)
    results = runner.db.results(experiment)
    assert [result["status"] for result in results] == ["completed", "interrupted", "completed"]
    assert results[0]["id"] == initial
    assert results[1]["id"] == abandoned
    assert results[2]["position"] == 1
    assert runner.db.pending(experiment) == []


def test_cli_commands_and_re_evaluation(tmp_path, capsys):
    args = ["--root", str(ROOT), "--state", str(tmp_path / "state")]
    assert main([*args, "list", "suites"]) == 0
    assert "diagnostics" in json.loads(capsys.readouterr().out)
    assert main([*args, "doctor", "--harness", "mock"]) == 0
    capsys.readouterr()
    assert main([*args, "run", "--task", "d01", "--harness", "mock", "--dry-run"]) == 0
    assert not (tmp_path / "state").exists()
    capsys.readouterr()
    assert main([*args, "run", "--task", "d01", "--harness", "mock"]) == 0
    record = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert main([*args, "evaluate", "--run-id", record["run_id"]]) == 0
    assert json.loads(capsys.readouterr().out)["objective"]["score"] == 100
    assert main([*args, "results", "show", record["run_id"]]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "completed"
    for format in ("html", "json", "csv", "markdown"):
        target = tmp_path / f"output.{format}"
        assert main([*args, "report", "--format", format, "--output", str(target)]) == 0
        assert record["run_id"] in target.read_text()


def test_sigterm_persists_cancelled_attempt(tmp_path):
    definition = tmp_path / "experiment.yaml"
    definition.write_text(
        json.dumps(
            {
                "harnesses": ["mock"],
                "tasks": ["d01"],
                "telemetry": {"enabled": False},
                "execution": {"mock_mode": "child", "timeout": "30s"},
            }
        )
    )
    state = tmp_path / "state"
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "ai_bench.cli",
            "--root",
            str(ROOT),
            "--state",
            str(state),
            "experiment",
            "run",
            str(definition),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as process:
        assert process.stdout is not None
        try:
            experiment = process.stdout.readline().split()[-1]
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if any(state.glob("runs/*/logs/events.jsonl")):
                    break
                time.sleep(0.05)
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=5) == 130
        finally:
            if process.poll() is None:
                process.kill()
    runner = Runner(Catalog(ROOT), state)
    (row,) = runner.db.results(experiment)
    assert row["status"] == "cancelled"
    assert len(runner.db.pending(experiment)) == 1


def test_independent_evaluator_needs_isolation_or_trust(tmp_path):
    catalog = Catalog(ROOT)
    private = ROOT / "private-evaluators/01c"
    result = evaluate(
        catalog.tasks["01c"],
        private,
        private / "reference",
        "",
        {"backend": "local"},
        {},
        Redactor([]),
        tmp_path,
    )
    assert all(item["status"] == "unsupported" for item in result["checks"])
    assert result["scores"]["objective"]["score"] is None


def test_preflight_reports_missing_endpoint_and_tool_before_launch(tmp_path, monkeypatch, capsys):
    from ai_bench.harnesses import Adapter

    monkeypatch.setattr(Adapter, "version", lambda self: "fixture")
    monkeypatch.setattr(
        Runner, "missing_tools", lambda self, task: ["pwsh"] if task == "01b" else []
    )
    monkeypatch.delenv("STRATA_ANTHROPIC_URL", raising=False)
    monkeypatch.delenv("STRATA_OPENAI_URL", raising=False)
    args = ["--root", str(ROOT), "--state", str(tmp_path)]
    assert (
        main(
            [
                *args,
                "compare",
                "--harnesses",
                "claude-code,pi",
                "--suite",
                "utilities",
                "--repeat",
                "3",
                "--trusted-local",
            ]
        )
        == 2
    )
    stderr = capsys.readouterr().err
    assert stderr.count("STRATA_ANTHROPIC_URL") == 1
    assert stderr.count("STRATA_OPENAI_URL") == 1
    assert stderr.count("Missing candidate tools: pwsh") == 1
    assert list((tmp_path / "runs").iterdir()) == []


def test_mutated_debugging_reference_fails_private_checks(tmp_path):
    catalog = Catalog(ROOT)
    result = evaluate(
        catalog.tasks["04"],
        ROOT / "private-evaluators/04",
        catalog.tasks["04"].folder / "starter",
        "",
        {"backend": "local"},
        {"trusted_local": True},
        Redactor([]),
        tmp_path,
    )
    failed = {item["id"] for item in result["checks"] if item["status"] == "fail"}
    assert {
        "window",
        "utc",
        "nullable",
        "query",
        "defaults",
        "pagination",
        "resource",
        "reserve",
        "json",
        "cache",
    } <= failed


def test_scoring_coverage_and_evidence_sources():
    checks = [
        CheckResult("a", "correct", "feature", "functional", "objective", 1, "pass", fraction=1),
        CheckResult("b", "unavailable", "feature", "functional", "objective", 1, "unsupported"),
        CheckResult("c", "failed", "feature", "functional", "static", 1, "fail"),
    ]
    values = score(checks, {})
    assert values["objective"]["score"] == 100
    assert values["objective"]["coverage"] == pytest.approx(0.15)
    assert values["static"]["score"] == 0
    assert values["manual"]["score"] is None


def test_finding_scores_do_not_double_count(tmp_path):
    source = ROOT / "private-evaluators/06/reference/findings.json"
    findings = json.loads(source.read_text())
    (tmp_path / "findings.json").write_text(json.dumps([findings[0], findings[0], findings[1]]))
    expected = [{key: item[key] for key in ("cwe", "file", "line")} for item in findings]
    evidence = finding_metrics(tmp_path, {"path": "findings.json", "expected": expected})
    assert evidence["true_positives"] == 2
    assert evidence["false_positives"] == evidence["false_negatives"] == 1
    assert evidence["f1"] == pytest.approx(2 / 3)


def test_manual_review_preserves_objective_results(tmp_path, capsys):
    args = ["--root", str(ROOT), "--state", str(tmp_path / "state")]
    assert main([*args, "run", "--task", "04", "--harness", "mock"]) == 0
    record = json.loads(capsys.readouterr().out.splitlines()[-1])
    rubric = tmp_path / "human.yaml"
    rubric.write_text("explanations:\n  fraction: 0.5\n  reason: Partial diagnosis\n")
    assert main([*args, "review", "--run-id", record["run_id"], "--scores", str(rubric)]) == 0
    assert json.loads(capsys.readouterr().out)["score"] == 50
    assert main([*args, "evaluate", "--run-id", record["run_id"]]) == 0
    scores = json.loads(capsys.readouterr().out)
    assert scores["objective"]["score"] is None
    assert scores["manual"]["score"] == 50


def test_codex_strata_launcher_uses_isolated_home_and_redacts_file_key(
    tmp_path, monkeypatch, capsys
):
    config_home = tmp_path / "config"
    (config_home / "strata").mkdir(parents=True)
    key = "synthetic-strata-key-from-file"
    (config_home / "strata/api-key").write_text(key + "\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
    monkeypatch.delenv("STRATA_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-test-key")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    launcher = bin_dir / "codex-strata"
    launcher.write_text(
        """#!/bin/sh
set -eu
if [ "$1" = --version ]; then printf 'codex fixture\n'; exit; fi
test "$*" = 'exec --json --ephemeral --skip-git-repo-check --sandbox workspace-write -'
test "$CODEX_HOME" = "$HOME/codex"
test -d "$CODEX_HOME"
test -z "${OPENAI_API_KEY:-}"
test -n "$STRATA_API_KEY"
cat >/dev/null
printf '%s\n' "$STRATA_API_KEY" >&2
printf '%s\n' '{"type":"item.completed","item":{"type":"agent_message","text":"BENCHMARK_READY"}}'
printf '%s\n' '{"type":"turn.completed","usage":{"input_tokens":13,"output_tokens":2}}'
"""
    )
    launcher.chmod(0o700)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    arguments = ["--root", str(ROOT), "--state", str(tmp_path / "state")]
    assert main([*arguments, "doctor", "--harness", "codex-strata"]) == 0
    capsys.readouterr()
    assert (
        main([*arguments, "run", "--harness", "codex-strata", "--task", "d01", "--trusted-local"])
        == 0
    )
    record = json.loads(capsys.readouterr().out.splitlines()[-1])
    directory = tmp_path / "state" / "runs" / record["run_id"]
    summary = json.loads((directory / "summary.json").read_text())
    assert summary["model"] == "qwen4-35b-a3b-compact"
    assert summary["scores"]["objective"]["score"] == 100
    assert (directory / "logs/stderr.log").read_text() == "[redacted]\n"
    assert key.encode() not in (tmp_path / "state/results.sqlite3").read_bytes()
