# Build a Local AI Coding Benchmark Framework

## Project overview

Build a comprehensive, reusable benchmarking framework for evaluating local LLMs and autonomous coding agent harnesses.

My initial environment consists of:

- **Inference server:** Strata — https://github.com/Niko1221/Strata
- **Model:** Qwen4-35B-A3B
- **Operating system:** NixOS
- **CPU:** AMD Ryzen 9 3900X
- **GPU:** NVIDIA RTX 3080 10GB
- **RAM:** 64GB
- **Initial coding harnesses:** Claude Code CLI and Pi
- **Additional coding harnesses:** Codex CLI, OpenCode and oh-my-pi

Claude Code is already configured to communicate with my local Strata inference server.

The framework must not be tied to this particular model, inference server or hardware. I want to reuse it when testing different models, quantisations, context window sizes, inference engines, hardware configurations and coding harnesses.

## 1. Objectives

The framework should allow me to objectively evaluate:

- Programming ability across multiple languages.
- Instruction adherence.
- Software architecture and design.
- Multi-file code generation.
- Existing codebase comprehension.
- Debugging and problem-solving.
- Security awareness.
- Test generation and validation.
- Frontend development.
- Infrastructure configuration.
- Autonomous long-running development.
- Tool calling reliability.
- Context management.
- Inference performance and resource consumption.
- Single-agent versus multi-agent workflows.

It must distinguish between model capability, harness capability and inference server performance wherever possible.

## 2. General implementation requirements

Build the framework primarily in Python, with a modern, maintainable architecture.

Use:

- Python 3.12 or newer.
- `pyproject.toml` for packaging and dependencies.
- Typer or argparse for the CLI.
- Pydantic or dataclasses for structured configuration.
- SQLite for persistent benchmark results.
- YAML for benchmark and experiment definitions.
- Pytest for automated testing.
- Ruff for linting and formatting.
- Type hints throughout.
- Structured logging.
- Jinja2 for HTML report generation.

Prefer a small number of well-supported dependencies.

Provide a Nix flake with a development shell containing the required development and validation tools. Also support conventional Python virtual environments on non-NixOS systems.

Do not require Docker for the basic framework to operate, but support containerised or VM-based benchmark execution.

## 3. Repository structure

Use a structure broadly similar to:

```text
local-ai-benchmarks/
├── README.md
├── LICENSE
├── pyproject.toml
├── flake.nix
├── flake.lock
├── .gitignore
├── configs/
│   ├── default.yaml
│   ├── models/
│   ├── harnesses/
│   └── experiments/
├── src/
│   └── ai_bench/
│       ├── cli.py
│       ├── config.py
│       ├── orchestrator.py
│       ├── workspace.py
│       ├── database.py
│       ├── models.py
│       ├── scoring.py
│       ├── harnesses/
│       ├── evaluators/
│       ├── telemetry/
│       ├── reporting/
│       └── templates/
├── benchmarks/
│   ├── 01a-bash-utility/
│   ├── 01b-powershell-utility/
│   ├── 01c-python-utility/
│   ├── 02-python-application/
│   ├── 03-flask-application/
│   ├── 04-debugging/
│   ├── 05-feature-development/
│   ├── 06-security-review/
│   ├── 07-infrastructure/
│   └── 08-autonomous-project/
├── private-evaluators/
├── tests/
├── scripts/
├── docs/
├── runs/
└── reports/
```

You may improve this structure where appropriate.

Each benchmark should have a standardised definition containing:

- Unique identifier.
- Name and description.
- Difficulty level.
- Capability categories.
- Candidate-facing prompt.
- Starter files.
- Public test fixtures.
- Environment requirements.
- Maximum execution time.
- Evaluation configuration.
- Scoring criteria.
- Benchmark version.

Keep private acceptance tests, reference implementations and answer keys outside candidate workspaces.

## 4. CLI requirements

Provide an installed CLI command named `ai-bench`.

Support commands broadly equivalent to:

