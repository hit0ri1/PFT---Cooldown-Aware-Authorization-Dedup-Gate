"""Versioned input and output contracts for the cooldown-aware gate."""

from __future__ import annotations

INPUT_CONTRACTS = {
    "contributor_authorization_snapshot": {
        "schema_family": "contributor_authorization_snapshot",
        "schema_version": "1.0",
        "required_fields": [
            "schema_family",
            "schema_version",
            "contributor_id",
            "authorization_status",
            "authorized_scopes",
            "authorization_expires_at",
            "risk_flags",
        ],
    },
    "proposed_task_spec": {
        "schema_family": "proposed_task_spec",
        "schema_version": "1.0",
        "required_fields": [
            "schema_family",
            "schema_version",
            "scenario_id",
            "task_id",
            "task_type",
            "title",
            "requested_scope",
            "candidate_fingerprint",
            "overlap_key",
        ],
    },
    "recent_rewarded_or_active_task_window": {
        "schema_family": "recent_rewarded_or_active_task_window",
        "schema_version": "1.0",
        "required_fields": [
            "schema_family",
            "schema_version",
            "window_id",
            "window_start",
            "window_end",
            "recent_tasks",
        ],
    },
    "recent_refusal_or_load_snapshot": {
        "schema_family": "recent_refusal_or_load_snapshot",
        "schema_version": "1.0",
        "required_fields": [
            "schema_family",
            "schema_version",
            "snapshot_id",
            "snapshot_time",
            "recent_refusal_count",
            "recent_no_response_count",
            "active_load_ratio",
            "cooldown_until",
        ],
    },
    "duplicate_candidate_evidence_feed": {
        "schema_family": "duplicate_candidate_evidence_feed",
        "schema_version": "1.0",
        "required_fields": [
            "schema_family",
            "schema_version",
            "source_tool",
            "generated_at",
            "candidates",
        ],
    },
}

DECISION_CONTRACT = {
    "schema_family": "cooldown_gate_decision",
    "schema_version": "1.0",
    "decision_enum": [
        "allow_issue",
        "hold_auth_review",
        "suppress_duplicate",
        "cooldown_retry",
    ],
    "reason_codes": [
        "AUTH_STATUS_NOT_AUTHORIZED",
        "AUTH_SCOPE_MISMATCH",
        "AUTH_EXPIRED",
        "AUTH_RISK_REVIEW_REQUIRED",
        "DUPLICATE_FINGERPRINT_MATCH",
        "DUPLICATE_OVERLAP_ACTIVE_WINDOW",
        "DUPLICATE_UPSTREAM_HIGH_CONFIDENCE",
        "COOLDOWN_ACTIVE",
        "COOLDOWN_NO_RESPONSE_RECENT",
        "COOLDOWN_OVERLOAD_RECENT",
        "ALLOW_AUTHORIZED_NET_NEW",
    ],
}
