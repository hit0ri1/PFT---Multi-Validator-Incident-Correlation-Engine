# PFT - Multi-Validator Incident Correlation Engine

Compact public Python toolkit that ingests time-ordered validator health, sync, peer, and benchmark snapshots from multiple nodes, clusters incident windows, and attributes each window as `node_local`, `network_wide`, or `data_gap` with explicit reason codes.

The toolkit stays fully off-node and replay-driven. It extends prior validator drift and incident replay work into a cross-node correlation layer while remaining compatible with public evidence patterns such as replayable JSON reports and append-only JSONL logs.

## Install

```bash
python -m pip install -e .
```

For source execution without installation:

```bash
set PYTHONPATH=src
```

## JSON Contracts

Schemas:

- `schemas/multi_node_snapshot_bundle.schema.json`
- `schemas/incident_report.schema.json`

### Input contract

Each replay fixture includes:

- `scenario_id`
- time-ordered `snapshots`
- for each validator:
  - `validator_id`
  - `data_status`
  - `health.status`
  - `sync.is_synced`
  - `sync.ledger_lag_seconds`
  - `peers.connected`
  - `benchmark.score`

### Output contract

Each incident report JSON includes:

- `scenario_id`
- `window_count`
- `incident_windows`
- `window_kind_histogram`

Each incident window includes:

- `window_id`
- `started_at`
- `ended_at`
- `attribution`
- `reason_codes`
- `affected_validator_ids`
- `gap_validator_ids`
- `observation_count`
- `summary`

Each evidence log line in JSONL includes:

- `run_id`
- `scenario_id`
- `observed_at`
- `window_kind`
- `active_validator_ids`
- `gap_validator_ids`
- `reason_codes`

## Reason-Code Taxonomy

Core attribution types:

- `node_local`
- `network_wide`
- `data_gap`

Representative emitted reason codes:

- `NODE_LOCAL_PATTERN_CONFIRMED`
- `NETWORK_WIDE_PATTERN_CONFIRMED`
- `DATA_GAP_WINDOW`
- `SNAPSHOT_COVERAGE_INSUFFICIENT`
- `MULTI_NODE_CONCURRENCY_DETECTED`
- `SINGLE_NODE_CONCENTRATION`
- `SYNC_SIGNAL_PRESENT`
- `PEER_SIGNAL_PRESENT`
- `BENCHMARK_SIGNAL_PRESENT`
- `MISSING_OBSERVATION_PRESENT`

Underlying snapshot signal reasons:

- `HEALTH_STATUS_DEGRADED`
- `SYNC_NOT_READY`
- `SYNC_LAG_ELEVATED`
- `PEER_COUNT_EROSION`
- `PEER_COUNT_CRITICAL`
- `BENCHMARK_SCORE_DRIFT`
- `BENCHMARK_SCORE_COLLAPSE`
- `SNAPSHOT_DATA_MISSING`

## Clustering Rules

The engine walks snapshots in time order and opens or extends a window when at least one validator is degraded or missing.

Attribution rules:

- `data_gap` when missing snapshots affect at least half of observed validators in the timestamp
- `network_wide` when degraded conditions affect a majority-style subset across validators
- `node_local` otherwise, when degradation is concentrated on one node or a minority of nodes

Merge rule:

- adjacent observations merge into the same window only when they keep the same attribution and share at least one affected validator or gap validator

## CLI Usage

Correlate one replay fixture:

```bash
python -m pft_multi_validator_incident_correlation.cli correlate ^
  fixtures/replay/node_local_incident.json ^
  outputs/manual_incident_report.json ^
  outputs/incident_evidence_log.jsonl ^
  --run-id manual-001
```

Run the committed demo corpus:

```bash
python -m pft_multi_validator_incident_correlation.cli run-demo ^
  fixtures/replay ^
  outputs ^
  outputs/incident_evidence_log.jsonl ^
  reports/incident_correlation_summary.md ^
  --run-ids demo-001 demo-002
```

## Replay Method

Each replay fixture is a compact multi-node time series. The CLI replays it deterministically, emits one incident report JSON per scenario, and appends one evidence-log line per correlated observation. Running the same fixtures repeatedly preserves prior JSONL lines and appends new run IDs for auditability.

## Connection To Existing Public Validator Evidence

This toolkit keeps the same public-artifact posture as the earlier validator drift and incident replay tools:

- replay-first JSON fixtures
- append-only JSONL evidence
- explicit reason codes
- compact incident-report JSON suitable for downstream audit or triage layers

## Demo Coverage

Committed replay fixtures cover:

- one `node_local` incident: `node_local_incident.json`
- one `network_wide` incident: `network_wide_incident.json`
- one `data_gap` case: `data_gap_incident.json`

Committed outputs include:

- replayable incident report JSON files in `outputs/`
- append-only evidence logs in `outputs/incident_evidence_log.jsonl`
- summary JSON and Markdown report for the latest run
