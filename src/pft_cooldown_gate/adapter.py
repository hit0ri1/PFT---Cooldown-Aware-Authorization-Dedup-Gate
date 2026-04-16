"""Adapter for importing duplicate evidence from an external JSON payload."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import INPUT_CONTRACTS


def load_upstream_duplicate_feed(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    candidates = []
    for candidate in payload.get("duplicate_candidates", []):
        candidates.append(
            {
                "candidate_task_id": candidate["task_id"],
                "fingerprint": candidate["fingerprint"],
                "overlap_key": candidate["overlap_key"],
                "confidence": float(candidate["confidence"]),
                "match_reason": candidate["match_reason"],
                "status": candidate["status"],
            }
        )

    return {
        "schema_family": INPUT_CONTRACTS["duplicate_candidate_evidence_feed"]["schema_family"],
        "schema_version": INPUT_CONTRACTS["duplicate_candidate_evidence_feed"]["schema_version"],
        "source_tool": payload["source_tool"],
        "generated_at": payload["generated_at"],
        "candidates": candidates,
    }
