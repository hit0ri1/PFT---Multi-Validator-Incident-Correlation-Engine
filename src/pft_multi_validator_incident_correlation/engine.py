from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__

SCHEMA_FAMILY = "pft.multi_validator_incident_correlation"
SCHEMA_VERSION = "1.0"
TOOLKIT_NAME = "pft-multi-validator-incident-correlation-engine"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, payload: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_text(path: str | Path, content: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def append_jsonl(path: str | Path, records: list[dict[str, Any]]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path)
    if not target.exists():
        return []
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]


def _severity_and_reasons(snapshot: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if snapshot.get("health", {}).get("status") in {"degraded", "critical"}:
        reasons.append("HEALTH_STATUS_DEGRADED")
    if not snapshot.get("sync", {}).get("is_synced", True):
        reasons.append("SYNC_NOT_READY")
    elif float(snapshot.get("sync", {}).get("ledger_lag_seconds", 0.0)) >= 20.0:
        reasons.append("SYNC_LAG_ELEVATED")
    if float(snapshot.get("peers", {}).get("connected", 0.0)) <= 3.0:
        reasons.append("PEER_COUNT_CRITICAL")
    elif float(snapshot.get("peers", {}).get("connected", 0.0)) <= 6.0:
        reasons.append("PEER_COUNT_EROSION")
    if float(snapshot.get("benchmark", {}).get("score", 1.0)) <= 0.55:
        reasons.append("BENCHMARK_SCORE_COLLAPSE")
    elif float(snapshot.get("benchmark", {}).get("score", 1.0)) <= 0.75:
        reasons.append("BENCHMARK_SCORE_DRIFT")
    if snapshot.get("data_status") == "missing":
        reasons.append("SNAPSHOT_DATA_MISSING")
    return bool(reasons), reasons


def _snapshot_is_gap(snapshot: dict[str, Any]) -> bool:
    return snapshot.get("data_status") == "missing"


class IncidentCorrelationEngine:
    def correlate(self, replay: dict[str, Any], run_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        snapshots = sorted(replay["snapshots"], key=lambda item: item["observed_at"])
        windows: list[dict[str, Any]] = []
        evidence_logs: list[dict[str, Any]] = []
        active_window: dict[str, Any] | None = None

        for snapshot in snapshots:
            affected, reason_codes = _severity_and_reasons(snapshot)
            validators = snapshot["validators"]
            observed_at = snapshot["observed_at"]
            active_validators = []
            gap_validators = []

            for validator in validators:
                is_gap = _snapshot_is_gap(validator)
                validator_affected, validator_reasons = _severity_and_reasons(validator)
                if is_gap:
                    gap_validators.append(
                        {
                            "validator_id": validator["validator_id"],
                            "reason_codes": validator_reasons,
                        }
                    )
                elif validator_affected:
                    active_validators.append(
                        {
                            "validator_id": validator["validator_id"],
                            "reason_codes": validator_reasons,
                        }
                    )

            if not active_validators and not gap_validators:
                if active_window is not None:
                    windows.append(self._finalize_window(active_window))
                    active_window = None
                continue

            snapshot_window_kind = self._window_kind(active_validators, gap_validators, len(validators))
            snapshot_reason_codes = self._window_reason_codes(snapshot_window_kind, active_validators, gap_validators)

            evidence_logs.append(
                {
                    "schema_family": "pft.multi_validator_incident_evidence",
                    "schema_version": SCHEMA_VERSION,
                    "run_id": run_id,
                    "scenario_id": replay["scenario_id"],
                    "observed_at": observed_at,
                    "window_kind": snapshot_window_kind,
                    "validator_count": len(validators),
                    "active_validator_ids": [item["validator_id"] for item in active_validators],
                    "gap_validator_ids": [item["validator_id"] for item in gap_validators],
                    "reason_codes": snapshot_reason_codes,
                }
            )

            if active_window is None:
                active_window = self._start_window(
                    replay["scenario_id"],
                    observed_at,
                    snapshot_window_kind,
                    active_validators,
                    gap_validators,
                    snapshot_reason_codes,
                )
                continue

            if self._can_merge(active_window, snapshot_window_kind, active_validators, gap_validators):
                self._extend_window(active_window, observed_at, active_validators, gap_validators, snapshot_reason_codes)
            else:
                windows.append(self._finalize_window(active_window))
                active_window = self._start_window(
                    replay["scenario_id"],
                    observed_at,
                    snapshot_window_kind,
                    active_validators,
                    gap_validators,
                    snapshot_reason_codes,
                )

        if active_window is not None:
            windows.append(self._finalize_window(active_window))

        report = {
            "schema_family": SCHEMA_FAMILY,
            "schema_version": SCHEMA_VERSION,
            "generated_at": now_iso(),
            "toolkit_name": TOOLKIT_NAME,
            "toolkit_version": __version__,
            "run_id": run_id,
            "scenario_id": replay["scenario_id"],
            "window_count": len(windows),
            "incident_windows": windows,
            "window_kind_histogram": dict(Counter(window["attribution"] for window in windows)),
        }
        return report, evidence_logs

    def _window_kind(
        self,
        active_validators: list[dict[str, Any]],
        gap_validators: list[dict[str, Any]],
        total_validators: int,
    ) -> str:
        if gap_validators and len(gap_validators) >= max(1, total_validators // 2):
            return "data_gap"
        if len(active_validators) >= max(2, total_validators // 2 + total_validators % 2):
            return "network_wide"
        return "node_local"

    def _window_reason_codes(
        self,
        kind: str,
        active_validators: list[dict[str, Any]],
        gap_validators: list[dict[str, Any]],
    ) -> list[str]:
        codes = []
        if kind == "data_gap":
            codes.extend(["DATA_GAP_WINDOW", "SNAPSHOT_COVERAGE_INSUFFICIENT"])
        elif kind == "network_wide":
            codes.extend(["MULTI_NODE_CONCURRENCY_DETECTED", "NETWORK_WIDE_PATTERN_CONFIRMED"])
        else:
            codes.extend(["SINGLE_NODE_CONCENTRATION", "NODE_LOCAL_PATTERN_CONFIRMED"])
        if any("SYNC_NOT_READY" in item["reason_codes"] for item in active_validators):
            codes.append("SYNC_SIGNAL_PRESENT")
        if any("PEER_COUNT_CRITICAL" in item["reason_codes"] or "PEER_COUNT_EROSION" in item["reason_codes"] for item in active_validators):
            codes.append("PEER_SIGNAL_PRESENT")
        if any("BENCHMARK_SCORE_COLLAPSE" in item["reason_codes"] or "BENCHMARK_SCORE_DRIFT" in item["reason_codes"] for item in active_validators):
            codes.append("BENCHMARK_SIGNAL_PRESENT")
        if gap_validators:
            codes.append("MISSING_OBSERVATION_PRESENT")
        return sorted(set(codes))

    def _start_window(
        self,
        scenario_id: str,
        observed_at: str,
        kind: str,
        active_validators: list[dict[str, Any]],
        gap_validators: list[dict[str, Any]],
        reason_codes: list[str],
    ) -> dict[str, Any]:
        return {
            "window_id": f"{scenario_id}::{observed_at}",
            "started_at": observed_at,
            "ended_at": observed_at,
            "attribution": kind,
            "affected_validator_ids": [item["validator_id"] for item in active_validators],
            "gap_validator_ids": [item["validator_id"] for item in gap_validators],
            "reason_codes": list(reason_codes),
            "observation_count": 1,
        }

    def _can_merge(
        self,
        active_window: dict[str, Any],
        kind: str,
        active_validators: list[dict[str, Any]],
        gap_validators: list[dict[str, Any]],
    ) -> bool:
        if active_window["attribution"] != kind:
            return False
        current_ids = set(active_window["affected_validator_ids"]) | set(active_window["gap_validator_ids"])
        next_ids = {item["validator_id"] for item in active_validators} | {item["validator_id"] for item in gap_validators}
        return bool(current_ids & next_ids)

    def _extend_window(
        self,
        active_window: dict[str, Any],
        observed_at: str,
        active_validators: list[dict[str, Any]],
        gap_validators: list[dict[str, Any]],
        reason_codes: list[str],
    ) -> None:
        active_window["ended_at"] = observed_at
        active_window["observation_count"] += 1
        active_window["affected_validator_ids"] = sorted(set(active_window["affected_validator_ids"]) | {item["validator_id"] for item in active_validators})
        active_window["gap_validator_ids"] = sorted(set(active_window["gap_validator_ids"]) | {item["validator_id"] for item in gap_validators})
        active_window["reason_codes"] = sorted(set(active_window["reason_codes"]) | set(reason_codes))

    def _finalize_window(self, window: dict[str, Any]) -> dict[str, Any]:
        return {
            "window_id": window["window_id"],
            "started_at": window["started_at"],
            "ended_at": window["ended_at"],
            "attribution": window["attribution"],
            "reason_codes": window["reason_codes"],
            "affected_validator_ids": window["affected_validator_ids"],
            "gap_validator_ids": window["gap_validator_ids"],
            "observation_count": window["observation_count"],
            "summary": (
                f"Incident window {window['window_id']} attributed as {window['attribution']} "
                f"with {window['observation_count']} correlated observations."
            ),
        }


def build_markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# Multi-Validator Incident Correlation Summary",
        "",
        f"Generated at: `{report['generated_at']}`",
        "",
    ]
    for kind, count in sorted(report["window_kind_histogram"].items()):
        lines.append(f"- `{kind}`: {count}")
    lines.extend(["", "## Incident Windows", ""])
    for window in report["incident_windows"]:
        lines.append(
            f"- `{window['window_id']}`: attribution=`{window['attribution']}` "
            f"validators={', '.join(window['affected_validator_ids'] or window['gap_validator_ids'])} "
            f"reasons={', '.join(window['reason_codes'])}"
        )
    return "\n".join(lines) + "\n"
