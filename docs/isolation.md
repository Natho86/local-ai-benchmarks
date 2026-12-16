# Execution and isolation

**Local subprocess execution trusts the candidate as your operating-system user.** A fresh
working directory, isolated HOME and a clean environment substantially change the active
configuration. The process retains the ability to read accessible host files and use the network.
Process-group cleanup handles ordinary descendants. Processes that deliberately detach may survive.
Use `--trusted-local` for candidate generation only in trusted experiments.
Command-based checks of generated code require `--evaluation-image` or separate, explicit
`--trusted-evaluation`. Presence, text, and structured-output checks can run without executing code.

The Docker backend runs preinstalled images as the caller's numeric non-root UID and GID.
It disables published ports, drops capabilities, uses a read-only root, and mounts a fresh
staging directory with a bounded temporary filesystem. Candidate containers receive only the
selected inference key and allowlisted runtime environment variables. Use a scoped gateway key
because candidate tools share the sandbox with the harness. Candidate and evaluator containers
never mount the host Docker socket, home directory, repo or private check definitions.
The evaluator gets a disposable copy of candidate files and the individual probe inputs.
Expected results stay with the controller. CPU, memory and PID limits are configurable with
`cpus`, `memory` and `pids_limit`. The workspace bind mount inherits host disk limits.
Place the runner's temporary directory on a quota-backed filesystem if disk isolation is needed.

Candidate containers default to `--network none`. Configure `execution.docker_network`
only for a dedicated lab network whose external egress and routes you control. Evaluation
containers always use no network. Use a dedicated daemon and image. Container images supplying
agent executables must also provide whatever public dependencies the task expects.
Security review generation requires an isolated backend.

## Strict direct inference

The API adapter accepts an explicit local IP origin, uses no system proxy and rejects redirects.

```sh
ai-bench run --harness api --task d02 --strict-local \
  --allow-origin http://127.0.0.1:8080
```

Strict mode currently applies to direct API inference. Running an agent with comparable egress
enforcement requires a firewall-managed candidate environment. Agent invocation with
`strict_local: true` stops before inference.

## External VM launcher

Set `execution.backend: vm` and supply `execution.vm_launcher` as an argument vector for a
trusted launcher. Use `evaluation.backend: vm` and `evaluation.vm_evaluator` for independent probes.
The runner appends the absolute staging path followed by the command arguments. The launcher
receives stdin and approved environment values. The workspace and home in the guest are
`/bench/work` and `/bench/home`. Stream the guest's stdout and stderr and return its exit status.
The launcher must tear down the guest and its descendants even on cancellation, copy generated
regular files back and enforce appropriate credential, network and resource policy. Evaluation
guests must have no network. The controller cannot verify an external launcher's isolation.
