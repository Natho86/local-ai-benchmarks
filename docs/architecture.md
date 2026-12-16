# Architecture

The catalog loads versioned, filesystem-backed data. The orchestrator snapshots the plan in SQLite before generating a run. Harness adapters build explicit launch descriptions and normalize observable events. Candidate execution and acceptance probes use separate execution environments. The scorer keeps missing checks visible and reports coverage alongside quality. Reports read persisted run summaries.

The private evaluation controller owns assertions and expected values. Container probes receive only the public probe protocol and generated inputs. Candidate source is never imported by the controller. Local subprocesses are for trusted candidates and reference validation. Strict direct inference uses a single operator-approved private IP origin, without proxies or redirects.
