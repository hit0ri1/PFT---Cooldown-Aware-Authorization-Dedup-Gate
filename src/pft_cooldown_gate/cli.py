"""CLI for the cooldown-aware authorization dedup gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .adapter import load_upstream_duplicate_feed
from .audit import append_jsonl
from .demo_runner import run_demo
from .evaluator import build_audit_event, decision_to_dict, evaluate, load_fixture, render_review_packet


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pft-cooldown-gate")
    subparsers = parser.add_subparsers(dest="command", required=True)

    eval_parser = subparsers.add_parser("evaluate", help="Evaluate one fixture bundle.")
    eval_parser.add_argument("fixture", type=Path)
    eval_parser.add_argument("--duplicate-feed", type=Path)
    eval_parser.add_argument("--audit-log", type=Path)
    eval_parser.add_argument("--review-packet", type=Path)

    import_parser = subparsers.add_parser("import-duplicate-feed", help="Convert upstream duplicate JSON.")
    import_parser.add_argument("input_path", type=Path)

    subparsers.add_parser("demo", help="Run all bundled fixtures and write demo outputs.")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    if args.command == "evaluate":
        bundle = load_fixture(args.fixture)
        if args.duplicate_feed:
            bundle["duplicate_candidate_evidence_feed"] = load_upstream_duplicate_feed(args.duplicate_feed)
        decision = evaluate(bundle)
        if args.audit_log:
            append_jsonl(args.audit_log, build_audit_event(decision))
        if args.review_packet:
            args.review_packet.write_text(
                json.dumps(render_review_packet(bundle, decision), indent=2),
                encoding="utf-8",
            )
        print(json.dumps(decision_to_dict(decision), indent=2))
        return 0

    if args.command == "import-duplicate-feed":
        payload = load_upstream_duplicate_feed(args.input_path)
        print(json.dumps(payload, indent=2))
        return 0

    if args.command == "demo":
        print(json.dumps(run_demo(), indent=2))
        return 0

    raise RuntimeError(f"Unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