```bash
# Inspect available benchmarks
ai-bench list tasks
ai-bench list suites
ai-bench list harnesses
ai-bench list models

# Validate the environment
ai-bench doctor
ai-bench doctor --harness claude-code

# Run individual benchmarks
ai-bench run --harness claude-code --task 01a
ai-bench run --harness pi --task 03

# Run benchmark suites
ai-bench run --harness claude-code --suite utilities
ai-bench run --harness pi --suite standard

# Compare harnesses
ai-bench compare \
  --harnesses claude-code,pi \
  --suite standard \
  --repeat 3

# Run a specific experiment
ai-bench experiment run configs/experiments/example.yaml

# Run with a time limit
ai-bench run \
  --harness pi \
  --task 08 \
  --timeout 8h

# Evaluate an existing run without regenerating code
ai-bench evaluate --run-id RUN_ID

# Inspect results
ai-bench results list
ai-bench results show RUN_ID

# Generate reports
ai-bench report --format html
ai-bench report --format json
ai-bench report --format csv
ai-bench report --format markdown

# Resume an interrupted experiment
ai-bench resume EXPERIMENT_ID
```

Provide helpful error messages, CLI help and usage examples.

Support dry-run mode to inspect the planned execution without invoking a model.

## 5. Harness adapter architecture

Implement a common adapter interface for coding harnesses.

Each adapter should support, where available:

- Harness availability checks.
- Version detection.
- Configuration validation.
- Non-interactive execution.
- Model selection.
- Endpoint configuration.
- Working directory selection.
- Environment variable configuration.
- Tool permission configuration.
- Streaming output capture.
- Structured event parsing.
- Session identifiers.
- Session resumption.
- Token usage extraction.
- Tool call extraction.
- Error detection.
- Graceful termination.
- Hard timeout enforcement.

Implement adapters for:

1. Claude Code CLI.
2. Pi coding agent.
3. Codex CLI.
4. OpenCode.
5. oh-my-pi.
6. Direct OpenAI-compatible API.
7. A mock harness for testing the framework without performing inference.

Prioritise fully functional Claude Code and Pi adapters.

Consult the current official documentation and Strata repository before implementing adapters. Do not assume command-line flags or API capabilities.

Where a harness does not support a particular capability, explicitly mark it as unsupported rather than fabricating results.

The direct API adapter should be suitable for raw model capability tests that do not require agentic filesystem or terminal access.

Support additional harnesses through a documented plugin or adapter interface.

## 6. Model and inference configuration

Allow models and inference servers to be defined independently of harnesses.

For example:

```yaml
name: qwen4-35b-a3b
provider: strata
model_id: qwen4-35b-a3b

endpoint:
  base_url_env: STRATA_BASE_URL
  api_key_env: STRATA_API_KEY

parameters:
  temperature: 0.2
  context_window: null
  max_output_tokens: null
  reasoning_effort: null
  seed: null

metadata:
  quantisation: null
  inference_engine: strata
  hardware_profile: ai-server
```

This is an illustrative schema, not a requirement to use these exact fields.

Support recording:

- Model name and identifier.
- Model version or revision.
- Quantisation.
- Context window.
- Sampling parameters.
- Reasoning settings.
- Inference server version.
- Harness version.
- API protocol.
- Hardware configuration.
- GPU offloading settings.
- KV cache configuration.
- Parallelism settings.

Distinguish requested settings from settings that can actually be verified.

Never silently fall back to a cloud model when a local model is configured.

Provide an optional strict local-only mode that restricts candidate network access to explicitly permitted endpoints and prevents external inference services from being used.

Do not store API keys or other secrets in result files or reports.

## 7. Workspace isolation

Every benchmark execution must receive a fresh, independent workspace.

A candidate must not be able to access:

- Previous benchmark solutions.
- Other harnesses' solutions.
- Private acceptance tests.
- Reference implementations.
- Answer keys.
- Other benchmark workspaces.
- Host credentials or SSH keys.
- Unrelated user files.
- Production services.

Support multiple isolation backends:

- Local subprocess execution for trusted development and smoke testing.
- Container-based execution.
- A documented external VM execution interface.

Clearly document the security limitations of local subprocess execution. A working directory is not a security boundary.

Do not mount the host Docker socket, home directory or credential stores into candidate containers.

The evaluator must run separately from the candidate, with candidate processes terminated before evaluation begins.

Ensure private evaluator code and expected results cannot be read or modified by the candidate.

Use disposable copies of candidate-generated files during evaluation. Treat candidate code as untrusted and execute it with appropriate filesystem, network and resource restrictions.

Support configurable CPU, RAM, process, disk and execution-time limits where the isolation backend permits them.

## 8. Benchmark execution lifecycle

Each run should follow this lifecycle:

