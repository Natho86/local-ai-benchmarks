from __future__ import annotations

import io
import json
import os
import subprocess
import sys

import pytest

from ai_bench import workers
from ai_bench.config import Model
from ai_bench.events import Events, Redactor
from ai_bench.execution import Backend, Invocation, run_process
from ai_bench.harnesses import ADAPTERS, enforce_origin
from ai_bench.telemetry import Telemetry, strata_sample


def local_model():
    return Model(
        "fixture",
        "lab-35b",
        "strata",
        {
            "base_url_env": "TEST_INFERENCE_URL",
            "api_key_env": "TEST_INFERENCE_SECRET",
        },
        {"temperature": 0.2, "context_window": 32768},
    )


def test_claude_and_pi_explicit_routing(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_INFERENCE_URL", "http://127.0.0.1:8080")
    monkeypatch.setenv("TEST_INFERENCE_SECRET", "synthetic-benchmark-key")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "should-not-be-inherited")
    (tmp_path / "home").mkdir()
    backend = Backend("docker", {"image": "lab"})
    claude = ADAPTERS["claude-code"].prepare(local_model(), backend, tmp_path, "prompt", {})
    assert claude.argv[:2] == ["claude", "-p"]
    assert claude.env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:8080"
    assert claude.stdin == "prompt"
    assert "AWS_ACCESS_KEY_ID" not in claude.env
    pi = ADAPTERS["pi"].prepare(local_model(), backend, tmp_path, "prompt", {})
    provider = json.loads((tmp_path / "home/pi/models.json").read_text())["providers"]["strata"]
    assert provider["apiKey"] == "$BENCH_INFERENCE_KEY"
    assert provider["models"][0]["contextWindow"] == 32768
    assert "strata/lab-35b" in pi.argv
    assert pi.env["STRATA_API_KEY"] == "synthetic-benchmark-key"
    monkeypatch.delenv("TEST_INFERENCE_URL")
    with pytest.raises(ValueError, match="explicit HTTP"):
        ADAPTERS["pi"].prepare(local_model(), backend, tmp_path, "prompt", {})


def test_strict_origin_rules():
    enforce_origin("http://127.0.0.1:8080/v1", ["http://127.0.0.1:8080"])
    for target in ("http://example.invalid", "https://8.8.8.8", "http://169.254.1.1"):
        with pytest.raises(ValueError):
            enforce_origin(target, [target])
    with pytest.raises(ValueError, match="exact origin"):
        enforce_origin("http://10.0.0.1:8080/v1", ["http://10.0.0.1"])


def test_docker_policy_and_cleanup(monkeypatch, tmp_path):
    calls = []

    def fake(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(subprocess, "run", fake)
    backend = Backend("docker", {"image": "local:test", "docker_network": "lab"}, evaluation=True)
    initial = Invocation(
        ["python3", "-V"], {"HOME": "/bench/home", "BENCH_INFERENCE_KEY": "fixture"}
    )
    with backend.wrap(initial, tmp_path) as command:
        assert ["--network", "none"] == command.argv[command.argv.index("--network") :][:2]
        assert "--read-only" in command.argv
        assert "--cap-drop=ALL" in command.argv
        assert "--pids-limit" in command.argv
        assert "/var/run/docker.sock" not in " ".join(command.argv)
        assert "fixture" not in command.argv
    assert calls[0][:3] == ["docker", "rm", "-f"]


def test_event_redaction_and_reasoning_exclusion(tmp_path):
    secret = "secret-test-key"
    events = Events("pi", tmp_path, Redactor([secret]))
    events.stdout(
        json.dumps(
            {
                "type": "message_end",
                "message": {
                    "role": "assistant",
                    "usage": {"input": 4, "output": 2, "cacheRead": 1},
                    "content": [
                        {"type": "thinking", "thinking": "hidden reasoning"},
                        {"type": "text", "text": f"Output {secret}"},
                    ],
                },
            }
        )
    )
    events.stdout(
        json.dumps(
            {
                "type": "tool_execution_start",
                "toolName": "read",
                "toolCallId": "one",
                "args": {"path": "omit-me"},
            }
        )
    )
    events.stdout(json.dumps({"type": "tool_execution_end", "isError": True, "toolCallId": "one"}))
    events.stderr(f"Authorization: Bearer {secret}")
    events.text("The partial secret-test")
    events.text("-key spans messages")
    events.finish()
    content = "".join(path.read_text() for path in tmp_path.iterdir())
    assert "[redacted]" in content
    assert not any(text in content for text in (secret, "hidden reasoning", "omit-me"))
    assert events.metrics["cached_tokens"] == 1
    assert events.metrics["failed_tool_calls"] == 1


def test_direct_api_stream(monkeypatch, capsys):
    config = {"url": "http://127.0.0.1:1234/v1", "model": "fixture", "prompt": "answer"}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(config)))
    monkeypatch.setenv("BENCH_INFERENCE_KEY", "test-api-key")
    response = io.BytesIO(
        b'data: {"model":"fixture","choices":[{"delta":{"reasoning_content":"exclude"}}]}\n'
        b'data: {"model":"fixture","choices":[{"delta":{"content":"OK"}}]}\n'
        b'data: {"choices":[],"usage":{"prompt_tokens":11,"completion_tokens":2}}\n'
        b"data: [DONE]\n"
    )
    response.headers = type("Headers", (), {"get_content_type": lambda self: "text/event-stream"})()

    class Opener:
        def open(self, request, timeout):
            assert request.full_url.endswith("/v1/chat/completions")
            assert request.get_header("Authorization") == "Bearer test-api-key"
            return response

    monkeypatch.setattr(workers.urllib.request, "build_opener", lambda *args: Opener())
    assert workers.api() == 0
    out = capsys.readouterr().out
    assert "exclude" not in out
    assert "test-api-key" not in out
    assert '"type": "text", "text": "OK"' in out
    assert '"prompt_tokens": 11' in out


def test_process_stream_capture_and_partial_timeout(tmp_path):
    out = []
    result = run_process(
        Invocation(
            [sys.executable, "-u", "-c", "import time; print('partial'); time.sleep(5)"], {}
        ),
        tmp_path,
        0.2,
        out.append,
        out.append,
    )
    assert result.status == "timed_out"
    assert out == ["partial"]


def test_client_and_strata_telemetry(tmp_path, monkeypatch):
    monkeypatch.setattr("ai_bench.telemetry.host_command", lambda *a, **kw: "0, 45, 1024, 56, 25")
    telemetry = Telemetry(tmp_path, {"sample_interval_seconds": 1})
    telemetry.track(os.getpid())
    telemetry.sample()
    assert telemetry.summary["peak_gpu_util_percent"] == 45
    assert (tmp_path / "system.csv").is_file()
    assert (tmp_path / "gpu.csv").is_file()
    assert (tmp_path / "candidate.csv").is_file()
    assert telemetry.summary["candidate_peak_sum_rss_bytes"] > 0
    sample = strata_sample(
        {
            "gpu_util": 65,
            "live_tok_s": 13.4,
            "prompt": "private",
            "totals": {"requests": 2, "access_token": "secret"},
        }
    )
    assert sample == {
        "gpu_util": 65,
        "live_tok_s": 13.4,
        "totals": {"requests": 2},
        "adapter": "strata",
    }
