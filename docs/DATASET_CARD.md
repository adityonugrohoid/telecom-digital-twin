# Telecom Digital Twin – Dataset Card (v1.0)

## 1. Overview
This dataset is a fully synthetic, reproducible “digital twin” of a
4G LTE mobile network operator in Indonesia (Operator XCOM).

It is designed for:
- QoE analytics and RCA
- Network performance analysis
- Event-driven ML use cases (e.g. churn prediction downstream)

No real user or operator data is used.

## 2. Dataset Scope
- Country: Indonesia
- Technology: 4G LTE (packet-switched)
- Time span: 90 consecutive days
- Users: ~50,000
- Cells: ~2,000
- Sessions: ~3.6 million
- Events: congestion, complaint, outage, handover_fail

Out of scope:
- Billing systems
- Real subscriber identities
- Multi-operator competition

## 3. Tables and Schema
### users.parquet
(describe fields + allowed values)

### cells.parquet
(describe fields + allowed values)

### sessions.parquet
(describe fields + KPIs + qoe_score)

### events.parquet
(describe sparse causal events and semantics)

## 4. Temporal Semantics
– All timestamps are UTC-normalized
– Local-time effects are encoded implicitly via zone-aware generation
– No future leakage is introduced in generation

## 5. QoE Ground Truth
QoE is a deterministic MOS-like score ∈ [1,5] computed from:
– throughput
– latency
– packet loss
– buffering

The formula is fixed and transparent (see CONCEPT.md).

## 6. Event Semantics (Causality)
– congestion: cell-level, episode-based
– outage: region/cell scoped availability incidents
– handover_fail: rare, session-local mobility failures
– complaint: user-level rolling-window reaction to repeated poor QoE

Events are generated **after** KPIs, ensuring causal ordering.

## 7. Known Limitations
– LTE-only (no 5G modeling)
– Static topology (no site rollout)
– Simplified radio abstraction

## 8. Reproducibility
- All generators use fixed random seeds
- Regenerating with the same code and seed produces identical outputs
- Version frozen at v1.0.0

## 9. Freeze Metadata

Freeze version: `v1.0.0`

SHA256 (data/final):
- `users.parquet`: `00d7041655d2f364d1028169cfdf5d0f1b91de78c2570137fa6f948e40d67ee7`
- `cells.parquet`: `f253b9b0519ee7586d054b81273eb31b8b09beb803b80d58b5ede9e90bd396e0`
- `sessions.parquet`: `148af1905e87bcc58c20d375beb8a61b298337690ae13c0ed9646b46170ca60f`
- `events.parquet`: `d5f095bd4ca3a41594db64e83d86d2c04e66c2caa62c77a25a0fdf44e72b7d63`