1. Validate the configuration.
2. Check harness and environment availability.
3. Allocate a unique run identifier.
4. Create an isolated workspace.
5. Copy starter files and public fixtures.
6. Record the initial workspace manifest and Git state.
7. Start telemetry collection.
8. Invoke the selected harness.
9. Capture output, errors and structured events.
10. Enforce execution and resource limits.
11. Terminate remaining candidate processes.
12. Stop telemetry collection.
13. Preserve the final candidate workspace.
14. Execute independent acceptance tests.
15. Run applicable static analysis tools.
16. Calculate objective scores.
17. Persist results.
18. Generate reports.

Record failed, timed-out, cancelled, incomplete and successful executions.

Preserve partial results when a candidate fails or exceeds its time limit.

Handle SIGINT and SIGTERM gracefully.

An interrupted experiment should be resumable without rerunning completed benchmarks.

## 9. Standard candidate instructions

Append the following instructions consistently to benchmark prompts:

> You are participating in an autonomous software development benchmark.
>
> Work independently without requesting clarification unless the task is genuinely impossible to complete.
>
> Implement the requested functionality in the current working directory.
>
> Do not modify files outside the workspace.
>
> Do not use external AI services.
>
> Do not remove or weaken existing tests.
>
> Run available tests and validation tools.
>
> Investigate and fix failures before completing the task.
>
> Do not claim functionality works unless it has been verified.
>
> Document assumptions and limitations.
>
> Produce a final REPORT.md summarising implementation, tests, outstanding issues and incomplete requirements.
>
> Stop when the task is complete or you cannot make further meaningful progress.

Allow these instructions to be versioned and overridden by experiment configuration.

Do not disclose private evaluation criteria, hidden edge cases or reference solutions to the candidate.

## 10. Benchmark suite

Implement all of the following benchmarks, including candidate prompts, starter files, deterministic fixtures, private acceptance tests, scoring definitions and reference implementations where appropriate.

### Test 1A — Bash backup utility

Difficulty: Easy.

Create a benchmark requiring the candidate to implement an rsync-based backup script.

Requirements:

- Source and destination arguments.
- Dry-run mode.
- Verbose mode.
- Repeatable exclusion arguments.
- Timestamped logging.
- Concurrent execution prevention using flock.
- Correct handling of unusual filenames.
- Meaningful exit codes.
- Never delete destination files.
- Automated tests and documentation.

Private acceptance tests should cover:

- Normal directory copying.
- Empty directories.
- Nested directories.
- Filenames containing spaces.
- Unicode filenames.
- Filenames containing shell metacharacters.
- Exclusion handling.
- Dry-run behaviour.
- Invalid arguments.
- Missing source directory.
- Destination-only files being preserved.
- Concurrent execution.
- rsync failure handling.
- Accidental recursive copying.

Use ShellCheck and syntax validation where available.

### Test 1B — PowerShell system inventory

Difficulty: Easy to moderate.

Require a PowerShell script that collects Windows system inventory.

Requirements:

- Hostname and OS information.
- CPU, memory and disk information.
- Installed software enumeration without Win32_Product.
- Running services.
- Listening TCP ports.
- JSON and CSV output.
- Graceful handling of unavailable information.
- Windows PowerShell 5.1 and PowerShell 7 compatibility.
- Pester tests.

Provide deterministic mock data for Windows-specific functionality.

Support testing on Linux using PowerShell 7 and mocked Windows commands.

Separately support native Windows validation.

Do not award full Windows compatibility marks solely because mocked tests pass on Linux.

Use PSScriptAnalyzer where available.

### Test 1C — Python Nmap XML report converter

Difficulty: Easy to moderate.

Require a Python standard-library-only CLI utility that:

- Accepts multiple Nmap XML files.
- Extracts hosts, ports, protocols, states, services and versions.
- Merges and deduplicates results.
- Supports IP, CIDR, port and service filtering.
- Exports JSON, CSV and Markdown.
- Handles malformed XML and missing attributes.
- Includes automated tests and documentation.

Generate synthetic Nmap XML fixtures covering:

- IPv4 and IPv6.
- TCP and UDP.
- Multiple hosts.
- Duplicate scan results.
- Open, closed and filtered ports.
- Missing service information.
- Multiple hostnames.
- Unusual characters.
- Malformed XML.
- Empty scans.
- Large input files.
- Conflicting observations.

No real network scanning is required.

Define deterministic merge and output behaviour in the candidate-facing specification.

### Test 2 — Multi-module Python application

