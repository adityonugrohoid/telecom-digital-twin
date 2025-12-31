# STEP_05 - Sessions Generation

## Purpose

This step derives **session-level KPIs** and **QoE**, then writes the final `sessions.parquet`.

KPIs and QoE:
– describe the *state* of the system  
– are consequences of demand and capacity  
– are not random or independently generated  

QoE is a deterministic, explainable transformation of session-level KPIs.

---

## Conceptual Role in the Pipeline

In real telecom systems:
– user activity creates load  
– load affects network performance  
– performance shapes user experience  

Accordingly, KPIs and QoE are derived:
– after sessions are generated  
– based on infrastructure constraints  
– without injecting external events  

This preserves causal ordering and avoids future leakage.

---

## Inputs

This step assumes the following are already defined:

- Canonical schema definitions  
  - `sessions.parquet` contract from `STEP_01_schema_design.md`

- Behavioral data  
  - `data/intermediate/user_behavior.parquet` from STEP_04  
  - `data/intermediate/network_behavior.parquet` from STEP_04  

– Network infrastructure  
  – `cells.parquet` from STEP_02  

- Global configuration  
  - KPI thresholds and scaling constants  
  - Random seeds for reproducibility (if stochastic components exist)  
  - Notebook runs may inherit `N_USERS_SAMPLE` / `N_DAYS_SAMPLE` from STEP_04  

---

## Outputs

Primary output:

- `data/final/sessions.parquet`

---

## Derivation Order and Semantics

### 1. Session-level KPIs

Session-level KPIs represent **experienced performance**.

They may include:
– throughput  
– latency  
– packet loss  
– buffering ratio  

Rules:
– Derived from cell-hourly state  
– Influenced by session duration and timing  
– No event-based modification at this stage  

---

### 2. QoE derivation

QoE represents **user-perceived experience**.

Rules:
– Deterministic function of session-level KPIs  
– Bounded in the range [1–5]  
– Monotonic with respect to KPI quality  
– Transparent and explainable  

QoE is not a label.  
QoE is an intermediate signal usable by downstream tasks.

---

## Explicit Exclusions

This step must **not**:

– inject congestion, outage, or complaint events  
– modify sessions retroactively  
– introduce business labels  
– use rolling windows that look into the future  

Events and business semantics are deferred to later steps.

---

## Determinism and Reproducibility

Given fixed configuration and seeds:

– KPI derivation must be deterministic  
– QoE scores must be identical across runs  
– Aggregation logic must be stable  

Row ordering is not guaranteed and must not be relied upon downstream.

---

## Downstream Dependencies

This step is a prerequisite for:

– Event injection (STEP_06)  
– Complaint logic based on historical QoE  
– Any downstream ML or analytics  

Any inconsistency here directly impacts event semantics and model behavior.

---

## Ownership and Mapping

**Primary notebook**
- `STEP_05_sessions_generation.ipynb`

**Primary implementation modules**
- `src/generators/sessions_kpis.py`

**Related steps**
- Preceded by: `STEP_04_behavior_generation.md`  
- Followed by: `STEP_06_events_generation.md`

---

## Change Policy

Changes to this step affect **performance realism and experience modeling**.

Any modification to:
– KPI formulas  
– aggregation windows  
– QoE mapping logic  

requires:
– regeneration of downstream artifacts  
– re-validation of event semantics  
– dataset version bump if frozen
