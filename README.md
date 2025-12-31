# Telecom Digital Twin

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Status](https://img.shields.io/badge/status-active-success.svg)

> 🔗 **Part of the Digital Twin Project** | Data Generator  
> See also: [Telecom QoE Analytics](https://github.com/adityonugrohoid/telecom-qoe-analytics) - Data Science Practice using this generated data

---

## Table of Contents
- [Overview](#overview)
- [Key Features](#key-features)
- [Pipeline](#pipeline)
- [Architectural Decisions](#architectural-decisions)
- [Outputs](#outputs)
- [Schema and Semantics](#schema-and-semantics)
- [Determinism and Reproducibility](#determinism-and-reproducibility)
- [Installation](#installation)
- [Usage](#usage)
- [Validation](#validation)
- [Project Documentation](#project-documentation)
- [Author](#author)
- [License](#license)

---

## Overview

A deterministic, schema-first telecom data generator that produces a multi-table LTE dataset (users, cells, sessions, events) with causal ordering and reproducible outputs.

**Repository Intent:**
- Generate realistic telecom tables without private data
- Encode causal ordering across infrastructure, behavior, performance, and events
- Keep outputs label-agnostic while remaining ML-ready

## Key Features

✨ **Deterministic Generation** - Fully reproducible outputs with fixed seeds  
📊 **Multi-Table Schema** - Causal relationships across users, cells, sessions, and events  
🔬 **Physics-Based** - Realistic network KPIs with proper correlations  
🎯 **ML-Ready** - Clean, validated data ready for downstream analytics  
⚡ **Fast Development Mode** - Quick sampling for iteration  

## Pipeline
```mermaid
graph TD
  S1[STEP 01 - Schema Design] --> S2[STEP 02 - Cells]
  S2 --> S3[STEP 03 - Users]
  S3 --> S4[STEP 04 - Behavior
user_behavior + network_behavior]
  S4 --> S5[STEP 05 - Sessions
KPIs + QoE]
  S5 --> S6[STEP 06 - Events]
  S6 --> S7[STEP 07 - Freeze + Validation]
```

## Architectural Decisions

This system is designed not just to "fake data," but to serve as a **deterministic MLOps testbed**. The architecture prioritizes strict schema enforcement and referential integrity over raw generation speed.

### 1. Storage Format: Parquet vs. CSV
* **Decision:** Enforced Apache Parquet for all intermediate and final outputs.
* **Reasoning:** CSV lacks schema enforcement (types are inferred) and is inefficient for large datasets. Parquet provides **columnar compression** (reducing disk I/O by ~60%) and **embedded schema metadata**, ensuring that a `float32` remains a `float32` across the entire pipeline.

### 2. Determinism: Seed Propagation
* **Decision:** Cascade-based seeding strategy where `Seed(Step_N) = F(Seed(Global), Step_ID)`.
* **Reasoning:** Randomness in ML pipelines is a liability. By explicitly deriving seeds for every user behavior and network event, we guarantee **bit-exact reproducibility**. If a model fails on "Run A," we can re-generate the exact same anomaly conditions in "Run B" to debug it.

### 3. Data Integrity: "Strict-Schema" Generation
* **Decision:** Validation of Foreign Keys (FK) at generation time (Step 07).
* **Reasoning:** In real-world warehouses, "orphan records" (sessions without users) break downstream JOINs. This pipeline implements a "Gatekeeper" pattern: the final validation step acts as a unit test for the data itself, raising an exception if referential integrity is violated before any data is promoted to production.

## Outputs
Final tables (contracted outputs):
- `data/final/users.parquet`
- `data/final/cells.parquet`
- `data/final/sessions.parquet`
- `data/final/events.parquet`

Intermediate tables (pipeline artifacts):
- `data/intermediate/user_behavior.parquet`
- `data/intermediate/network_behavior.parquet`

## Schema and semantics
The canonical schema is defined in `docs/STEP_01_schema_design.md` and validated in STEP 07.

- Users: demographic and plan attributes only (no KPIs or labels).
- Cells: infrastructure metadata and capacity attributes.
- Sessions: derived KPIs and deterministic QoE.
- Events: sparse causal signals injected after KPIs/QoE.

Event scope is implied by populated IDs:
- Network-level events (congestion, outage) omit `user_id`/`session_id`.
- Session/user events (handover_fail, complaint) include IDs.

## Determinism and reproducibility
- All generators use fixed seeds and explicit config values.
- Re-running with the same config yields identical outputs.
- Freeze metadata (hashes) is recorded in `docs/DATASET_CARD.md`.

## Installation

This repo uses `uv` for environment and dependency management.

```bash
uv sync --dev
```

## Usage
Run the full pipeline using the installed CLI command:

```bash
uv run telecom-digital-twin
```

Fast-dev sampling:
```bash
uv run telecom-digital-twin --fast-dev
```

Custom sizing:
```bash
uv run telecom-digital-twin --n-users 50000 --n-cells 2000 --days 90
```

Skip validation:
```bash
uv run telecom-digital-twin --skip-validation
```

### Key CLI parameters
Defaults shown:
- `--seed 42`
- `--n-cells 2000`
- `--n-cells-proto 500`
- `--n-users 50000`
- `--n-users-proto 5000`
- `--days 90`
- `--mean-sessions-per-day 8.0`
- `--dispersion-k 2.0`
- `--start-date-local 2025-01-01`

Sampling overrides:
- `--sample-users` and `--sample-days` override full-size generation for behavior and events.
- `--fast-dev` sets `--sample-users 5000` and `--sample-days 7` if not explicitly provided.

### Sample output
Example run with 50,000 users and 14 days:
```bash
uv run telecom-digital-twin --days 14
```
```text
────────────────────────────── telecom-digital-twin pipeline ──────────────────────────────
[17:46:56] STEP 02 - Cells done in 4.95s
[17:46:59] STEP 03 - Users done in 3.11s
[17:52:33] STEP 04 - Behavior done in 333.70s
[17:54:03] STEP 05 - Sessions done in 89.61s
[18:08:15] STEP 06 - Events done in 852.56s
[18:08:20] STEP 07 - Validation done in 4.94s
  STEP 07 - Validation ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 0:21:28
            Pipeline outputs            
┏━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━┓
┃ Table            ┃ Rows    ┃ Columns ┃
┡━━━━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━┩
│ users            │ 50000   │ 8       │
│ cells            │ 2000    │ 6       │
│ user_behavior    │ 5599459 │ 6       │
│ network_behavior │ 676000  │ 4       │
│ sessions         │ 5599459 │ 16      │
│ events           │ 104762  │ 11      │
└──────────────────┴─────────┴─────────┘
           Warnings:
           - sessions: window length is 15 days (expected ~90)
           Pipeline completed successfully.
```

## Validation
STEP 07 performs:
- schema checks (presence, nullability, primary key uniqueness)
- referential integrity (users, cells, sessions, events)
- temporal validity (window checks, positive durations)
- sanity ranges (KPI/QoE bounds)

For visual inspection, open `notebooks/00_validation.ipynb`.

## Project Documentation

- `docs/STEPS_OUTLINE.md` - end-to-end pipeline narrative
- `docs/STEP_01_schema_design.md` - canonical schema contract
- `docs/DATASET_CARD.md` - dataset card and freeze hashes
- `docs/CONCEPT.md` - high-level intent and principles

---
## Author

**Adityo Nugroho**  
- 📧 Email: [adityo.nugroho.id@gmail.com](mailto:adityo.nugroho.id@gmail.com)
- 💻 GitHub: [@adityonugrohoid](https://github.com/adityonugrohoid)
- 💼 LinkedIn: [adityonugrohoid](https://www.linkedin.com/in/adityonugrohoid)

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
