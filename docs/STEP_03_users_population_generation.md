# STEP_03 – Users Population Generation

## Purpose

This step generates the **synthetic subscriber population**, representing demand in the telecom system.

Users define:
– who generates traffic  
– where demand originates geographically  
– how behavior will later be simulated  

At this stage, users are **static entities**.  
They do not yet exhibit behavior, KPIs, or outcomes.

---

## Conceptual Role in the Pipeline

In real telecom systems:
– infrastructure defines what is possible  
– users define demand within that infrastructure  

Accordingly:
– cells are generated first (STEP_02)  
– users are generated next (this step)  
– behavior and network state emerge later  

This separation ensures:
– clean causality  
– reusable population logic  
– task-agnostic dataset design  

---

## Inputs

This step assumes the following are already defined:

- Canonical schema definitions  
  - `users.parquet` contract from `STEP_01_schema_design.md`

- Network geography  
  - Province and zone mapping (WIB / WITA / WIT)  

- Global configuration  
  – Target number of users  
  – Random seeds for reproducibility  

---

## Outputs

Primary output:

– `users.parquet`

This table represents the **complete synthetic subscriber base**.

No other tables are produced in this step.

---

## User Semantics and Invariants

Each row in `users.parquet` represents **one synthetic subscriber**.

### Required invariants

– One row per user  
– `user_id` is unique and non-null  
– Each user belongs to exactly one home province  
– Each user belongs to exactly one zone (derived from province)  

### Conceptual attributes

Users may include:
– demographic attributes (abstracted, non-identifying)  
– segment or profile hints  
– static subscription-level properties  

These attributes:
– are static over time  
– do not encode behavior  
– do not imply business outcomes  

---

## Explicit Exclusions

This step must **not**:

– generate sessions or traffic  
– assign users to cells dynamically  
– generate KPIs or QoE  
– inject events  
– assign churn or any predictive label  

Users at this stage represent **potential demand only**.

---

## Determinism and Reproducibility

Given fixed configuration and seeds:

– the same set of users must be generated  
– province and zone assignments must be identical  
– user identifiers must be stable  

Row ordering is not guaranteed and must not be relied upon downstream.

---

## Downstream Dependencies

All subsequent behavioral steps depend on this output:

– Sessions reference users  
– Mobility and cell association are applied later  
– KPIs and QoE are derived from user activity  
– Complaint events may reference users  

Any inconsistency in user generation propagates downstream.

---

## Ownership and Mapping

**Primary notebook**
- `STEP_03_users_population_generation.ipynb`

**Primary implementation modules**
– `src/generators/users_sdv.py`  
– `src/utils/provinces.py`

**Related steps**
- Preceded by: `STEP_02_network_cells_generation.md`  
- Followed by: `STEP_04_behavior_generation.md`

---

## Change Policy

Changes to this step impact **demand scale and composition**.

Any modification to:
– user count  
– demographic or segment distributions  
– province or zone assignment logic  

requires:
– regeneration of all downstream tables  
– review of session behavior realism  
– dataset version bump if frozen
