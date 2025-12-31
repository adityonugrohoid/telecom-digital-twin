# STEP_07 – Freeze and Validation

## Purpose

This step **finalizes and locks** the telecom-digital-twin dataset.

Freeze and validation ensure that:
– all tables conform to their schemas  
– relationships across tables are consistent  
– the dataset is reproducible and stable  
– the dataset is safe for downstream analytics and ML  

This step marks the transition from **generation** to **consumption**.

---

## Conceptual Role in the Pipeline

In production-grade data systems:
– data is generated  
– data is validated  
– data is frozen and versioned  
– consumers rely on its stability  

This step enforces that discipline.

No new data is generated here.  
No semantics are changed.

---

## Inputs

This step assumes the following are already available:

– Final candidate tables  
  – `users.parquet`  
  – `cells.parquet`  
  – `sessions.parquet`  
  – `events.parquet`  

- Canonical schema definitions  
  – from `STEP_01_schema_design.md`  

– Global configuration  
  – dataset version  
  – random seeds used during generation  

---

## Outputs

Primary outputs:

– Frozen final tables under `data/final/`  
– Validation results (human-readable or machine-checkable)  

These outputs represent **dataset v1.0**.

---

## Validation Categories

### 1. Schema validation

– Column presence and naming  
– Data types  
– Nullability rules  
– Primary key uniqueness  

All final tables must conform exactly to their schema contracts.

---

### 2. Referential integrity

– All `sessions.user_id` exist in `users`  
– All `sessions.cell_id` exist in `cells`  
– All event foreign keys resolve  
– No orphan records  

---

### 3. Temporal validity

- All timestamps fall within the defined time window  
- `timestamp_start + duration_sec` stays within the time window  
- `duration_sec` is positive  
- Event `timestamp` stays within the time window  
- Optional event durations (e.g. `episode_hours`, `duration_min`) are non-negative  

---

### 4. Range and sanity checks

– QoE values are within [1–5]  
– KPI values fall within reasonable, documented ranges  
– Event counts are sparse relative to sessions  

These checks ensure **plausibility**, not perfection.

---

### 5. Determinism and reproducibility

Given identical:
– code version  
– configuration  
– random seeds  

the dataset must regenerate:
– identical records  
– identical values  
– identical derived metrics  

Optional but recommended:
– stable file hashes for final parquet outputs  

---

## Explicit Exclusions

This step must **not**:

– generate new records  
– alter KPIs, QoE, or events  
– introduce labels or business outcomes  
– modify schema definitions  

This is a verification and locking step only.

---

## Versioning and Freeze Semantics

– The dataset is versioned explicitly (e.g. v1.0)  
– Any change to schema, logic, or parameters breaks the freeze  
– Breaking changes require a new dataset version  

Once frozen:
– downstream consumers may rely on stability  
– prior versions remain reproducible  

---

## Ownership and Mapping

**Primary notebook**
- `STEP_07_freeze_and_validation.ipynb`

**Related steps**
- Preceded by: `STEP_06_events_generation.md`  
– This is the final step of the pipeline  

---

## Change Policy

Any change after freeze:
– invalidates the frozen dataset  
– requires regeneration  
– requires version bump  

Freeze is a **promise** to downstream users.

Breaking it without a version bump is a bug.
