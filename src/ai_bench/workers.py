"""Standalone workers for deterministic smoke runs and text-only inference."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api() -> int:
    config = json.load(sys.stdin)
    body = {
        "model": config["model"],
        "messages": [{"role": "user", "content": config["prompt"]}],
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    for field in ("temperature", "seed", "reasoning_effort", "max_output_tokens"):
        if field in config:
            body["max_completion_tokens" if field == "max_output_tokens" else field] = config[field]
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if key := os.environ.get("BENCH_INFERENCE_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(
        config["url"] + "/chat/completions",
        json.dumps(body).encode(),
        headers,
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    started = time.monotonic()
    emit({"type": "request"})
    try:
        with opener.open(request, timeout=120) as response:
            if response.headers.get_content_type() == "application/json":
                event = json.loads(response.read(4 * 1024 * 1024))
                content = event["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    return 1
                emit({"type": "text", "text": content})
                emit(
                    {
                        "type": "result",
                        "usage": event.get("usage"),
                        "observed_model": event.get("model"),
                    }
                )
                return 0
            done = False
            first = True
            model = None
            for line in iter(lambda: response.readline(4 * 1024 * 1024), b""):
                if not line.startswith(b"data:"):
                    continue
                data = line[5:].strip()
                if data == b"[DONE]":
                    done = True
                    break
                event = json.loads(data)
                if "error" in event:
                    emit({"type": "error"})
                    return 1
                model = event.get("model", model)
                for choice in event.get("choices", []):
                    if text := choice.get("delta", {}).get("content"):
                        emit(
                            {
                                "type": "text",
                                "text": text,
                                "ttft": time.monotonic() - started if first else None,
                            }
                        )
                        first = False
                if event.get("usage"):
                    emit({"type": "usage", "usage": event["usage"]})
            emit({"type": "result" if done else "error", "observed_model": model})
            return 0 if done else 1
    except urllib.error.HTTPError as exc:
        print(f"Inference returned HTTP {exc.code}", file=sys.stderr)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        print(f"Inference response failed ({type(exc).__name__})", file=sys.stderr)
    return 1


def mock(mode: str) -> int:
    emit({"type": "session", "id": "mock-session"})
    if mode in {"timeout", "child"}:
        if mode == "child":
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
            Path("child.pid").write_text(str(child.pid))
        time.sleep(600)
    if mode == "malformed":
        print("{invalid json")
        return 0
    if mode == "failed":
        emit({"type": "error"})
        return 1
    Path("REPORT.md").write_text(
        "# Mock run\n\nDeterministic fixture. No inference or candidate tests executed.\n"
    )
    if mode == "partial":
        return 2
    if mode == "tool-failure":
        emit({"type": "tool", "name": "mock-read", "failed": True})
    emit({"type": "text", "text": "BENCHMARK_READY"})
    emit(
        {
            "type": "result",
            "usage": {"input_tokens": -1 if mode == "invalid-tokens" else 12, "output_tokens": 3},
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(api() if sys.argv[1] == "api" else mock(sys.argv[2]))
