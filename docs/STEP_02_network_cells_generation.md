# STEP_02 – Network Cells Generation

## Purpose

This step generates the **synthetic network infrastructure layer**, represented as LTE radio cells.

Cells define:
– the physical and geographic structure of the system  
– the capacity envelope within which user behavior occurs  
– the spatial grounding for KPIs, QoE, and events  

This step establishes the **world** before any users or behavior exist.

---

## Conceptual Role in the Pipeline

In real telecom systems:
– infrastructure exists before subscribers  
– capacity constraints shape user experience  
– congestion is a property of the network, not of users  

Accordingly, network cells are generated **before** users, sessions, KPIs, or events.

This ordering is intentional and enforces causality across the pipeline.

---

## Inputs

This step assumes the following are already defined:

- Canonical schema definitions  
  - `cells.parquet` contract from `STEP_01_schema_design.md`

– Geographic definitions  
  – Province list and zone mapping (WIB / WITA / WIT)

– Global configuration  
  – Target number of cells  
  – Random seeds for reproducibility  

---

## Outputs

Primary output:

– `cells.parquet`

This table represents the **complete synthetic LTE cell inventory** for the dataset.

No other tables are produced in this step.

---

## Cell Semantics and Invariants

Each row in `cells.parquet` represents **one LTE cell**.

### Required invariants

– One row per cell  
– `cell_id` is unique and non-null  
– Each cell belongs to exactly one province  
– Each cell belongs to exactly one zone (derived from province)  

### Conceptual attributes

Cells may include abstracted attributes such as:
– capacity class or capacity-related parameters  
– location or regional identifiers  
– static properties that do not change over time  

These attributes:
– are non-vendor-specific  
– do not encode time-varying behavior  
– do not contain session, KPI, or event information  

---

## Explicit Exclusions

This step must **not**:

– generate users or sessions  
– generate KPIs or QoE  
– inject events  
– include time-series data  
– include utilization, congestion, or performance metrics  

Cells are static infrastructure entities at this stage.

---

## Determinism and Reproducibility

Given fixed configuration and seeds:

– the same set of cells must be generated  
– province and zone assignments must be identical  
– cell identifiers must be stable  

Row ordering is not guaranteed and must not be relied upon downstream.

---

## Downstream Dependencies

All subsequent steps depend on this output:

– Users reference geography defined by cells  
– Sessions associate users with cells  
– KPIs are derived from cell load over time  
– Events such as congestion and outage are scoped to cells or regions  

Any inconsistency in this step propagates downstream.

---

## Ownership and Mapping

**Primary notebook**
- `STEP_02_network_cells_generation.ipynb`

**Primary implementation modules**
– `src/generators/cells_sdv.py`  
– `src/utils/provinces.py`

**Related steps**
- Preceded by: `STEP_01_schema_design.md`  
- Followed by: `STEP_03_users_population_generation.md`

---

## Change Policy

Changes to this step are **structural** and impact the entire dataset.

Any modification to:
– cell count logic  
– province or zone assignment  
– cell identifier format  

requires:
– regeneration of all downstream tables  
– review of KPI and event semantics  
– dataset version bump if frozen
