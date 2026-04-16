"""Replay the bundled fixtures and write committed demo artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .adapter import load_upstream_duplicate_feed
from .audit import append_jsonl
from .evaluator import build_audit_event, decision_to_dict, evaluate, load_fixture, render_review_packet

FIXTURE_ORDER = [
    "authorized_net_new.json",
    "unauthorized_contributor.json",
    "recent_duplicate_overlap.json",
    "recent_cooldown_retry.json",
]


def run_demo(base_dir: str | Path | None = None) -> dict[str, Any]:
    root = Path(base_dir) if base_dir else Path(__file__).resolve().parents[2]
    fixtures_dir = root / "fixtures"
    outputs_dir = root / "outputs"
    external_dir = root / "external"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    audit_path = outputs_dir / "audit_events.jsonl"
    results = []
    review_packet = None

    for fixture_name in FIXTURE_ORDER:
        bundle = load_fixture(fixtures_dir / fixture_name)
        if bundle.get("duplicate_candidate_evidence_feed_path"):
            bundle["duplicate_candidate_evidence_feed"] = load_upstream_duplicate_feed(
                external_dir / bundle.pop("duplicate_candidate_evidence_feed_path")
            )
        decision = evaluate(bundle)
        decision_dict = decision_to_dict(decision)
        append_jsonl(audit_path, build_audit_event(decision))
        results.append({"fixture": fixture_name, "decision": decision_dict})
        if decision.decision in {"hold_auth_review", "suppress_duplicate"} and review_packet is None:
            review_packet = render_review_packet(bundle, decision)

    if review_packet is None:
        raise RuntimeError("Expected at least one review packet scenario.")

    demo_output = {
        "results": results,
        "review_packet_path": str(outputs_dir / "human_review_packet.json"),
        "audit_log_path": str(audit_path),
    }
    (outputs_dir / "demo_output.json").write_text(json.dumps(demo_output, indent=2), encoding="utf-8")
    (outputs_dir / "human_review_packet.json").write_text(json.dumps(review_packet, indent=2), encoding="utf-8")
    return demo_output