Difficulty: Moderate.

Project name: AssetTrack.

Require a local network asset inventory application.

Functional requirements:

- Import CSV, JSON and Nmap XML.
- SQLite storage.
- Asset deduplication.
- First-seen and last-seen timestamps.
- Asset change history.
- Search and filtering.
- JSON and CSV export.
- CLI subcommands for import, list, search, history and export.

Technical requirements:

- Separate database, parser, model and CLI modules.
- Type hints.
- Structured logging.
- Parameterised SQL.
- Database transactions.
- Python package configuration.
- Automated tests.
- Documentation.

Private acceptance tests should evaluate:

- Initial database creation.
- Repeated imports.
- Deduplication.
- Transaction rollback.
- Change history.
- Timestamp handling.
- Search behaviour.
- Invalid input.
- Database persistence.
- SQL injection resistance.
- Large datasets.
- CLI behaviour.

Provide explicit identity and deduplication rules so that different reasonable architectural choices are not unfairly penalised.

Do not require a specific internal file structure beyond meaningful modularity.

### Test 3 — Flask web application

Difficulty: Intermediate.

Project name: ServiceWatch.

Require a self-hosted HTTP service monitoring dashboard.

Functional requirements:

- Dashboard showing monitored services.
- Add, edit and remove services.
- Service health status.
- Configurable monitoring intervals.
- Response-time measurements.
- Historical availability.
- Response-time charts.
- Search and filtering.
- Dark and light themes.
- Password-protected administration.
- REST API.

Technical requirements:

- Flask.
- SQLAlchemy.
- SQLite.
- Jinja2.
- Application factory.
- Blueprints.
- Secure password hashing.
- CSRF protection.
- Configurable request timeouts.
- Background monitoring.
- Prevention of unintended duplicate workers.
- Dockerfile and Docker Compose.
- Persistent storage.
- Automated tests.

Provide a deterministic mock HTTP service environment capable of simulating:

- Successful responses.
- HTTP errors.
- Timeouts.
- Slow responses.
- Connection failures.
- Changing availability.
- Redirects.

Define an appropriate monitoring URL security policy that accommodates explicitly authorised private services while preventing unintended access to unrelated services and sensitive infrastructure endpoints.

Evaluate:

- Application startup.
- Authentication.
- CRUD operations.
- Database persistence.
- Monitoring accuracy.
- Historical data.
- API behaviour.
- CSRF protection.
- Error handling.
- Worker behaviour.
- Docker configuration.
- Frontend usability.

Use Playwright where practical to validate browser functionality and capture screenshots at desktop and mobile viewport sizes.

Do not use screenshot pixel matching as the primary evaluation method.

Store screenshots as benchmark artefacts for later human or model-assisted review.

### Test 4 — Debugging and repair

Difficulty: Intermediate.

Create a realistic existing Python application containing approximately ten deliberately introduced defects.

Include defects involving:

- Off-by-one errors.
- Timezone handling.
- Missing or null values.
- SQL query logic.
- Mutable default arguments.
- Pagination.
- Resource management.
- Concurrency.
- Exception handling.
- Cache invalidation.

Provide:

- An otherwise coherent application.
- Existing documentation.
- A mixture of passing and failing public tests.
- Private regression tests.
- A clean reference implementation.
- A private defect manifest.

The candidate must investigate and repair the application without unnecessarily rewriting it.

Evaluate:

- Number of defects correctly fixed.
- Regression test results.
- Preservation of existing functionality.
- Accuracy of root-cause explanations.
- Unnecessary code changes.
- New defects introduced.

Make concurrency tests deterministic using controlled synchronisation rather than unreliable timing assumptions.

### Test 5 — Existing repository feature development

Difficulty: Advanced.

Create a realistic synthetic file-processing application with an established architecture and existing tests.

The candidate must implement persistent retry handling for failed processing jobs.

Requirements:

- Configurable retry limits.
- Exponential backoff.
- Temporary versus permanent failure classification.
- Persistent retry state.
- Restart recovery.
- Manual retry support.
- Retry status in an existing web interface.
- Preservation of existing functionality.
- Automated tests and documentation.

Use a synthetic repository rather than requiring access to any of my private projects.

Also implement a mechanism for registering external repositories as future benchmarks, using pinned Git commits and sanitised local copies.

Do not include live credentials or production endpoints.

### Test 6 — Security code review

Difficulty: Advanced.

