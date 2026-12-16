# Local AI Benchmarks

Run coding agents and direct model diagnostics against versioned tasks, grade saved workspaces independently, and compare quality, evaluation coverage and execution cost.

## First mock run

On Linux with Python 3.12 or newer:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
ai-bench run --harness mock --task d01
ai-bench report --format html
```

On NixOS, enter `nix develop` from the checkout and run the two `ai-bench` commands. The shell includes PowerShell for the inventory benchmark. Open `reports/benchmark.html` in a browser. The mock requires no inference, credentials or Docker.

Run commands from the checkout, or pass `--root /path/to/local-ai-benchmarks`. The checkout contains the task catalog and reference tests. The CLI defaults to `.ai-bench/` for SQLite and run artifacts. Use `--state` to select a separate results directory.

## Find and run tasks

```sh
ai-bench list tasks
ai-bench list suites
ai-bench list models
ai-bench doctor
ai-bench compare --harnesses claude-code,pi --suite standard --repeat 3 --dry-run
ai-bench experiment run configs/experiments/example.yaml --dry-run
ai-bench results list
ai-bench results show RUN_ID
ai-bench evaluate --run-id RUN_ID
ai-bench resume EXPERIMENT_ID
ai-bench report --format json --experiment EXPERIMENT_ID
```

The suites cover diagnostics, utilities, standard, advanced, security, autonomous and full. For the long project, choose an explicit generation budget such as `--timeout 30m`, `2h`, `4h` or `8h`. Runs stop when the harness exits.

## Claude Code and Pi on Strata

Install both harnesses on the client. Use the Strata address, key and model listed by your server. In the starter model config, `STRATA_ANTHROPIC_URL` is the server origin and `STRATA_OPENAI_URL` is the same address with `/v1` appended. Update the requested model ID in `configs/models/strata.yaml` to the ID shown by your server. Optional Pi context and output limits belong in the same file. [Strata connection guide](https://github.com/Niko1221/Strata/blob/main/docs/TERMINAL_LAUNCH.md#connect-your-apps-strata-connect)

```bash
export STRATA_ANTHROPIC_URL=http://127.0.0.1:8080
export STRATA_OPENAI_URL="$STRATA_ANTHROPIC_URL/v1"
printf 'Strata API key: '; read -rs STRATA_API_KEY; export STRATA_API_KEY
printf '\n'
ai-bench doctor --harness claude-code
ai-bench doctor --harness pi
ai-bench experiment run configs/experiments/example.yaml --dry-run
```

The example uses trusted local generation and three sequential repeats. For a short comparison with independent Bash checks, build the offline evaluator image first:

```sh
docker build -t ai-bench-evaluator -f scripts/evaluator.Dockerfile scripts
ai-bench compare --harnesses claude-code,pi --task 01a --repeat 1 \
  --trusted-local --evaluation-image ai-bench-evaluator
ai-bench report --format html
```

For the full sample, run `ai-bench experiment run configs/experiments/example.yaml` after building the image. Include PowerShell in your evaluation image to measure the mocked inventory checks. See [execution and isolation](docs/isolation.md) for the trust assumptions of the sample and for isolated generation.

The Strata profiles also accept a key in `strata/api-key` under your user configuration
directory. Store host-specific endpoint exports in an ignored file such as
`.ai-bench/strata.env` and source it before a comparison. A comparison checks
launcher, endpoint configuration and local candidate tool prerequisites before starting runs.

## Running the local Codex–Strata launcher

Use the `codex-strata` harness for the launcher on this machine. The launcher supplies the
Strata endpoint, model ID, context window and reasoning effort. The benchmark uses a
temporary Codex home and resolves the key from `STRATA_API_KEY` or from `strata/api-key`
under your user configuration directory. Keep the model profile in
`configs/models/codex-strata.yaml` aligned with any launcher changes.

```sh
ai-bench doctor --harness codex-strata
ai-bench run --harness codex-strata --task 01a --trusted-local --dry-run
ai-bench run --harness codex-strata --task 01a --trusted-local --evaluation-image ai-bench-evaluator
```

## Validation

```sh
ruff check .
ruff format --check .
pytest -q
ai-bench validate-references
```

Use PowerShell 7, ShellCheck and Hadolint on the validation PATH to cover optional checks. For browser checks, install the `browser` extra and provision Chromium using Playwright. The Windows inventory probe also has a native script in `scripts/validate-windows.ps1`.

[Experiments, metrics and reports](docs/experiments.md) · [Adapters and task authoring](docs/authoring.md) · [Execution and isolation](docs/isolation.md) · [Validation status](FINAL_REPORT.md)
