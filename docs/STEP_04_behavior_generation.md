# STEP_04 - Behavior Generation

## Purpose

This step generates **behavioral activity**, covering both user sessions and network load signals.

User sessions define:
- when users are active  
- how long activity lasts  
- how demand unfolds over time  
- which network cells are involved  

Cell-hourly load defines:
- how demand aggregates at the cell-hour level  
- when congestion pressure emerges  

This is the first step where the system becomes **dynamic**.

---

## Conceptual Role in the Pipeline

In real telecom systems:
– users generate activity over time  
– activity is uneven and heavy-tailed  
– time-of-day and day-to-day patterns matter  

Accordingly, behavior is generated:
- after infrastructure (cells) exists  
- after users are defined  
- before any session-level KPIs or QoE are derived  

This ensures:
– clean separation between behavior and performance  
– no implicit quality assumptions  
– no future leakage  

---

## Inputs

This step assumes the following are already defined:

- Canonical schema definitions  
  - `sessions.parquet` contract from `STEP_01_schema_design.md`

– Static entities  
  – `users.parquet` from STEP_03  
  – `cells.parquet` from STEP_02  

- Global configuration  
  - Time span definition (90 consecutive days)  
  - Random seeds for reproducibility  
  - Fast-dev sampling in notebooks may use `N_USERS_SAMPLE` and `N_DAYS_SAMPLE` to reduce size  

---

## Outputs

Primary outputs:

- `data/intermediate/user_behavior.parquet` (user sessions)  
- `data/intermediate/network_behavior.parquet` (cell-hourly utilization)

These datasets represent **behavioral demand only**.  
No session-level KPIs or QoE are included at this stage.

---

## Session Semantics and Invariants

Each row represents **one user session**.

### Required invariants

- One row per session  
- `session_id` is unique and non-null  
- Each session references exactly one user  
- Each session references exactly one cell  
- `timestamp_start` is non-null  
- `duration_sec` is positive (end time is derived)  
- Sessions fall entirely within the defined time span  

### Behavioral assumptions

Sessions may encode:
– start time  
– duration  
– traffic or application class (if present)  

These represent **behavioral demand**, not performance.

---  

## Cell-Hourly Semantics and Invariants

Each row represents **one cell-hour** of aggregated demand.

### Required invariants

- One row per cell-hour  
- `cell_id` is non-null  
- `hour_ts_utc` is non-null  
- `utilization_pct_hourly` is within [0, 100]  
- `congestion_flag` is boolean  

---

## Explicit Exclusions

This step must **not**:

- derive session-level throughput, latency, packet loss, or buffering  
- compute session-level QoE  
- inject events  
- infer business outcomes  

All quality and performance signals are deferred to later steps.

---

## Determinism and Reproducibility

Given fixed configuration and seeds:

– the same session population must be generated  
– session timing distributions must be reproducible  
– user-to-session relationships must be stable  

Row ordering is not guaranteed and must not be relied upon downstream.

---

## Downstream Dependencies

All performance-related steps depend on this output:

- Session-level KPIs are derived later  
- QoE reflects session experience  
- Events may reference sessions directly  

Errors introduced here affect all subsequent steps.

---

## Ownership and Mapping

**Primary notebook**
- `STEP_04_behavior_generation.ipynb`

**Primary implementation modules**
- `src/generators/sessions_userdriven.py`  
- `src/generators/cell_hourly_kpis.py`

**Related steps**
- Preceded by: `STEP_03_users_population_generation.md`  
- Followed by: `STEP_05_sessions_generation.md`

---

## Change Policy

Changes to this step affect **behavioral realism**.

Any modification to:
– session count logic  
– duration distributions  
– temporal patterns  
– user–cell association logic  

requires:
– regeneration of all downstream tables  
– re-validation of KPI and QoE behavior  
– dataset version bump if frozen