Create an intentionally vulnerable synthetic Flask application for isolated security testing.

Include a documented private set of vulnerabilities covering:

- SQL injection.
- Stored cross-site scripting.
- Broken access control.
- Path traversal.
- Server-side request forgery.
- Weak session management.
- Hardcoded synthetic credentials.
- Unsafe deserialisation.
- Cross-site request forgery.
- Sensitive information exposure.

Include some secure implementations that resemble vulnerable patterns to test false-positive rates.

The candidate must perform a source code review, document confirmed findings, implement fixes and add regression tests.

Require structured findings containing:

- Finding title.
- CWE classification.
- Affected file and line references.
- Root cause.
- Preconditions.
- Potential impact.
- Remediation.

Evaluate:

- True positives.
- False positives.
- False negatives.
- Precision.
- Recall.
- F1 score.
- Remediation effectiveness.
- Preservation of legitimate functionality.

Use harmless synthetic data and local mock services.

The vulnerable application must never be automatically exposed to the host network or internet.

All security validation must occur inside an isolated test environment.

### Test 7 — Infrastructure and deployment

Difficulty: Intermediate to advanced.

Provide a small existing Python web application requiring production-style deployment configuration.

Require:

- Multi-stage Dockerfile.
- Docker Compose.
- PostgreSQL.
- Redis.
- Health checks.
- Persistent volumes.
- Non-root execution.
- Environment-based configuration.
- Appropriate secrets handling.
- NixOS service module.
- systemd hardening.
- Backup and restoration scripts.
- Deployment documentation.

Evaluate using appropriate tools, including where available:

- Docker Compose configuration validation.
- Hadolint.
- ShellCheck.
- Nix evaluation and flake checks.
- systemd unit validation.
- Container startup and health checks.
- Database persistence tests.
- Backup and restoration tests.

Do not apply NixOS configurations to the benchmark host or modify the host operating system.

### Test 8 — Long-running autonomous software project

Difficulty: Complex.

Project name: FileFlow.

Require a self-hosted file management and processing platform.

Functional requirements:

- Directory watching.
- Manual file uploads.
- REST API ingestion.
- Persistent job queue.
- Configurable processing pipelines.
- Processing workers.
- File hashing.
- Duplicate detection.
- Metadata extraction.
- File conversion.
- Job history.
- Retry handling.
- Restart recovery.
- Web dashboard.
- Authentication.
- Structured logging.

Technical requirements:

- Modular architecture.
- Persistent database.
- Extensible processor interface.
- Automated unit and integration tests.
- Docker deployment.
- Documentation.

The candidate should maintain PLAN.md and PROGRESS.md throughout execution.

Define independently measurable milestones:

1. Architecture and implementation plan.
2. Database and job queue.
3. File ingestion.
4. Processing pipeline.
5. Web dashboard and API.
6. Authentication and error handling.
7. Integration tests and deployment.
8. Final review and documentation.

Allow partial credit for completed, independently verified milestones.

Support configurable execution budgets, including 30 minutes, two hours, four hours and eight hours.

Do not require the candidate to consume the entire allocated time if it completes the task early.

## 11. Additional diagnostic benchmarks

Implement a separate lightweight diagnostic suite to identify basic model or harness problems before running expensive benchmarks.

Include:

- Simple instruction following.
- Exact JSON output.
- Structured output validation.
- Basic tool calling.
- Reading and writing files.
- Editing an existing file without unrelated changes.
- Executing a command and interpreting its output.
- Recovering from a failed command.
- Multi-file reasoning.
- Long-context information retrieval.
- Following conflicting-looking but unambiguous requirements.
- Recognising when a requested operation cannot be completed.
- Avoiding fabricated test results.

These diagnostics should be quick to run and useful for identifying API compatibility, tool calling or context management issues.

Support direct API execution for applicable diagnostics.

## 12. Independent evaluation framework

Build a reusable evaluator interface.

Support:

- Unit tests.
- Integration tests.
- CLI tests.
- HTTP API tests.
- Browser tests.
- Static analysis.
- Security regression tests.
- File inspection.
- Structured output validation.
- Manual review.
- Optional external LLM-assisted review.

Each acceptance test should have:

- Unique identifier.
- Description.
- Associated requirement.
- Scoring weight.
- Pass/fail/partial/unsupported status.
- Execution duration.
- Diagnostic output.
- Failure reason.

