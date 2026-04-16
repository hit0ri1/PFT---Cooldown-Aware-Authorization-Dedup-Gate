# PFT - Cooldown-Aware Authorization Dedup Gate

Compact public Python gate for deterministic task issuance decisions. It ingests a contributor authorization snapshot, proposed task spec, recent rewarded or active task window, recent refusal or load snapshot, and an optional duplicate-candidate evidence feed, then emits one of `allow_issue`, `hold_auth_review`, `suppress_duplicate`, or `cooldown_retry` with explicit reason codes and append-only JSONL audit events.

## Input Contract

Each fixture or live invocation provides four required versioned objects:

- `contributor_authorization_snapshot`
- `proposed_task_spec`
- `recent_rewarded_or_active_task_window`
- `recent_refusal_or_load_snapshot`

One optional object may be included directly or imported through the adapter:

- `duplicate_candidate_evidence_feed`

Every input object carries:

- `schema_family`
- `schema_version`

Current supported version is `1.0` for all families.

## Decision Order

The gate is deterministic and always evaluates in this order:

1. Authorization
2. Duplicate evidence
3. Cooldown state

This means an authorization hold stops evaluation before duplicate suppression, and duplicate suppression stops evaluation before cooldown retry.

## Output Contract

The evaluator emits a `cooldown_gate_decision` object with:

- `schema_family`
- `schema_version`
- `scenario_id`
- `decision`
- `reason_codes`
- `evaluation_order`
- `review_recommended`
- `duplicate_candidates_considered`
- `cooldown_until`
- `input_summary_hash`

Decision values:

- `allow_issue`
- `hold_auth_review`
- `suppress_duplicate`
- `cooldown_retry`

Reason codes used in this toolkit:

- `AUTH_STATUS_NOT_AUTHORIZED`
- `AUTH_SCOPE_MISMATCH`
- `AUTH_EXPIRED`
- `AUTH_RISK_REVIEW_REQUIRED`
- `DUPLICATE_FINGERPRINT_MATCH`
- `DUPLICATE_OVERLAP_ACTIVE_WINDOW`
- `DUPLICATE_UPSTREAM_HIGH_CONFIDENCE`
- `COOLDOWN_ACTIVE`
- `COOLDOWN_NO_RESPONSE_RECENT`
- `COOLDOWN_OVERLOAD_RECENT`
- `ALLOW_AUTHORIZED_NET_NEW`

## Replay Fixtures

The `fixtures/` directory includes four replay cases:

- `authorized_net_new.json`
- `unauthorized_contributor.json`
- `recent_duplicate_overlap.json`
- `recent_cooldown_retry.json`

They demonstrate:

- one `allow_issue`
- one `hold_auth_review`
- one `suppress_duplicate`
- one `cooldown_retry`

## Adapter

The adapter imports upstream duplicate JSON from `external/duplicate_candidates.json` and normalizes it into the internal `duplicate_candidate_evidence_feed` schema. The duplicate replay fixture references this file to show how external evidence can suppress an overlapping task.

Import the upstream feed directly:

```bash
python -m pft_cooldown_gate.cli import-duplicate-feed external/duplicate_candidates.json
```

## CLI Usage

Run one fixture:

```bash
python -m pft_cooldown_gate.cli evaluate fixtures/authorized_net_new.json --audit-log outputs/manual_audit.jsonl
```

Run the duplicate case with imported upstream evidence and emit a review packet:

```bash
python -m pft_cooldown_gate.cli evaluate fixtures/recent_duplicate_overlap.json --duplicate-feed external/duplicate_candidates.json --audit-log outputs/manual_audit.jsonl --review-packet outputs/manual_review_packet.json
```

Run the full bundled demo:

```bash
python -m pft_cooldown_gate.cli demo
```

## Demo Outputs

Committed demo artifacts live in `outputs/`:

- `demo_output.json`
- `human_review_packet.json`
- `audit_events.jsonl`
- `manual_audit.jsonl`

These show all four decision types plus append-only audit logs from at least two runs.

## Audit Logging

Every evaluation appends one JSON object per line with:

- `timestamp`
- `scenario_id`
- `decision`
- `reason_codes`
- `evaluation_order`
- `review_recommended`
- `duplicate_candidates_considered`
- `cooldown_until`
- `input_summary_hash`

The JSONL files are append-only by design so replay history remains visible.
