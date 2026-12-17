"""Translate the catalog's model settings into documented harness invocations."""

from __future__ import annotations

import ipaddress
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from urllib.parse import urlsplit

from .config import Model
from .execution import Backend, Invocation, clean_env, host_command


@dataclass(frozen=True)
class Adapter:
    name: str
    executable: str | None
    protocol: str | None
    supported: frozenset[str] = frozenset()

    def version(self) -> str | None:
        if not self.executable:
            return "built-in"
        with tempfile.TemporaryDirectory(prefix="ai-bench-version-") as home:
            return host_command([self.executable, "--version"], env=clean_env(home))

    def validate_model(self, model: Model) -> None:
        if self.protocol:
            model.connection(self.protocol)

    def prepare(
        self,
        model: Model,
        backend: Backend,
        staging: Path,
        prompt: str,
        execution: dict,
    ) -> Invocation:
        home = backend.home(staging)
        env = clean_env(home)
        data = staging / "home"
        if self.name == "mock":
            if backend.kind != "local":
                raise ValueError("The built-in mock uses a trusted local subprocess")
            return Invocation(
                [
                    sys.executable,
                    str(Path(__file__).with_name("workers.py")),
                    "mock",
                    execution.get("mock_mode", "success"),
                ],
                env,
            )
        if self.executable and backend.kind == "local" and not shutil.which(self.executable):
            raise ValueError(f"Install {self.executable} or configure an isolated image")
        assert self.protocol
        url, key = model.connection(self.protocol)
        provider_id = "strata" if model.provider == "strata" else "bench-local"
        if key:
            env["BENCH_INFERENCE_KEY"] = key
            if model.provider == "strata":
                env["STRATA_API_KEY"] = key
        if execution.get("strict_local"):
            if self.name != "api":
                raise ValueError(
                    "Strict local-only enforcement is available for the direct API client"
                )
            enforce_origin(url, execution.get("allowed_origins", []))
        params = {
            k: v for k, v in model.parameters.items() if k in self.supported and v is not None
        }
        if self.name == "api":
            return Invocation(
                [sys.executable, str(Path(__file__).with_name("workers.py")), "api"],
                env,
                json.dumps({"url": url, "model": model.model_id, "prompt": prompt, **params}),
            )
        if self.name == "claude-code":
            env.update(
                {
                    "ANTHROPIC_BASE_URL": url,
                    "ANTHROPIC_AUTH_TOKEN": key or "local",
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                    "ANTHROPIC_DEFAULT_HAIKU_MODEL": model.model_id,
                    "ANTHROPIC_DEFAULT_SONNET_MODEL": model.model_id,
                    "ANTHROPIC_DEFAULT_OPUS_MODEL": model.model_id,
                    "CLAUDE_CODE_SUBAGENT_MODEL": model.model_id,
                }
            )
            tool_set = execution.get("claude_tools", "Read,Glob,Grep,Edit,Write,Bash")
            command = [
                "claude",
                "-p",
                "--dangerously-skip-permissions",
                "--verbose",
                "--output-format",
                "stream-json",
                "--model",
                model.model_id,
                "--setting-sources",
                "",
                "--tools",
                tool_set,
                "--allowedTools",
                tool_set,
                "--strict-mcp-config",
                "--mcp-config",
                '{"mcpServers":{}}',
                "--no-session-persistence",
            ]
            return Invocation(command, env, prompt)
        if self.name in {"pi", "oh-my-pi"}:
            definition = {"id": model.model_id}
            if "context_window" in params:
                definition["contextWindow"] = params["context_window"]
            if "max_output_tokens" in params:
                definition["maxTokens"] = params["max_output_tokens"]
            if "temperature" in params:
                definition["samplingParams"] = {"temperature": params["temperature"]}
            provider = {"baseUrl": url, "api": "openai-completions", "models": [definition]}
            cli = [
                self.executable or "pi",
                "--mode",
                "json",
                "--no-session",
                "--model",
                f"{provider_id}/{model.model_id}",
            ]
            if self.name == "pi":
                provider["apiKey"] = "$BENCH_INFERENCE_KEY" if key else "local"
                provider["authHeader"] = bool(key)
                env["PI_CODING_AGENT_DIR"] = f"{home}/pi"
                folder = data / "pi"
                filename = "models.json"
                cli.extend(["--no-extensions", "--no-skills", "--no-prompt-templates"])
            else:
                provider.update({"apiKey": "BENCH_INFERENCE_KEY"} if key else {"auth": "none"})
                folder = data / ".omp/agent"
                filename = "models.yml"
            folder.mkdir(parents=True)
            (folder / filename).write_text(json.dumps({"providers": {provider_id: provider}}))
            return Invocation(cli, env, prompt)
        if self.name == "codex":
            settings = [
                'model_provider="bench-local"',
                'model_providers.bench-local.name="Benchmark"',
                f"model_providers.bench-local.base_url={json.dumps(url)}",
                'model_providers.bench-local.wire_api="responses"',
            ]
            if key:
                settings.append('model_providers.bench-local.env_key="BENCH_INFERENCE_KEY"')
            argv = ["--model", model.model_id]
            for setting in settings:
                argv.extend(["-c", setting])
            return codex_invocation(self.executable or "codex", staging, home, env, argv, prompt)
        if self.name == "opencode":
            env["OPENCODE_CONFIG_CONTENT"] = json.dumps(
                {
                    "model": f"{provider_id}/{model.model_id}",
                    "policies": [
                        {"action": "provider.use", "resource": "*", "effect": "deny"},
                        {"action": "provider.use", "resource": provider_id, "effect": "allow"},
                    ],
                    "providers": {
                        provider_id: {
                            "package": "@opencode/ai/providers/openai-compatible",
                            "name": "Benchmark",
                            "env": ["BENCH_INFERENCE_KEY"],
                            "settings": {"baseURL": url},
                            "models": {
                                model.model_id: {
                                    "name": model.model_id,
                                    "capabilities": {"tools": True},
                                }
                            },
                        }
                    },
                }
            )
            if not key:
                env["BENCH_INFERENCE_KEY"] = "local"
            return Invocation(
                [
                    "opencode",
                    "run",
                    "--format",
                    "json",
                    "--model",
                    f"{provider_id}/{model.model_id}",
                    prompt,
                ],
                env,
            )
        raise ValueError(f"No launch implementation for {self.name}")