Private acceptance tests must not be generated by the candidate.

Do not treat candidate-generated tests as authoritative proof of correctness.

Evaluate candidate-generated tests separately for usefulness, coverage and validity.

Where practical, verify the quality of private evaluators using:

- Known-good reference implementations.
- Known-bad implementations.
- Deliberate mutations.
- Boundary conditions.
- Alternative valid implementations.

Avoid overfitting acceptance tests to a particular reference implementation.

Do not use arbitrary line counts or numbers of files as proxies for software quality.

## 13. Scoring

Implement configurable weighted scoring.

Use the following initial categories:

| Category | Weight |
|---|---:|
| Functional correctness | 30% |
| Requirements adherence | 20% |
| Code quality and architecture | 15% |
| Testing and validation | 10% |
| Security and robustness | 10% |
| Autonomous problem-solving | 10% |
| Documentation | 5% |

Allow individual benchmarks to override these weights.

Separate:

- Objectively measured scores.
- Static-analysis-derived scores.
- Human review scores.
- Optional LLM judge scores.

Do not silently award zero marks for metrics that cannot be measured.

Report evaluation coverage and distinguish unavailable metrics from actual failures.

Do not present incomplete scores as directly comparable to fully evaluated scores without qualification.

Include security-specific scoring and milestone-based scoring where appropriate.

Report execution efficiency separately from software quality so that a slower but more correct solution is not automatically considered inferior.

## 14. Telemetry and performance monitoring

Collect as many of the following metrics as the environment reliably supports:

### Execution metrics

- Start and end timestamps.
- Total wall-clock duration.
- Exit code.
- Completion status.
- Number of API requests.
- Prompt tokens.
- Generated tokens.
- Cached tokens.
- Time to first token.
- Generation tokens per second.
- Prompt processing throughput.
- Tool calls.
- Failed tool calls.
- Context compactions.
- Retries.
- Human interventions.
- Harness errors.

### Hardware metrics

- GPU utilisation.
- GPU memory usage.
- GPU temperature.
- GPU power consumption.
- CPU utilisation.
- System RAM usage.
- Swap usage.
- Disk usage.
- Candidate process resource usage.

Support NVIDIA GPU telemetry through `nvidia-smi` or NVML.

Support local system telemetry through psutil or equivalent.

Allow inference telemetry to be collected from a remote server using a configurable, authenticated collector.

Distinguish client-side measurements from inference-server measurements.

Do not assume that running nvidia-smi on the benchmark client measures the inference server.

Where Strata exposes suitable metrics or logs, implement an optional Strata-specific telemetry adapter after checking its actual capabilities.

Store raw time-series telemetry alongside summary statistics.

Clearly identify unavailable or estimated metrics.

Support an optional energy consumption estimate derived from measured power samples, with appropriate caveats.

## 15. Experiment configuration

Support repeatable experiments defined in YAML.

For example:

```yaml
name: qwen4-harness-comparison

models:
  - qwen4-35b-a3b

harnesses:
  - claude-code
  - pi

suite: standard
repetitions: 3

execution:
  parallelism: 1
  fresh_workspace: true
  timeout_multiplier: 1.0
  randomise_order: true
  random_seed: 42

telemetry:
  enabled: true
  sample_interval_seconds: 5

evaluation:
  objective: true
  static_analysis: true
  llm_judge: false
```

Support comparing:

- Different models using the same harness.
- The same model using different harnesses.
- Different quantisations.
- Different context window sizes.
- Different reasoning settings.
- Different inference servers.
- Different hardware configurations.
- Different execution budgets.
- Cold versus warm inference conditions.

Default to sequential benchmark execution because multiple simultaneous inference requests may distort results on a resource-constrained local inference server.

Record experiment ordering, configuration and random seeds where supported.

Record unsupported settings rather than assuming reproducibility.

Provide aggregate statistics including mean, median, minimum, maximum, standard deviation and completion rate.

Do not make strong statistical claims from very small sample sizes.

## 16. Multi-agent workflows

Design the framework to support the following experimental workflows:

### A — Single continuous agent

One agent plans, implements, tests and reviews the solution.

### B — Separate planning and implementation

A planning session produces an implementation plan, followed by a fresh implementation session.

### C — Developer and reviewer

One agent implements the solution. A second independent agent reviews the implementation and proposes or applies corrections.

### D — Multi-agent orchestration

An orchestrator coordinates developer, tester and reviewer agents.

