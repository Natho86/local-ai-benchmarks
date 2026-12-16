# Authoring and adding adapters

## Tasks and evaluation

Create `benchmarks/ID-slug/task.yaml`, `prompt.md` and `starter/`. Add an ID and version,
difficulty, capability labels, timeout, requirements and optional scoring overrides. Add the
ID to the relevant predefined suites. Use `direct: true` for a text-only prompt when raw
inference applies. Version the instructions and task when changing observable requirements.

Create `private-evaluators/ID/checks.yaml` and a known-good `reference/`, with
`answer.txt` for a text diagnostic. A check declares its ID, description, category,
source and weight. By default each check has the functional category, objective source
and a weight of one. Specify one or more of these assertions:

- `answer` for exact text, expected JSON, required substrings or excluded substrings.
- `files` with relative paths and text, JSON, existence or absence assertions.
- `steps` containing argv lists, expected exit codes, bounded deadlines and stdout or
  stderr assertions. Use `inputs` to provide deterministic inputs to the probe. The
  executable and inputs may be observable in the probe environment. Keep expected
  values and grading logic in the controller. A trusted scripted probe can use a named
  `script` and request PNG capture through `screenshots`.
- `findings` for defensive-review precision, recall and F1 against a private file,
  line and CWE manifest. Use a manual rubric to assess the finding explanations.
- `source: manual` to record a rubric item that requires a human judgment.

Mark optional host binaries in `requires`. A tool that uses a defined skip status of 125
can declare `supports_skip: true`. Check categories support optional per-task weights.
`partial: true` allows fractional credit for an assertion group. Use separate checks for independently
measurable milestones. Run `ai-bench validate-references --task ID` and test a known failure.

## Model and harness definitions

A model includes its display name, endpoint model ID, provider, environment variable names,
requested parameters and operator-supplied metadata. Record quantisation, server revision,
offload, context, cache and hardware metadata as distinct model definitions when comparing
conditions. Use a protocol-specific URL key or `base_url_env`. Keep secrets in the
referenced environment values. The runner identifies configured and observed settings,
allowing unavailable parameters to stay visible.

| Adapter | Invocation | Protocol |
| --- | --- | --- |
| Claude Code | `claude -p --output-format stream-json` | Anthropic Messages |
| Pi | `pi --mode json` with a per-run `models.json` | Chat Completions |
| Codex | `codex exec --json` with an explicit model provider | Responses |
| Codex on Strata | `codex-strata exec --json` using the host launcher’s model and provider settings | Responses |
| OpenCode | `opencode run --format json` with custom provider settings | Chat Completions |
| oh-my-pi | `omp --mode json` with a per-run `models.yml` | Chat Completions |
| Direct API | Standard-library HTTP client | Chat Completions |
| Mock | Deterministic local worker | None |

Use the current upstream CLI generation for each adapter. Keep the provider endpoint and
model explicit. Claude Code gets per-run gateway variables and an empty user configuration.
Pi and oh-my-pi receive local-only model declarations. Doctor checks the installed version
and endpoint settings without inference. These adapters normalize observable JSON events.
The runner intentionally keeps session transcripts ephemeral and records session IDs and
known usage fields where exposed.

To add a plugin, subclass `ai_bench.harnesses.Adapter` and register a zero-argument
factory in the `ai_bench.adapters` Python entry-point group. Override `prepare` to return
an argument vector, sanitized environment and optional stdin. Emit normalized
`session`, `text`, `tool`, `usage`, `result` and `error` JSON events. Tools should
be identified by name, with no auth payloads or hidden reasoning. Harness-specific event
data can also be normalized in the adapter's event stream before forwarding.

Official interfaces: [Claude Code CLI](https://code.claude.com/docs/en/cli-reference),
[Claude gateway](https://code.claude.com/docs/en/llm-gateway),
[Pi CLI](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/cli.md),
[Pi JSON events](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/json.md),
[Codex CLI](https://learn.chatgpt.com/docs/non-interactive-mode),
[OpenCode providers](https://opencode.ai/docs/providers/),
[oh-my-pi headless mode](https://omp.sh/docs/headless).
