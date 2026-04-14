from __future__ import annotations

import argparse
from pathlib import Path

from .engine import (
    IncidentCorrelationEngine,
    append_jsonl,
    build_markdown_report,
    load_json,
    write_json,
    write_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Correlate multi-validator incidents from replayable snapshot fixtures.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    correlate = subparsers.add_parser("correlate", help="Correlate one replay fixture into incident windows.")
    correlate.add_argument("replay_json")
    correlate.add_argument("output_report_json")
    correlate.add_argument("evidence_log_jsonl")
    correlate.add_argument("--run-id", required=True)

    demo = subparsers.add_parser("run-demo", help="Run the committed replay fixtures and generate reports plus append-only evidence logs.")
    demo.add_argument("fixtures_dir")
    demo.add_argument("outputs_dir")
    demo.add_argument("evidence_log_jsonl")
    demo.add_argument("summary_report_md")
    demo.add_argument("--run-ids", nargs="+", required=True)
    return parser.parse_args()


def command_correlate(args: argparse.Namespace) -> int:
    engine = IncidentCorrelationEngine()
    report, evidence = engine.correlate(load_json(args.replay_json), args.run_id)
    write_json(args.output_report_json, report)
    append_jsonl(args.evidence_log_jsonl, evidence)
    return 0


def command_run_demo(args: argparse.Namespace) -> int:
    engine = IncidentCorrelationEngine()
    fixture_paths = sorted(Path(args.fixtures_dir).glob("*.json"))
    output_dir = Path(args.outputs_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    latest_reports = []

    for run_id in args.run_ids:
        run_reports = []
        run_evidence = []
        for fixture_path in fixture_paths:
            replay = load_json(fixture_path)
            report, evidence = engine.correlate(replay, run_id)
            write_json(output_dir / f"{replay['scenario_id']}_{run_id}_incident_report.json", report)
            run_reports.append(report)
            run_evidence.extend(evidence)
        append_jsonl(args.evidence_log_jsonl, run_evidence)
        latest_reports = run_reports

    summary = {
        "schema_family": "pft.multi_validator_incident_correlation_summary",
        "schema_version": "1.0",
        "generated_at": latest_reports[0]["generated_at"] if latest_reports else "",
        "reports": latest_reports,
    }
    write_json(output_dir / "demo_run_summary.json", summary)
    flattened = {
        "generated_at": summary["generated_at"],
        "window_kind_histogram": {},
        "incident_windows": [window for report in latest_reports for window in report["incident_windows"]],
    }
    for report in latest_reports:
        for kind, count in report["window_kind_histogram"].items():
            flattened["window_kind_histogram"][kind] = flattened["window_kind_histogram"].get(kind, 0) + count
    write_text(args.summary_report_md, build_markdown_report(flattened))
    return 0


def main() -> int:
    args = parse_args()
    if args.command == "correlate":
        return command_correlate(args)
    return command_run_demo(args)


if __name__ == "__main__":
    raise SystemExit(main())