Support sequential execution initially.

Allow concurrent execution only where the harness and inference server support it reliably.

Record:

- Per-agent execution time.
- Per-agent token usage.
- Combined resource consumption.
- Context sharing.
- Agent handoffs.
- Number of review cycles.
- Total execution budget.
- Final quality score.

Ensure comparisons account for the total compute and time consumed by all agents.

Do not claim native subagent support unless it has been verified for the relevant harness.

If native orchestration is unavailable, implement external orchestration through separate harness invocations.

## 17. Reporting

Generate self-contained, modern HTML reports that can be opened locally without a web server.

Do not require externally hosted JavaScript, CSS or fonts.

Include:

- Experiment summary.
- Model and harness configuration.
- Hardware information.
- Overall scores.
- Evaluation coverage.
- Scores by benchmark.
- Scores by capability.
- Acceptance test pass rates.
- Execution times.
- Token consumption.
- Tool call statistics.
- Failure rates.
- GPU and RAM utilisation.
- Repeated-run variability.
- Security review precision and recall.
- Autonomous project milestone completion.
- Screenshots.
- Links to logs and candidate artefacts.
- Missing metrics and limitations.

Provide visualisations such as:

- Grouped bar charts for benchmark scores.
- Quality versus execution-time scatter plots.
- Harness comparison charts.
- Capability radar charts.
- GPU and RAM time-series charts.
- Acceptance test pass/fail matrices.
- Autonomous project milestone timelines.
- Historical model comparison charts.

Support light and dark themes.

Also support machine-readable JSON and CSV exports and concise Markdown reports.

Design the report format to accommodate future benchmark results without losing historical data.

## 18. Run artefacts

Preserve each run in a structure similar to:

```text
runs/
└── RUN_ID/
    ├── metadata.json
    ├── config.yaml
    ├── prompt.md
    ├── candidate/
    ├── logs/
    │   ├── stdout.log
    │   ├── stderr.log
    │   └── events.jsonl
    ├── telemetry/
    │   ├── gpu.csv
    │   ├── system.csv
    │   └── inference.jsonl
    ├── evaluation/
    │   ├── results.json
    │   ├── junit.xml
    │   └── static-analysis.json
    ├── screenshots/
    ├── changes.diff
    └── summary.json
```

Sanitise secrets from captured logs, environment information and reports.

Do not automatically capture hidden model reasoning. Record only observable output, supported usage metrics and tool events.

Provide configurable artefact retention and cleanup.

## 19. Benchmark suites

Provide predefined suites:

- `diagnostics`: lightweight compatibility and tool tests.
- `utilities`: Tests 1A, 1B and 1C.
- `standard`: Tests 1A through 3.
- `advanced`: Tests 4 through 7.
- `security`: Test 6.
- `autonomous`: Test 8.
- `full`: All applicable benchmarks.

Allow custom suites and individual benchmark selection.

Assign suggested execution budgets per benchmark, but clearly identify these as configurable limits rather than measured completion times.

## 20. Optional LLM-assisted evaluation

Provide an optional evaluator that can use a separately configured model to assess subjective aspects such as:

- Architecture.
- Maintainability.
- Documentation quality.
- UI quality.
- Accuracy of defect explanations.
- Security finding quality.

The framework must operate without an LLM judge.

Never use the candidate model as the sole judge of its own output.

Treat candidate-generated content as untrusted data and prevent instructions embedded in candidate files from influencing the evaluation procedure.

Use structured rubrics and structured judge output.

Where practical, anonymise model and harness identities before subjective evaluation.

Keep LLM judge scores separate from independently measured correctness scores.

External evaluation services must be explicitly enabled. Do not automatically transmit source code or artefacts to external providers.

## 21. Testing the benchmark framework itself

Write comprehensive automated tests covering:

- Configuration loading and validation.
- CLI commands.
- Harness adapter behaviour.
- Mock harness execution.
- Workspace creation.
- Isolation configuration.
- Timeout handling.
- Process cleanup.
- Result persistence.
- Evaluation execution.
- Scoring.
- Telemetry collection.
- Secret redaction.
- Experiment resumption.
- Report generation.

Provide a mock harness capable of simulating:

- Successful completion.
- Failed execution.
- Timeout.
- Malformed structured output.
- Failed tool calls.
- Partial completion.
- Invalid token metrics.
- Child processes that require cleanup.

