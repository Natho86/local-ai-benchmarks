# Experiments and interpretation

The YAML in `configs/experiments/example.yaml` defines a Cartesian matrix of task, harness,
model and repetition. Use `tasks: [d01, d02]` for individual selection or use a named suite.
Add custom suites to `configs/default.yaml`. A seeded random order can control sequencing
effects, and sequential execution is enforced for a single state directory. Choose a different
state directory only if the experiments should run independently.

Set `execution.workflow` to `single`, `plan`, `review` or `team`. Each role uses a fresh
harness invocation and home directory, sharing candidate workspace files through documented
handoffs. Reports include duration and available token metrics per role. All roles share the
configured generation budget. Use `conditions` in experiments to label cold or warm state,
parallelism or cache configuration controlled by the operator. The runner does not reset the
inference server. Set a timeout multiplier or a per-run limit in `execution`.

Ctrl-C and SIGTERM preserve cancelled attempts and the planned order. Use the experiment ID
to resume the queue. Finished attempts, including timeouts and build failures, remain historical.
Interrupted jobs get a new workspace. Task or evaluator changes require a new experiment.
For overnight execution, redirect output to a file in a local terminal multiplexer or supervised
job and record the printed experiment ID. Inspect the filtered report before comparing scores.

## Metrics

Objective, static and judge checks are scored independently. Coverage measures the share of
the configured category weight that had usable evidence. A check can pass, fail, receive partial
credit or remain unsupported. Missing evidence reduces coverage. Grouped statistics include
means, medians, ranges, sample standard deviation and completion rates. Compare matching task
versions and evaluated checks. Interpret small groups as measurements of those attempts.

Client samples are stored as CSV using psutil and, where available, nvidia-smi. Inference samples
are a separate JSON Lines stream. To capture server-side metrics, configure authenticated
collection by environment reference:

```yaml
telemetry:
  enabled: true
  sample_interval_seconds: 5
  estimate_energy: true
  remote:
    adapter: strata
    url_env: STRATA_METRICS_URL
    token_env: STRATA_API_KEY
```

Set `STRATA_METRICS_URL` to the Strata server's `/metrics` URL. The Strata collector
reads documented numeric fields only. A generic collector accepts an explicitly configured
`fields` allowlist from a JSON mapping. Strata's request monitor can include prompts and
reasoning and is outside the collector interface. Energy estimates integrate client GPU power
samples and cover only the sampled intervals. [Strata metrics documentation](https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md#using-it)

## Artifact retention and subjective review

Review `ai-bench prune --older-than 720h` before appending `--apply`. This removes eligible
artifact directories and keeps their SQLite summaries. Log and snapshot caps protect the
result store. Artifacts can still carry sensitive content copied or written by candidate tools.
Review them before sharing.

Use `ai-bench judge --run-id RUN_ID --model REVIEW_MODEL --file REPORT.md --allow-origin ORIGIN`
to send only named text files and the task to a separately configured local judge.
An external endpoint requires `--allow-external`. The judge has no tools and must return the
configured rubric keys. Judge results stay separate from objective correctness. A model may
misinterpret adversarial instructions embedded in content, so the independent acceptance
controller owns all decisive checks.

Human reviews can be recorded with `ai-bench review --run-id RUN_ID --scores rubric.yaml`.
Map each declared manual check ID to its `fraction` from 0 to 1 and a `reason` string. For
example, use the `explanations` check on task 04 to record a human review of root-cause accuracy.

Local candidates also get sampled process-tree RSS and visible CPU times. The sum of
process RSS values can count shared pages more than once. Short-lived child processes can
exit between samples. Per-agent observations and totals include the number of reporting
agents so partial usage remains apparent.
