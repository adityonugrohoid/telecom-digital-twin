# Telecom Digital Twin - Concept

## High-level intent
This repo is a deterministic generator for a portfolio-grade telecom dataset.
It produces realistic multi-table parquet outputs (users, cells, sessions, events)
that are causal, reproducible, and ready for analytics or ML without baking in
any specific task label.

## Why this exists
- Build a clean, end-to-end telecom data story in a single repo.
- Provide consistent schemas and repeatable outputs for demos and analysis.
- Separate generation from modeling so downstream use cases stay flexible.

## Design principles
- Schema-first: the schema in STEP 01 is the contract.
- Causality-first: later steps only depend on earlier signals.
- Determinism: fixed seeds generate identical outputs.
- Label-agnostic: no churn labels are shipped by default.
- Minimal leakage: QoE and events are derived from historical state only.

## Pipeline summary
1) STEP 01 - schema definition (contracts only)
2) STEP 02 - cells generation
3) STEP 03 - users generation
4) STEP 04 - behavior generation (user_behavior + network_behavior)
5) STEP 05 - sessions generation (KPIs + QoE)
6) STEP 06 - events generation (sparse causal events)
7) STEP 07 - freeze and validation

See `docs/STEPS_OUTLINE.md` for the narrative overview and
`docs/STEP_01_schema_design.md` for canonical columns.

## Final outputs
- `data/final/users.parquet`
- `data/final/cells.parquet`
- `data/final/sessions.parquet`
- `data/final/events.parquet`

Intermediate artifacts:
- `data/intermediate/user_behavior.parquet`
- `data/intermediate/network_behavior.parquet`

## Events in context
Events are sparse, causal, and injected after KPIs and QoE are known.
Network-scoped events (congestion, outage) do not carry user or session IDs.
Session- or user-scoped events (handover_fail, complaint) do.

## What this repo is not
- Not a model training repo
- Not a production data platform
- Not a churn labeling framework

## Where to start
- `docs/STEPS_OUTLINE.md` for the big picture
- STEP 02-06 notebooks to inspect generation logic
- `docs/DATASET_CARD.md` for the dataset summary and freeze metadata