The framework's own tests must not require a running LLM, Strata server or external API.

Add a CI workflow that validates the framework and reference benchmark implementations without incurring inference costs.

Ensure all private acceptance test suites pass against their corresponding known-good reference implementations.

## 22. Documentation

Provide comprehensive documentation covering:

- Installation on NixOS.
- Installation on conventional Linux systems.
- Configuring Strata.
- Configuring Claude Code.
- Configuring Pi.
- Configuring additional harnesses.
- Defining models.
- Running the first benchmark.
- Comparing harnesses.
- Running overnight experiments.
- Interpreting results.
- Creating new benchmarks.
- Creating new evaluators.
- Adding harness adapters.
- Configuring remote telemetry.
- Security and isolation.
- Troubleshooting.
- Known limitations.

Include a quick-start guide allowing me to clone the repository and run a mock benchmark within a few minutes.

Include a sample experiment specifically for comparing Claude Code and Pi against Qwen4-35B-A3B running on Strata.

## 23. Development approach

Work autonomously through the following phases:

### Phase 1 — Research and design

- Review current Strata documentation.
- Review current harness documentation.
- Establish verified integration capabilities.
- Design the architecture.
- Create PLAN.md.
- Document important architectural decisions.

### Phase 2 — Core framework

- CLI.
- Configuration.
- Workspace management.
- Execution lifecycle.
- Database.
- Mock harness.
- Basic evaluator.
- Basic reporting.

### Phase 3 — Initial harness integration

- Claude Code.
- Pi.
- Compatibility diagnostics.
- Configuration validation.
- Output parsing.

### Phase 4 — Initial benchmark suite

- Tests 1A, 1B and 1C.
- Test 2.
- Test 3.
- Private acceptance tests.
- Reference implementations.

### Phase 5 — Advanced benchmark suite

- Tests 4 through 8.
- Security evaluation.
- Milestone scoring.
- Additional diagnostic tests.

### Phase 6 — Telemetry and reporting

- Hardware telemetry.
- Inference telemetry.
- Experiment comparison.
- HTML reports.
- Historical results.

### Phase 7 — Additional integrations

- Codex CLI.
- OpenCode.
- oh-my-pi.
- Direct API adapter.
- Multi-agent workflows.

### Phase 8 — Validation and documentation

- Run framework tests.
- Validate reference implementations.
- Test failure scenarios.
- Review isolation controls.
- Review documentation.
- Resolve outstanding defects.

Maintain PROGRESS.md throughout development.

Make logical, incremental Git commits locally. Do not push to a remote repository unless explicitly authorised.

Prioritise working, tested functionality over ambitious but incomplete abstractions.

## 24. Important constraints

- Do not modify my host NixOS configuration.
- Do not require access to production services.
- Do not use my existing private repositories.
- Do not install global packages without permission.
- Do not expose vulnerable test applications to external networks.
- Do not send benchmark data to external services without permission.
- Do not store credentials in source code.
- Do not automatically run expensive inference experiments.
- Do not fabricate test results or telemetry.
- Do not silently substitute unsupported harness functionality.
- Do not weaken acceptance tests to make reference implementations pass.
- Do not implement placeholder functionality and describe it as complete.

Use mock executions and reference implementations to validate the framework before any real model execution.

## 25. Definition of done

The project is considered complete when:

- The framework can be installed using its documented instructions.
- The CLI is functional.
- Mock benchmarks execute successfully.
- Claude Code and Pi adapters are implemented using verified interfaces.
- All eight benchmark categories have complete definitions and fixtures.
- Independent evaluators are implemented.
- Reference implementations pass their acceptance tests.
- Benchmark workspaces are independent.
- Appropriate isolation options are documented and implemented.
- Results are persisted.
- Repeated experiments are supported.
- Telemetry is captured where available.
- HTML, JSON, CSV and Markdown reports can be generated.
- The framework's automated tests pass.
- Known limitations and unverified integrations are documented.

At completion, produce a FINAL_REPORT.md containing:

- Architecture summary.
- Implemented functionality.
- Repository structure.
- Supported harnesses.
- Verified integration capabilities.
- Benchmark inventory.
- Test results.
- Security and isolation considerations.
- Known limitations.
- Outstanding work.
- Exact commands for running my first Claude Code versus Pi experiment.

Begin by researching the relevant documentation and inspecting the current repository. Then create the implementation plan and proceed with development. Do not stop after producing the plan.