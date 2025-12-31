# STEP_01 – Schema Definition

## Purpose

This step defines the **canonical schemas and data contracts** for the telecom-digital-twin dataset.

The schema is the **single source of truth** for:
– table structure  
– column naming  
– data types  
– semantic meaning  
– invariants and constraints  

All downstream generation logic **must conform** to this schema.  
If an implementation detail conflicts with the schema, the implementation is wrong.

This step does **not** generate data.

---

## Scope of the Schema

The dataset consists of four final tables:

1. `users.parquet`
2. `cells.parquet`
3. `sessions.parquet`
4. `events.parquet`

Intermediate tables (e.g. cell-hourly KPIs) must also conform to clearly defined schemas, but the **final tables are the contract** exposed to downstream users.

---

## Global Conventions

### Identifiers
– All IDs are **string or integer stable identifiers**
– IDs are unique within their table
– IDs are never reused across entities

### Time
– All timestamps are timezone-aware or consistently normalized
– Time span is **90 consecutive days**
– No records exist outside the defined time window

### Nullability
– Primary keys are never null
– Timestamps are never null
– Nullable fields must be explicitly documented

### Determinism
– Given fixed seeds, schema-compliant generation must be reproducible
– Ordering of rows is not guaranteed unless explicitly stated

---

## Table Schemas

### 1. users.parquet

Represents the **synthetic subscriber population**.

**Primary key**
- `user_id` -> users

**Core columns (minimum contract)**
- `user_id` -> users
- `home_province`  
- `zone` (WIB / WITA / WIT)  
- `segment` (categorical hint, not a label)  
- `plan_type`  
- `device_class`  
- `tenure_days`  
- `arpu`

**Semantic rules**
– One row per user
– Each user belongs to exactly one home province
– Zone is derived from province
– No behavioral or KPI information is stored here

**Explicit exclusions**
– No churn flags  
– No future or rolling aggregates  
– No KPIs  

---

### 2. cells.parquet

Represents the **synthetic LTE network infrastructure**.

**Primary key**
- `cell_id` -> cells

**Core columns (minimum contract)**
- `cell_id` -> cells
- `province`  
- `zone` (WIB / WITA / WIT)  
- `band`  
- `bandwidth_mhz`  
- `backhaul_capacity_mbps`

**Semantic rules**
– One row per cell
– Each cell belongs to exactly one province and zone
– Cells define the spatial and capacity envelope of the system

**Explicit exclusions**
– No session-level metrics  
– No QoE  
– No event flags  

---

### 3. sessions.parquet

Represents **user sessions with derived KPIs and QoE**.

This is the **analytical backbone table**.

**Primary key**
– `session_id` (or equivalent unique identifier)

**Foreign keys**
- `user_id` -> users
- `cell_id` -> cells

**Core columns (minimum contract)**
- `session_id`  
- `user_id` -> users
- `cell_id` -> cells
- `timestamp_start`  
- `duration_sec`  
- `app_type`  
- `utilization_pct_hourly`  
- `congestion_flag`  
- `bandwidth_mhz`  
- `dl_throughput_mbps`  
- `ul_throughput_mbps`  
- `latency_ms`  
- `jitter_ms`  
- `packet_loss_pct`  
- `buffering_ratio`  
- `qoe_score` (deterministic score in [1-5])

**Semantic rules**
- One row per session
- Sessions fall fully within the 90-day window
- QoE is **derived**, not random
- QoE reflects session-level experience only
- `timestamp_start + duration_sec` defines the derived end time (not stored)

**Explicit exclusions**
– No churn label  
– No future-window aggregates  
– No business outcomes  

---

### 4. events.parquet

Represents **sparse, causal events** that occur in the system.

**Primary key**
– `event_id`

**Core columns (minimum contract)**
- `event_id`  
- `event_type` (categorical)  
- `severity` (1..3)  
- `timestamp`  
- `user_id` -> users
- `session_id` (nullable)

**Optional context columns (event-specific)**
- `cell_id` -> cells
- `episode_hours` (congestion)  
- `episode_max_util` (congestion)  
- `zone` (outage)  
- `duration_min` (outage)

**Supported event types (v1.0 intent)**
– congestion  
– outage  
– handover_fail  
– complaint  

**Semantic rules**
- Events are injected **after KPIs are known**
- Events do not retroactively modify KPIs
- Complaint events are triggered only by historical QoE windows
- `user_id` / `session_id` are null for network-scoped events (e.g. congestion, outage)
- `timestamp` is the event start; episode duration is carried in optional duration fields

---

## Cross-Table Invariants

– All foreign keys must resolve
– No orphan sessions (every session has a valid user and cell)
- No events reference non-existent entities
- Zone values are consistent across users and cells

---

## Intermediate Schemas (Pipeline Artifacts)

These tables are **pipeline-internal** but must still be schema-stable for downstream steps.

### user_behavior.parquet

**Purpose**
- User session behavior before KPI/QoE derivation

**Core columns**
- `session_id`  
- `user_id` -> users
- `cell_id` -> cells
- `timestamp_start`  
- `duration_sec`  
- `app_type`

**Semantic rules**
- One row per raw session
- No KPI or QoE columns

---

### network_behavior.parquet

**Purpose**
- Cell-hour network behavior derived from sessions

**Core columns**
- `cell_id` -> cells
- `hour_ts_utc`  
- `utilization_pct_hourly`  
- `congestion_flag`

**Semantic rules**
- One row per cell-hour
- No user identifiers

---

## Non-Goals of This Step

This step explicitly does **not**:
– define generation algorithms  
– define statistical distributions  
– define thresholds or business logic  
– define churn or any predictive label  

Those belong to later steps.

---

## Ownership and Mapping

**Primary notebook**
- `STEP_01_schema_design.ipynb`

**Related documents**
– `docs/CONCEPT.md` (high-level intent)  
– `docs/STEPS_OUTLINE.md` (pipeline narrative)

This file is the **foundation**.  
All other STEP documents assume this contract is fixed.

---

## Change Policy

Any change to this schema:
– is a breaking change  
– must bump dataset version  
– must be reflected in all downstream steps  

For v1.0 freeze, this schema is considered **locked**.


