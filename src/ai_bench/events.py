"""Persist normalized observable events and supported metrics."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

SECRET_FIELD = re.compile(
    r"(?i)(bearer\s+|(?:api[_-]?key|token|password|authorization)\s*[=:]\s*)[^\s,;]+"
)


class Redactor:
    def __init__(self, values: list[str]):
        variants = {
            variant
            for item in values
            if item
            for variant in (item, quote(item, safe=""), json.dumps(item)[1:-1])
        }
        self.values = sorted(variants, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        for value in self.values:
            text = text.replace(value, "[redacted]")
        return SECRET_FIELD.sub(r"\1[redacted]", text)

    def bytes(self, data: bytes) -> bytes:
        for value in self.values:
            data = data.replace(value.encode(), b"[redacted]")
        return data

    def data(self, value):
        if isinstance(value, str):
            return self(value)
        if isinstance(value, list):
            return [self.data(item) for item in value]
        if isinstance(value, dict):
            return {key: self.data(item) for key, item in value.items()}
        return value


USAGE_KEYS = {
    "prompt_tokens": ("input_tokens", "prompt_tokens", "input"),
    "output_tokens": ("output_tokens", "completion_tokens", "output"),
    "cached_tokens": ("cache_read_input_tokens", "cacheRead", "cached_input_tokens"),
}


@dataclass
class Events:
    harness: str
    logs: Path
    redact: Redactor
    metrics: dict = field(default_factory=dict)
    seen_tools: set[str] = field(default_factory=set)
    result_seen: bool = False
    error_seen: bool = False
    text_size: int = 0
    text_parts: list[str] = field(default_factory=list)
    event_count: int = 0
    stderr_size: int = 0

    def _log(self, name: str, value: str) -> None:
        with (self.logs / name).open("a", encoding="utf-8") as stream:
            stream.write(value)

    def event(self, kind: str, **fields) -> None:
        if self.event_count < 50000:
            self._log("events.jsonl", json.dumps(self.redact.data({"type": kind, **fields})) + "\n")
        self.event_count += 1

    def text(self, message: str, separator: str = "") -> None:
        limit = 2_000_000 + max(map(len, self.redact.values), default=0)
        if self.text_size < limit:
            value = (message + separator)[: limit - self.text_size]
            self.text_parts.append(value)
            self.text_size += len(value)

    def finish(self) -> None:
        if self.text_parts:
            self._log("stdout.log", self.redact("".join(self.text_parts))[:2_000_000])
            self.text_parts.clear()

    def stderr(self, line: str) -> None:
        if self.stderr_size < 1_000_000:
            line = self.redact(line)[: 1_000_000 - self.stderr_size]
            self._log("stderr.log", line + "\n")
            self.stderr_size += len(line) + 1

    def count(self, name: str) -> None:
        self.metrics[name] = self.metrics.get(name, 0) + 1

    def usage(self, usage: dict | None, *, accumulate: bool = False) -> None:
        if not isinstance(usage, dict):
            return
        extracted = {}
        for metric, aliases in USAGE_KEYS.items():
            value = next((usage[key] for key in aliases if key in usage), None)
            if metric == "cached_tokens" and value is None:
                details = usage.get("prompt_tokens_details")
                if isinstance(details, dict):
                    value = details.get("cached_tokens")
            if type(value) is int and value >= 0:
                extracted[metric] = value
                self.metrics[metric] = value + (self.metrics.get(metric, 0) if accumulate else 0)
            elif value is not None:
                self.count("invalid_metrics")
        if extracted:
            self.event("usage", **extracted)

    def tool(self, name: str, tool_id: str | None = None) -> None:
        if tool_id:
            if tool_id in self.seen_tools:
                return
            self.seen_tools.add(tool_id)
        self.count("tool_calls")
        self.event("tool", name=name[:200])

    def stdout(self, line: str) -> None:
        try:
            event = json.loads(line)
            if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                raise ValueError("invalid event")
        except (ValueError, RecursionError):
            if line.strip():
                self.count("malformed_events")
            return
        kind = event["type"]
        try:
            self.handle(kind, event)
        except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
            self.count("malformed_events")

    def handle(self, kind: str, event: dict) -> None:
        session = event.get("session_id") or event.get("sessionID")
        if kind in {"session", "thread.started"}:
            session = event.get("id") or event.get("thread_id")
        if isinstance(session, str):
            self.metrics["session_id"] = self.redact(session[:200])
        if kind in {"error", "turn.failed"} or event.get("is_error") is True:
            self.count("harness_errors")
            self.error_seen = True
            self.event("error")
        if kind in {"result", "agent_end", "agent_settled", "turn.completed", "step_finish"}:
            self.result_seen = True
        if kind in {"result", "usage", "turn.completed"}:
            self.usage(event.get("usage"))
        if kind == "request":
            self.count("api_requests")
        model = event.get("observed_model")
        if isinstance(model, str):
            self.metrics["observed_model"] = self.redact(model)
        if kind == "text":
            part = event.get("part") or event
            self.text(part["text"], "\n" if self.harness == "opencode" else "")
            if type(event.get("ttft")) in (int, float) and 0 <= event["ttft"] < 86400:
                self.metrics["time_to_first_visible_text_seconds"] = event["ttft"]
        elif kind == "assistant":
            for block in event["message"]["content"]:
                if block.get("type") == "text":
                    self.text(block["text"], "\n")
                elif block.get("type") == "tool_use":
                    self.tool(block["name"], block.get("id"))
        elif kind == "user" and self.harness == "claude-code":
            for block in event.get("message", {}).get("content", []):
                if block.get("type") == "tool_result" and block.get("is_error"):
                    self.count("failed_tool_calls")
        elif kind == "message_end":
            message = event["message"]
            if message.get("role") == "assistant":
                self.usage(message.get("usage"), accumulate=True)
                if message.get("stopReason") in {"error", "aborted"}:
                    self.count("assistant_turn_errors")
                for block in message.get("content", []):
                    if block.get("type") == "text":
                        self.text(block["text"], "\n")
        elif kind in {"tool_execution_start", "tool_use", "tool"}:
            part = event.get("part") or event
            self.tool(
                part.get("toolName") or part.get("tool") or part.get("name") or "unknown",
                part.get("toolCallId") or part.get("callID"),
            )
            if event.get("failed") or part.get("state", {}).get("status") == "error":
                self.count("failed_tool_calls")
        elif kind == "tool_execution_end" and event.get("isError"):
            self.count("failed_tool_calls")
        elif kind == "item.completed":
            item = event["item"]
            if item.get("type") == "agent_message":
                self.text(item["text"], "\n")
            elif item.get("type") in {
                "command_execution",
                "file_change",
                "mcp_tool_call",
                "web_search",
            }:
                self.tool(item["type"], item.get("id"))
                if item.get("status") == "failed" or item.get("exit_code") not in (0, None):
                    self.count("failed_tool_calls")
        elif kind == "step_finish":
            tokens = event.get("part", {}).get("tokens", {})
            self.usage(tokens, accumulate=True)
        elif kind in {"auto_retry_start", "retry"}:
            self.count("retries")
        elif kind == "auto_compaction_end":
            self.count("context_compactions")
        elif kind == "agent_end" and not event.get("willRetry"):
            messages = [
                item for item in event.get("messages", []) if item.get("role") == "assistant"
            ]
            if messages and messages[-1].get("stopReason") in {"error", "aborted"}:
                self.error_seen = True
        elif kind == "agent_settled" and event.get("aborted"):
            self.error_seen = True
