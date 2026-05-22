<div align="center">

# Telecom Digital Twin

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/badge/uv-package%20manager-blueviolet)](https://github.com/astral-sh/uv)
[![NumPy](https://img.shields.io/badge/NumPy-1.24%2B-013243.svg)](https://numpy.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Deterministic synthetic LTE dataset generator with physics-based network KPIs for ML and analytics practice**

[Getting Started](#getting-started) | [Usage](#usage) | [Architecture](#architecture)

</div>

---

## Table of Contents

- [Features](#features)
- [Tech Stack](#tech-stack)
- [The Problem](#the-problem)
- [Architecture](#architecture)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
- [Usage](#usage)
- [Methodology](#methodology)
- [Data Engineering](#data-engineering)
- [Architectural Decisions](#architectural-decisions)
- [Project Structure](#project-structure)
- [Related Projects](#related-projects)
- [License](#license)
- [Author](#author)

## The Problem

### Training ML models on real telecom data is impractical

Telecom operators treat network KPI data as proprietary. Realistic multi-table datasets with causal ordering across users, cells, sessions, and events are not publicly available, making it hard to develop and validate analytics pipelines without access to production systems.

### The Solution

This generator produces fully reproducible LTE datasets with referential integrity, physics-based KPI realism (R2 ~0.72-0.85), and configurable noise injection - giving practitioners a realistic testbed without touching private data.

## Features

- **Deterministic output** - cascade-based seed propagation (`Seed(Step_N) = F(Seed_global, Step_ID)`) guarantees bit-exact reproduction across runs
- **Multi-table schema** - causal ordering enforced across cells, users, user behavior, network behavior, sessions, and events (6 tables, ~30 columns combined)
- **Physics-based KPI realism** - configurable `qoe_noise_sigma` (default 0.12), device/app-specific QoE modifiers, and network congestion signals produce R2 ~0.72-0.85 on downstream regression tasks
- **Referential integrity gate** - STEP 07 validates foreign keys, primary key uniqueness, temporal ordering, and KPI/QoE range bounds before finalizing outputs
- **Parquet-first storage** - columnar compression reduces disk I/O ~60% vs CSV; embedded schema metadata preserves `float32` types end-to-end
- **Fast-dev mode** - `--fast-dev` generates a 5,000-user, 7-day sample in ~90 seconds vs 20+ minutes for the full run

## Tech Stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.10+ |
| Data generation | NumPy, SDV (synthetic data vault) |
| Data processing | pandas 2.0+, PyArrow |
| Storage format | Apache Parquet |
| CLI | Rich (progress bars, formatted tables) |
| Packaging | uv, hatchling |
| Notebooks | Jupyter, matplotlib, seaborn |

## Architecture

```mermaid
graph TD
    A["STEP 01\nSchema Design\n(v1_0.json)"] --> B["STEP 02\ncells_sdv.py\nCell infrastructure"]
    B --> C["STEP 03\nusers_sdv.py\nUser population"]
    C --> D["STEP 04\nBehavior generators\nuser + network KPIs"]
    D --> E["STEP 05\nsessions_kpis.py\nQoE derivation"]
    E --> F["STEP 06\nevents_build.py\nCongestion / outage / handover"]
    F --> G["STEP 07\nValidation gate\ndata/final/*.parquet"]

    style A fill:#0f3460,color:#fff
    style B fill:#16213e,color:#fff
    style C fill:#16213e,color:#fff
    style D fill:#16213e,color:#fff
    style E fill:#533483,color:#fff
    style F fill:#533483,color:#fff
    style G fill:#0f3460,color:#fff
```

## Getting Started

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/adityonugrohoid/telecom-digital-twin.git
   cd telecom-digital-twin
   ```

2. Install dependencies with uv:
   ```bash
   uv sync --dev
   ```

   To also install notebook dependencies:
   ```bash
   uv sync --extra notebooks
   ```

## Usage

Run the full pipeline (50,000 users, 2,000 cells, 90 days):

```bash
uv run telecom-digital-twin
```

Fast-dev mode (5,000 users, 7 days, ~90 seconds):

```bash
uv run telecom-digital-twin --fast-dev
```

Custom sizing:

```bash
uv run telecom-digital-twin --n-users 50000 --n-cells 2000 --days 90 --seed 42
```

Verbose debug output (step timing, file paths, record counts):

```bash
uv run telecom-digital-twin --fast-dev --verbose
```

**Key CLI parameters (defaults shown):**

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--seed` | `42` | Global random seed |
| `--n-cells` | `2000` | Cell tower count |
| `--n-users` | `50000` | Subscriber count |
| `--days` | `90` | Simulation window (days) |
| `--mean-sessions-per-day` | `8.0` | Average sessions per user per day |
| `--start-date-local` | `2025-01-01` | Simulation start date |
| `--fast-dev` | off | Sets `--sample-users 5000 --sample-days 7` |
| `--skip-validation` | off | Bypass STEP 07 referential integrity check |

**Sample output (fast-dev mode):**

```text
────────────────── telecom-digital-twin pipeline ──────────────────
[02:18:54] Note: sampling is enabled. Sessions and events reflect the sampled window.
[02:18:55] STEP 02 - Cells done in 0.46s
[02:18:57] STEP 03 - Users done in 1.79s
[02:17:27] STEP 04 - Behavior done in 23.90s
[02:17:34] STEP 05 - Sessions done in 7.47s
[02:18:23] STEP 06 - Events done in 57.37s
[02:18:24] STEP 07 - Validation done in 0.17s
           Pipeline outputs
┏━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━┓
┃ Table            ┃ Rows    ┃ Columns ┃
┡━━━━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━┩
│ users            │ 5000    │ 8       │
│ cells            │ 2000    │ 6       │
│ user_behavior    │ 280775  │ 6       │
│ network_behavior │ 340000  │ 4       │
│ sessions         │ 280775  │ 17      │
│ events           │ 9307    │ 11      │
└──────────────────┴─────────┴─────────┘
Pipeline completed successfully.
```

## Methodology

### Problem Framing

| Attribute | Value |
|-----------|-------|
| Problem Type | Synthetic data generation for downstream ML/analytics |
| Target Variable | None (label-agnostic by design) |
| Primary Metric | KPI realism: R2 ~0.72-0.85 on QoE regression |
| Key Challenge | Causal ordering + referential integrity without real data |

### Generation Approach

| Step | Component | Description |
|------|-----------|-------------|
| 02 | `cells_sdv.py` | SDV-based cell infrastructure with capacity attributes |
| 03 | `users_sdv.py` | Subscriber demographics and plan attributes |
| 04 | `sessions_userdriven.py`, `cell_hourly_kpis.py` | User and network behavior KPIs |
| 05 | `sessions_kpis.py` | QoE derivation with noise injection |
| 06 | `events_congestion.py`, `events_outage.py`, `events_user_session.py` | Sparse causal event injection |
| 07 | Validation gate | FK checks, PK uniqueness, temporal and range bounds |

## Data Engineering

| Attribute | Value |
|-----------|-------|
| Data Source | Fully synthetic (physics-based, no real operator data) |
| Full-run records | ~50k users, ~2k cells, ~280k sessions, ~9k events |
| Storage format | Apache Parquet (columnar, ~60% smaller than CSV) |
| Domain physics | LTE KPI correlation, congestion/outage propagation, handover failure patterns |
| Schema contract | Canonical schema in `docs/STEP_01_schema_design.md`; freeze hashes in `docs/DATASET_CARD.md` |

**Output tables:**

| Table | Location | Contents |
|-------|----------|----------|
| `users` | `data/final/users.parquet` | Demographics, plan attributes (no labels) |
| `cells` | `data/final/cells.parquet` | Infrastructure metadata, capacity |
| `sessions` | `data/final/sessions.parquet` | Derived KPIs and deterministic QoE |
| `events` | `data/final/events.parquet` | Sparse causal signals (congestion, outage, handover) |
| `user_behavior` | `data/intermediate/` | Behavioral distributions (pipeline artifact) |
| `network_behavior` | `data/intermediate/` | Cell load patterns (pipeline artifact) |

## Architectural Decisions

### 1. Parquet over CSV

**Decision:** Apache Parquet enforced for all intermediate and final outputs.

**Reasoning:** CSV has no schema enforcement and is inefficient at scale. Parquet provides columnar compression (~60% I/O reduction), embedded type metadata, and guarantees that a `float32` stays `float32` across every pipeline step and downstream consumer.

### 2. Cascade-based seed propagation

**Decision:** `Seed(Step_N) = F(Seed_global, Step_ID)` for all generators.

**Reasoning:** Global seed alone cannot guarantee bit-exact reproducibility when generators run in different orders or are added incrementally. Deriving per-step seeds deterministically means any run with the same config produces identical parquet files, which makes anomaly debugging and model comparison reproducible.

### 3. Strict-schema generation with referential integrity gate

**Decision:** STEP 07 validates foreign keys, primary key uniqueness, temporal ordering, and KPI/QoE bounds before promoting outputs to `data/final/`.

**Reasoning:** Orphan records (sessions without valid user/cell references) break downstream joins silently. The gatekeeper pattern surfaces integrity violations at generation time rather than letting corrupt data propagate to analysis notebooks.

## Project Structure

```
telecom-digital-twin/
├── src/telecom_digital_twin/
│   ├── cli.py                        # Entry point (telecom-digital-twin command)
│   ├── generators/
│   │   ├── cells_sdv.py              # STEP 02 - Cell infrastructure
│   │   ├── users_sdv.py              # STEP 03 - User population
│   │   ├── sessions_kpis.py          # STEP 05 - KPI/QoE derivation
│   │   ├── events_build.py           # STEP 06 - Event orchestration
│   │   ├── events_congestion.py      # Congestion event generator
│   │   ├── events_outage.py          # Outage event generator
│   │   └── events_user_session.py    # Handover/complaint events
│   └── utils/
│       ├── seeds.py                  # Cascade-based seed derivation
│       └── provinces.py              # Geographic distribution helpers
│
├── notebooks/
│   └── 00_validation.ipynb           # Visual schema and KPI inspection
│
├── docs/
│   ├── STEP_01_schema_design.md      # Canonical schema contract
│   ├── DATASET_CARD.md               # Dataset card and freeze hashes
│   ├── STEPS_OUTLINE.md              # End-to-end pipeline narrative
│   └── CONCEPT.md                    # Design principles
│
├── schemas/
│   └── v1_0.json                     # Machine-readable schema definition
│
├── data/                             # Generated outputs (gitignored)
│   ├── final/                        # Contracted output tables
│   └── intermediate/                 # Pipeline artifacts
│
├── pyproject.toml                    # Package config (uv + hatchling)
└── uv.lock                           # Pinned dependency lock
```

## Related Projects

| Project | Description |
|---------|-------------|
| [telecom-qoe-analytics](https://github.com/adityonugrohoid/telecom-qoe-analytics) | Six-phase EDA-to-ML pipeline on QoE data (XGBoost, LightGBM, SHAP, Isolation Forest) |

## License

This project is licensed under the [MIT License](LICENSE).

## Author

**Adityo Nugroho** ([@adityonugrohoid](https://github.com/adityonugrohoid))
