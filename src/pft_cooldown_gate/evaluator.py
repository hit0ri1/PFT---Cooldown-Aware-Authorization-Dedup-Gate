"""Deterministic authorization, duplicate, and cooldown gate."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contracts import DECISION_CONTRACT, INPUT_CONTRACTS

UPSTREAM_DUPLICATE_CONFIDENCE = 0.9
OVERLOAD_THRESHOLD = 0.85


@dataclass
class GateDecision:
    schema_family: str
    schema_version: str
    scenario_id: str
    decision: str
    reason_codes: list[str]
    evaluation_order: list[str]
    review_recommended: bool
    duplicate_candidates_considered: int
    cooldown_until: str | None
    input_summary_hash: str


def load_fixture(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _validate_contract(payload: dict[str, Any], contract_name: str) -> list[str]:
    contract = INPUT_CONTRACTS[contract_name]
    errors: list[str] = []
    if payload.get("schema_family") != contract["schema_family"]:
        errors.append(f"{contract_name}.schema_family")
    if payload.get("schema_version") != contract["schema_version"]:
        errors.append(f"{contract_name}.schema_version")
    for field in contract["required_fields"]:
        if field not in payload:
            errors.append(f"{contract_name}.{field}")
    return errors


def _input_summary_hash(bundle: dict[str, Any]) -> str:
    canonical = json.dumps(bundle, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _authorization_reasons(
    auth_snapshot: dict[str, Any],
    task_spec: dict[str, Any],
    now: datetime,
) -> list[str]:
    reasons: list[str] = []
    if auth_snapshot.get("authorization_status") != "authorized":
        reasons.append("AUTH_STATUS_NOT_AUTHORIZED")
    if task_spec.get("requested_scope") not in auth_snapshot.get("authorized_scopes", []):
        reasons.append("AUTH_SCOPE_MISMATCH")
    expires_at = datetime.fromisoformat(auth_snapshot["authorization_expires_at"].replace("Z", "+00:00"))
    if expires_at <= now:
        reasons.append("AUTH_EXPIRED")
    if auth_snapshot.get("risk_flags"):
        reasons.append("AUTH_RISK_REVIEW_REQUIRED")
    return reasons


def _duplicate_reasons(
    task_spec: dict[str, Any],
    task_window: dict[str, Any],
    duplicate_feed: dict[str, Any] | None,
) -> tuple[list[str], list[dict[str, Any]]]:
    reasons: list[str] = []
    matching_candidates: list[dict[str, Any]] = []

    for task in task_window.get("recent_tasks", []):
        same_fingerprint = task.get("candidate_fingerprint") == task_spec.get("candidate_fingerprint")
        same_overlap = task.get("overlap_key") == task_spec.get("overlap_key")
        active_or_rewarded = task.get("status") in {"active", "rewarded"}
        if same_fingerprint:
            reasons.append("DUPLICATE_FINGERPRINT_MATCH")
            matching_candidates.append(task)
        elif same_overlap and active_or_rewarded:
            reasons.append("DUPLICATE_OVERLAP_ACTIVE_WINDOW")
            matching_candidates.append(task)

    if duplicate_feed:
        for candidate in duplicate_feed.get("candidates", []):
            same_fingerprint = candidate.get("fingerprint") == task_spec.get("candidate_fingerprint")
            same_overlap = candidate.get("overlap_key") == task_spec.get("overlap_key")
            high_confidence = float(candidate.get("confidence", 0.0)) >= UPSTREAM_DUPLICATE_CONFIDENCE
            if high_confidence and (same_fingerprint or same_overlap):
                reasons.append("DUPLICATE_UPSTREAM_HIGH_CONFIDENCE")
                matching_candidates.append(candidate)

    return sorted(set(reasons)), matching_candidates


def _cooldown_reasons(load_snapshot: dict[str, Any], now: datetime) -> tuple[list[str], str | None]:
    reasons: list[str] = []
    cooldown_until = load_snapshot.get("cooldown_until")
    if cooldown_until:
        cooldown_dt = datetime.fromisoformat(cooldown_until.replace("Z", "+00:00"))
        if cooldown_dt > now:
            reasons.append("COOLDOWN_ACTIVE")
    if int(load_snapshot.get("recent_no_response_count", 0)) > 0:
        reasons.append("COOLDOWN_NO_RESPONSE_RECENT")
    if float(load_snapshot.get("active_load_ratio", 0.0)) >= OVERLOAD_THRESHOLD:
        reasons.append("COOLDOWN_OVERLOAD_RECENT")
    return reasons, cooldown_until


def evaluate(bundle: dict[str, Any], now: datetime | None = None) -> GateDecision:
    now = now or datetime.now(timezone.utc)
    auth_snapshot = bundle["contributor_authorization_snapshot"]
    task_spec = bundle["proposed_task_spec"]
    task_window = bundle["recent_rewarded_or_active_task_window"]
    load_snapshot = bundle["recent_refusal_or_load_snapshot"]
    duplicate_feed = bundle.get("duplicate_candidate_evidence_feed")

    schema_errors: list[str] = []
    schema_errors.extend(_validate_contract(auth_snapshot, "contributor_authorization_snapshot"))
    schema_errors.extend(_validate_contract(task_spec, "proposed_task_spec"))
    schema_errors.extend(_validate_contract(task_window, "recent_rewarded_or_active_task_window"))
    schema_errors.extend(_validate_contract(load_snapshot, "recent_refusal_or_load_snapshot"))
    if duplicate_feed is not None:
        schema_errors.extend(_validate_contract(duplicate_feed, "duplicate_candidate_evidence_feed"))
    if schema_errors:
        raise ValueError(f"Schema validation failed: {', '.join(schema_errors)}")

    evaluation_order = ["authorization", "duplicate", "cooldown"]
    authorization_reasons = _authorization_reasons(auth_snapshot, task_spec, now)
    if authorization_reasons:
        return GateDecision(
            schema_family=DECISION_CONTRACT["schema_family"],
            schema_version=DECISION_CONTRACT["schema_version"],
            scenario_id=task_spec["scenario_id"],
            decision="hold_auth_review",
            reason_codes=authorization_reasons,
            evaluation_order=evaluation_order,
            review_recommended=True,
            duplicate_candidates_considered=len(task_window.get("recent_tasks", []))
            + len((duplicate_feed or {}).get("candidates", [])),
            cooldown_until=load_snapshot.get("cooldown_until"),
            input_summary_hash=_input_summary_hash(bundle),
        )

    duplicate_reasons, matching_candidates = _duplicate_reasons(task_spec, task_window, duplicate_feed)
    if duplicate_reasons:
        return GateDecision(
            schema_family=DECISION_CONTRACT["schema_family"],
            schema_version=DECISION_CONTRACT["schema_version"],
            scenario_id=task_spec["scenario_id"],
            decision="suppress_duplicate",
            reason_codes=duplicate_reasons,
            evaluation_order=evaluation_order,
            review_recommended=True,
            duplicate_candidates_considered=len(matching_candidates),
            cooldown_until=load_snapshot.get("cooldown_until"),
            input_summary_hash=_input_summary_hash(bundle),
        )

    cooldown_reasons, cooldown_until = _cooldown_reasons(load_snapshot, now)
    if cooldown_reasons:
        return GateDecision(
            schema_family=DECISION_CONTRACT["schema_family"],
            schema_version=DECISION_CONTRACT["schema_version"],
            scenario_id=task_spec["scenario_id"],
            decision="cooldown_retry",
            reason_codes=cooldown_reasons,
            evaluation_order=evaluation_order,
            review_recommended=False,
            duplicate_candidates_considered=0,
            cooldown_until=cooldown_until,
            input_summary_hash=_input_summary_hash(bundle),
        )

    return GateDecision(
        schema_family=DECISION_CONTRACT["schema_family"],
        schema_version=DECISION_CONTRACT["schema_version"],
        scenario_id=task_spec["scenario_id"],
        decision="allow_issue",
        reason_codes=["ALLOW_AUTHORIZED_NET_NEW"],
        evaluation_order=evaluation_order,
        review_recommended=False,
        duplicate_candidates_considered=0,
        cooldown_until=load_snapshot.get("cooldown_until"),
        input_summary_hash=_input_summary_hash(bundle),
    )


def build_audit_event(decision: GateDecision) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scenario_id": decision.scenario_id,
        "decision": decision.decision,
        "reason_codes": decision.reason_codes,
        "evaluation_order": decision.evaluation_order,
        "review_recommended": decision.review_recommended,
        "duplicate_candidates_considered": decision.duplicate_candidates_considered,
        "cooldown_until": decision.cooldown_until,
        "input_summary_hash": decision.input_summary_hash,
    }


def render_review_packet(bundle: dict[str, Any], decision: GateDecision) -> dict[str, Any]:
    duplicate_feed = bundle.get("duplicate_candidate_evidence_feed", {})
    return {
        "schema_family": "human_review_packet",
        "schema_version": "1.0",
        "scenario_id": decision.scenario_id,
        "decision": decision.decision,
        "reason_codes": decision.reason_codes,
        "proposed_task": bundle["proposed_task_spec"],
        "authorization_snapshot": bundle["contributor_authorization_snapshot"],
        "recent_window_summary": bundle["recent_rewarded_or_active_task_window"],
        "duplicate_feed_summary": {
            "source_tool": duplicate_feed.get("source_tool"),
            "candidate_count": len(duplicate_feed.get("candidates", [])),
        },
    }


def decision_to_dict(decision: GateDecision) -> dict[str, Any]:
    return asdict(decision)
