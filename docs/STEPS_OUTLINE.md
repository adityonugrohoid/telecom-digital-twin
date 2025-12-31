# STEPS_OUTLINE - telecom-digital-twin (v1.0)
## What this repository is
This repository builds a portfolio-grade **telecom digital twin** dataset that is:
- fully synthetic (no private operator data)  
- reproducible (deterministic regeneration with fixed seeds)  
- realistic in structure and causality  
- label-ready but label-agnostic  
The output is a set of parquet tables that resemble what a real LTE operator would log at scale: subscribers, radio cells, user sessions with KPIs and QoE, and sparse causal events such as congestion and outages.
This repo is intentionally designed as a **dataset generator**, not a model training project.
---
## Why the pipeline is structured this way
### Task-agnostic by design
The same telecom dataset can be reused for churn modeling, QoE analysis, hotspot detection, anomaly detection, capacity planning, or teaching. Churn and similar labels are business- and horizon-dependent, so they are deliberately excluded from generation and deferred downstream.
### Causality-first, no leakage
The pipeline is ordered to preserve real-world causality:
- infrastructure exists first  
- users act on the infrastructure  
- network state emerges from usage  
- quality is experienced by users  
- events react to system conditions  
No future information is baked into earlier stages.
### Transparent QoE
QoE is deterministic, explainable, and MOS-like in the range [1-5]. It is derived from observable session KPIs and is intended to be debuggable and reviewable.
---
## Dataset story (end-to-end)
We simulate a fictional Indonesian LTE operator (Operator XCOM) operating across WIB, WITA, and WIT zones. We first define strict schemas, then generate the network infrastructure (cells) and subscriber population (users). We simulate 90 consecutive days of user sessions with realistic heavy-tail behavior. From this activity we derive cell-hourly KPIs, then session-level KPIs and QoE. Finally, we inject sparse causal events such as congestion episodes, outages, handover failures, and complaints. The dataset is then frozen and validated for downstream use.
---
## Final output tables
- `users.parquet`  
  Synthetic subscriber population with demographics, segmentation hints, and home geography.
- `cells.parquet`  
  Synthetic LTE cell inventory with province and zone attributes.
- `sessions.parquet`  
  User sessions with derived KPIs and deterministic QoE. This is the analytical backbone table.
- `data/final/events.parquet`
  Sparse causal events with implied scope and timestamps.
---
## Step-by-step generation overview
### STEP 01 - Schema definition
**File:** `docs/STEP_01_schema_design.md`
Define the canonical schemas and data contracts for all tables:
- users  
- cells  
- sessions  
- events  
The schema is the contract. All downstream logic must conform to it.
Primary concerns:
- column names and data types  
- primary keys and uniqueness  
- timestamp conventions  
- time span definition  
---
### STEP 02 - Network cells generation
**File:** `docs/STEP_02_network_cells_generation.md`
Generate the physical network infrastructure:
- LTE cells  
- province assignment  
- zone derivation (WIB / WITA / WIT as attributes)
This step defines the spatial and capacity envelope of the system.
Primary output:
- `cells.parquet`
---
### STEP 03 - Users population generation
**File:** `docs/STEP_03_users_population_generation.md`
Generate the subscriber population:
- user identities  
- demographic and segment hints  
- home province and zone
Users depend on geography and infrastructure, but do not yet exhibit behavior.
Primary output:
- `users.parquet`
---
### STEP 04 - Behavior generation
**File:** `docs/STEP_04_behavior_generation.md`
Simulate behavioral activity across time:
- session start times  
- durations  
- user-cell association  
- traffic or application classes (if present)
This is the behavioral layer. Cell-hourly load is derived here, but no session-level KPIs or QoE are derived yet.
Primary outputs:
- `data/intermediate/user_behavior.parquet`  
- `data/intermediate/network_behavior.parquet`
---
### STEP 05 - Sessions generation
**File:** `docs/STEP_05_sessions_generation.md`
Derive session-level KPIs and deterministic QoE, then write the final sessions table.
Primary output:
- `data/final/sessions.parquet`
---
### STEP 06 - Events generation
**File:** `docs/STEP_06_events_generation.md`
Inject sparse causal events after KPIs are known:
- congestion episodes  
- outage episodes  
- handover failures  
- complaint events triggered by rolling poor QoE
Events react to system state and do not retroactively change KPIs.
Primary output:
- `data/final/events.parquet`
---
### STEP 07 - Dataset freeze and validation
**File:** `docs/STEP_07_freeze_and_validation.md`
Finalize and lock the dataset:
- schema conformance checks  
- referential integrity validation  
- null and range checks  
- reproducibility validation  
- optional file hashing  
This step marks the dataset as v1.0-ready for downstream use.
Primary outputs:
- final parquet files under `data/final/`  
- validation summary
---
## Notebook mapping (1:1 ownership)
Each step has a primary notebook that implements it:
- STEP 01 - `STEP_01_schema_design.ipynb`
- STEP 02 - `STEP_02_network_cells_generation.ipynb`
- STEP 03 - `STEP_03_users_population_generation.ipynb`
- STEP 04 - `STEP_04_behavior_generation.ipynb`
- STEP 05 - `STEP_05_sessions_generation.ipynb`
- STEP 06 - `STEP_06_events_generation.ipynb`
- STEP 07 - `STEP_07_freeze_and_validation.ipynb`
The STEP MD explains **what and why**.  
The notebook implements **how**.
---
## How to read this repo
- Start with `STEPS_OUTLINE.md` for the big picture  
- Read STEP MDs for conceptual contracts  
- Open notebooks to inspect or execute implementation  
- Use the final parquet tables for downstream analytics or ML