def codex_invocation(
    executable: str,
    staging: Path,
    home: str,
    env: dict[str, str],
    options: list[str],
    prompt: str,
) -> Invocation:
    (staging / "home" / "codex").mkdir(parents=True, exist_ok=True)
    return Invocation(
        [
            executable,
            "exec",
            "--json",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "workspace-write",
            *options,
            "-",
        ],
        {**env, "CODEX_HOME": f"{home}/codex"},
        prompt,
    )


class CodexStrataAdapter(Adapter):
    def validate_model(self, model: Model) -> None:
        self.strata_key(model)

    def strata_key(self, model: Model) -> str:
        if model.provider != "strata" or model.metadata.get("launcher") != self.name:
            raise ValueError("Select the model profile for codex-strata")
        key = model.credential()
        if not key:
            raise ValueError("Configure a Strata API key for codex-strata")
        return key

    def prepare(
        self,
        model: Model,
        backend: Backend,
        staging: Path,
        prompt: str,
        execution: dict,
    ) -> Invocation:
        if backend.kind != "local":
            raise ValueError("The codex-strata launcher requires the local backend")
        if execution.get("strict_local"):
            raise ValueError("Strict local-only enforcement is available for the direct API client")
        executable = shutil.which(self.executable or "codex-strata")
        if not executable:
            raise ValueError("Install codex-strata on PATH")
        home = backend.home(staging)
        env = {**clean_env(home), "STRATA_API_KEY": self.strata_key(model)}
        return codex_invocation(executable, staging, home, env, [], prompt)


def enforce_origin(url: str, permitted: list[str]) -> None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError("Strict mode requires a literal IP address") from exc
    private = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"]
    if not (ip.is_loopback or any(ip in ipaddress.ip_network(net) for net in private)):
        raise ValueError("Strict mode permits only loopback or private-network inference")
    if f"{parts.scheme}://{parts.netloc}" not in permitted:
        raise ValueError("Strict mode requires the exact origin in allowed_origins")


ADAPTERS = {
    "mock": Adapter("mock", None, None),
    "claude-code": Adapter("claude-code", "claude", "anthropic"),
    "pi": Adapter(
        "pi", "pi", "openai", frozenset({"context_window", "max_output_tokens", "temperature"})
    ),
    "codex": Adapter("codex", "codex", "responses"),
    "codex-strata": CodexStrataAdapter("codex-strata", "codex-strata", "responses"),
    "opencode": Adapter("opencode", "opencode", "openai"),
    "oh-my-pi": Adapter(
        "oh-my-pi", "omp", "openai", frozenset({"context_window", "max_output_tokens"})
    ),
    "api": Adapter(
        "api",
        None,
        "openai",
        frozenset({"temperature", "max_output_tokens", "seed", "reasoning_effort"}),
    ),
}


def registry() -> dict[str, Adapter]:
    adapters = dict(ADAPTERS)
    for entry in entry_points(group="ai_bench.adapters"):
        adapter = entry.load()()
        if not isinstance(adapter, Adapter) or adapter.name in adapters:
            raise ValueError(f"Invalid or duplicate adapter plugin {entry.name}")
        adapters[adapter.name] = adapter
    return adapters
