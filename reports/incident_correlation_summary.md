# Multi-Validator Incident Correlation Summary

Generated at: `2026-04-14T10:41:21+00:00`

- `data_gap`: 1
- `network_wide`: 1
- `node_local`: 1

## Incident Windows

- `data_gap_incident::2026-04-14T12:00:00Z`: attribution=`data_gap` validators=validator-a, validator-b reasons=DATA_GAP_WINDOW, MISSING_OBSERVATION_PRESENT, SNAPSHOT_COVERAGE_INSUFFICIENT
- `network_wide_incident::2026-04-14T11:00:00Z`: attribution=`network_wide` validators=validator-a, validator-b reasons=BENCHMARK_SIGNAL_PRESENT, MULTI_NODE_CONCURRENCY_DETECTED, NETWORK_WIDE_PATTERN_CONFIRMED, PEER_SIGNAL_PRESENT, SYNC_SIGNAL_PRESENT
- `node_local_incident::2026-04-14T10:00:00Z`: attribution=`node_local` validators=validator-a reasons=BENCHMARK_SIGNAL_PRESENT, NODE_LOCAL_PATTERN_CONFIRMED, PEER_SIGNAL_PRESENT, SINGLE_NODE_CONCENTRATION, SYNC_SIGNAL_PRESENT
