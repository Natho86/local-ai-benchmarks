# Implementation and validation report

The repository now contains a runnable local benchmark framework, ten benchmark tasks
across the eight numbered categories, thirteen lightweight diagnostics and reference
implementations with separately stored acceptance definitions. The repository uses the MIT
license. The security task is a defensive review of a synthetic access-policy module.

## Architecture

The CLI builds a versioned experiment matrix, records job order and model configuration
in SQLite, and starts each attempt in a fresh workspace. A harness adapter configures the
model and launch protocol. The runner captures observable output and usage, applies
deadlines and cleans up candidate processes. Independent evaluation runs in a disposable
copy, with expected results held by the controller. Weighted scores, evaluation coverage
and execution measurements feed HTML, JSON, CSV and Markdown reports.

| Location | Purpose |
| --- | --- |
| `src/ai_bench/` | CLI, execution, storage, adapters, evaluation, telemetry and reporting |
| `configs/` | Default catalog, independent model definitions and Strata experiment |
| `benchmarks/` | Candidate-facing prompts, starter files and public fixtures |
| `private-evaluators/` | Private assertions, input fixtures and reference solutions |
| `tests/`, `scripts/`, `.github/workflows/` | Framework and reference validation |
| `.ai-bench/`, `reports/` | Local SQLite data and report output |

## Harnesses and verified interfaces

| Harness | Implemented integration | Verified here |
| --- | --- | --- |
| Claude Code | Headless stream JSON and explicit Anthropic gateway | Installed CLI 2.1.332 completed the exact-text diagnostic against Strata |
| Pi | JSON mode and per-run OpenAI-compatible model declarations | Installed CLI 1.6.1 completed the exact-text diagnostic against Strata |
| Codex | JSON events with a custom Responses provider | Installed CLI 0.172.0 flags and version |
| Codex on Strata | Host `codex-strata` launcher with an isolated Codex home | Installed launcher completed the exact-text diagnostic against Strata, with fixture-tested credential redaction |
| OpenCode | JSON run mode with an explicit compatible provider | Installed CLI 2.4.1 completed the exact-text diagnostic against Strata |
| oh-my-pi | JSON mode and per-run provider configuration | Installed CLI 19.7.0 completed the exact-text diagnostic against Strata |
| Direct API | Text diagnostics through OpenAI-compatible Chat Completions | Synthetic streaming response, usage extraction, redirect and origin policy |
| Mock | Local fixture harness, including failure and process cleanup modes | End-to-end executions and persisted results |

The Strata profile uses the documented Anthropic and OpenAI base URLs. The optional
Strata telemetry collector reads the numeric `/metrics` response. Live diagnostics
verify basic launcher connectivity and text responses. Full utility execution, native agent session
continuation and real remote telemetry remain unverified. [Strata engine and server reference](https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md)

## Benchmark inventory

| Task | Benchmark |
| --- | --- |
| 01a | Bash and rsync backup utility |
| 01b | PowerShell Windows system inventory |
| 01c | Python conversion of synthetic Nmap XML |
| 02 | AssetTrack, a persistent Python asset inventory |
| 03 | ServiceWatch, a Flask monitoring dashboard |
| 04 | DispatchLedger defect investigation and repair |
| 05 | BatchDesk persistent retry feature |
| 06 | Defensive source review and synthetic policy fixes |
| 07 | ParcelCounter deployment and recovery |
| 08 | FileFlow autonomous file processing project |
| d01–d13 | Instruction following, structured outputs, files, tools, failure handling, context retrieval and result honesty |

## Validation

- All 27 framework tests passed under Python 3.12 in the pinned Nix shell and Python 3.14 in a virtual environment. Ruff lint and format checks passed.
- The 23 reference tasks produced 72 passing checks and zero failures. Six checks were unsupported in this environment. They were native Windows validation, PSScriptAnalyzer and four manual rubric items. Linux PowerShell fixture checks passed.
- The ServiceWatch Playwright probe passed at desktop and mobile widths. The probe routes requests through Flask’s in-process test client.
- A real network-disabled Docker container passed the evaluator isolation smoke test. The documented evaluator image passed all eight Bash reference checks. The trusted ParcelCounter project passed network-isolated Compose startup, health, PostgreSQL persistence, backup and restoration.
- The Nix flake evaluated on both declared Linux architectures. The x86-64 development shell ran the mock end to end. HTML, JSON, CSV and Markdown generation passed the framework tests.
- The Strata sample expanded to 30 planned runs. CI configuration is present, including a native Windows inventory job. The hosted CI workflow remains unverified.
- All five configured local launchers passed the exact-text diagnostic against Strata. The 45-run utilities matrix passed preflight with PowerShell available in the Nix shell.

## Isolation and remaining work

- Trusted local execution shares the user's host permissions. Isolated backend setup is recommended for unknown candidates. Docker evaluation uses no network, and the external VM interface depends on the operator's launcher.
- Strict egress enforcement applies to the direct API adapter. Agent egress is controlled by the external Docker network or VM configuration. The Docker workspace inherits host storage limits.
- Reference checks execute behavior for the covered requirements. Wider usability review, native Windows assessment, evaluator coverage for every advanced subrequirement, live adapter differences, remote telemetry, and a real Claude Code–Pi comparison remain outstanding. Deployment automation that runs a candidate's generated infrastructure requires a separately provisioned VM or dedicated test environment.
- Telemetry varies by harness and host. Reports show observed usage, client resource samples and coverage. Local process samples represent the process tree visible at each interval. Container-wide resource accounting and native concurrent subagents are outside the verified capabilities. Workflows use sequential fresh sessions and workspace handoffs.
- Acceptance scoring and report rendering operate locally. LLM review requires a separate model and explicit transmission settings for external services. Subjective scores stay independent of objective correctness.

## First Claude Code versus Pi comparison

From the checkout, enter `nix develop` or activate a local environment with
`python -m pip install -e '.[dev]'`. Use the model ID from your Strata server
in `configs/models/strata.yaml`. Adjust the origin if Strata runs on another machine.

```bash
export STRATA_ANTHROPIC_URL=http://127.0.0.1:8080
export STRATA_OPENAI_URL="$STRATA_ANTHROPIC_URL/v1"
printf 'Strata API key: '; read -rs STRATA_API_KEY; export STRATA_API_KEY
printf '\n'
ai-bench doctor --harness claude-code
ai-bench doctor --harness pi
docker build -t ai-bench-evaluator -f scripts/evaluator.Dockerfile scripts
ai-bench compare --harnesses claude-code,pi --task 01a --repeat 1 \
  --trusted-local --evaluation-image ai-bench-evaluator
ai-bench report --format html
```

Review the complete matrix before committing to its inference budget.

```bash
ai-bench experiment run configs/experiments/example.yaml --dry-run
ai-bench experiment run configs/experiments/example.yaml
```

The sample runs with trusted local candidate generation and Docker evaluation.
The provided evaluation image covers the Bash and Python tools. Add PowerShell 7
to the candidate environment and evaluator image for mocked Windows inventory measurement.
