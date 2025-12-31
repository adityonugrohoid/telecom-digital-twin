# STEP_06 - Events Generation

## Purpose

This step injects **sparse, causal events** into the system after network performance and user experience are known.

Events represent:
– discrete or episodic phenomena  
– operational incidents or user-facing signals  
– consequences of system state, not drivers of it  

Events add explanatory context without modifying underlying KPIs or QoE.

---

## Conceptual Role in the Pipeline

In real telecom systems:
– performance degrades before incidents are observed  
– incidents are detected, logged, or complained about  
– events explain *why* performance looked the way it did  

Accordingly, events are injected:
– after KPIs and QoE are derived  
– based only on historical system state  
– without retroactively changing performance metrics  

This preserves causality and avoids leakage.

---

## Inputs

This step assumes the following are already defined:

- Canonical schema definitions  
  - `events.parquet` contract from `STEP_01_schema_design.md`

- Performance artifacts  
  - `data/intermediate/network_behavior.parquet` from STEP_04  
  - `data/final/sessions.parquet` (session-level KPIs and QoE) from STEP_05  

- Static entities  
  - `users.parquet` from STEP_03  

– Global configuration  
  – Event thresholds and durations  
  – Cooldown and rolling window parameters  
  – Random seeds for reproducibility (if applicable)  

---

## Outputs

Primary output:

– `events.parquet`

This table contains **all injected events** for the dataset.

No other tables are produced in this step.

---

## Event Semantics

Events are **sparse** and **explicitly scoped**.

### Supported event types (v1.0 intent)

– congestion  
– outage  
– handover_fail  
– complaint  

### Event scope

Each event has a clear scope, such as:
- cell-level  
- region-level  
- user-level  
- session-level  

Scope determines which foreign keys are populated.
There is no explicit scope column; scope is implied by populated IDs and context fields.

---

## Event Generation Principles

### Causality

– Events are derived from historical KPIs and QoE only  
– No future information is used  
– Events do not modify sessions, KPIs, or QoE  

### Sparsity

– Events are intentionally rare relative to sessions  
– Most sessions have no associated event  
– Event density reflects operational realism  

### Independence from labels

– Events are not business outcomes  
– Events are explanatory signals  
– Downstream tasks may choose how to interpret them  

---

## Event Type Rules (Conceptual)

### Congestion
- Derived from sustained high utilization at cell level  
- Episode-based with a `timestamp` and duration context (e.g. `episode_hours`)  
- Reflects capacity pressure, not user complaint  

### Outage
- Represents availability loss for a cell or region  
- Modeled as an episode with `timestamp` and duration context (e.g. `duration_min`)  
- Independent from session generation  

### Handover Fail
– Session-scoped event  
– Rare and mobility-related  
– Does not affect KPI derivation retroactively  

### Complaint
– User-level signal  
– Triggered by rolling windows of poor historical QoE  
– Subject to cooldown to prevent spam  
– Never triggered by future sessions  

---

## Explicit Exclusions

This step must **not**:

– alter session KPIs or QoE  
– introduce churn or predictive labels  
– re-aggregate KPIs  
– infer business decisions  

Events exist to **explain**, not to decide.

---

## Determinism and Reproducibility

Given fixed configuration and seeds:

– event injection must be deterministic  
– identical inputs must produce identical events  
– event timestamps and scopes must be stable  

Row ordering is not guaranteed and must not be relied upon downstream.

---

## Downstream Dependencies

Events may be used by:
– analytics and visualization  
– root cause analysis  
– feature engineering for ML tasks  

Downstream consumers must decide how events are interpreted.

---

## Ownership and Mapping

**Primary notebook**
- `STEP_06_events_generation.ipynb`

**Primary implementation modules**
– `src/generators/events_congestion.py`  
– `src/generators/events_outage.py`  
– `src/generators/events_user_session.py`  
– `src/generators/events_build.py`

**Related steps**
- Preceded by: `STEP_05_sessions_generation.md`  
- Followed by: `STEP_07_freeze_and_validation.md`

---

## Change Policy

Changes to this step affect **event semantics and downstream interpretation**.

Any modification to:
– event thresholds  
– rolling window logic  
– cooldown rules  
– event scopes  

requires:
– regeneration of `events.parquet`  
– review of downstream feature usage  
– dataset version bump if frozen
