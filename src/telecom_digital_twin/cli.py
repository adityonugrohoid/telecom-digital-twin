"""Command-line interface for the telecom digital twin simulation."""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from telecom_digital_twin.generators.cell_hourly_kpis import (
    CellHourlyConfig,
    generate_cell_hourly,
)
from telecom_digital_twin.generators.cells_sdv import (
    make_cells_prototype,
    synthesize_cells,
)
from telecom_digital_twin.generators.events_build import (
    build_events,
    write_events_parquet,
)
from telecom_digital_twin.generators.sessions_kpis import (
    SessionKpiConfig,
    generate_session_kpis,
)
from telecom_digital_twin.generators.sessions_userdriven import (
    SessionGenConfig,
    generate_sessions_userdriven,
)
from telecom_digital_twin.generators.users_sdv import (
    make_users_prototype,
    synthesize_users,
)
from telecom_digital_twin.utils.provinces import (
    load_zones,
    build_province_lookup,
)
from telecom_digital_twin.utils.seeds import set_global_seed

try:
    from rich.console import Console
    from rich.progress import (
        BarColumn,
        Progress,
        SpinnerColumn,
        TextColumn,
        TimeElapsedColumn,
    )
    from rich.table import Table

    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False


@dataclass(frozen=True)
class PipelineConfig:
    seed: int
    n_cells: int
    n_cells_proto: int
    n_users: int
    n_users_proto: int
    days: int
    mean_sessions_per_day: float
    dispersion_k: float
    start_date_local: str
    sample_users: int | None
    sample_days: int | None
    skip_validation: bool
    verbose: bool


def parse_args() -> PipelineConfig:
    parser = argparse.ArgumentParser(
        description="Run the full telecom-digital-twin pipeline (Steps 02-07).",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-cells", type=int, default=2000)
    parser.add_argument("--n-cells-proto", type=int, default=500)
    parser.add_argument("--n-users", type=int, default=50000)
    parser.add_argument("--n-users-proto", type=int, default=5000)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--mean-sessions-per-day", type=float, default=8.0)
    parser.add_argument("--dispersion-k", type=float, default=2.0)
    parser.add_argument("--start-date-local", type=str, default="2025-01-01")
    parser.add_argument("--sample-users", type=int, default=None)
    parser.add_argument("--sample-days", type=int, default=None)
    parser.add_argument(
        "--fast-dev",
        action="store_true",
        help="Use fast-dev sampling (5k users, 7 days).",
    )
    parser.add_argument("--skip-validation", action="store_true")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed debug output during pipeline execution.",
    )

    args = parser.parse_args()

    sample_users = args.sample_users
    sample_days = args.sample_days
    n_users = args.n_users
    n_users_proto = args.n_users_proto
    
    if args.fast_dev:
        if sample_users is None:
            sample_users = 5000
        if sample_days is None:
            sample_days = 7
        # Optimize: generate only the users we need for fast-dev
        if n_users > sample_users:
            n_users = sample_users
        if n_users_proto > sample_users:
            n_users_proto = min(sample_users, 1000)  # Cap prototype at 1000 for fast-dev

    return PipelineConfig(
        seed=args.seed,
        n_cells=args.n_cells,
        n_cells_proto=args.n_cells_proto,
        n_users=n_users,
        n_users_proto=n_users_proto,
        days=args.days,
        mean_sessions_per_day=args.mean_sessions_per_day,
        dispersion_k=args.dispersion_k,
        start_date_local=args.start_date_local,
        sample_users=sample_users,
        sample_days=sample_days,
        skip_validation=args.skip_validation,
        verbose=args.verbose,
    )


def parse_utc_offset_hours(offset: str) -> int:
    match = re.match(r"UTC([+-])(\d{2}):(\d{2})", offset)
    if not match:
        raise ValueError(f"Invalid UTC offset format: {offset}")
    sign = 1 if match.group(1) == "+" else -1
    hours = int(match.group(2))
    minutes = int(match.group(3))
    if minutes != 0:
        raise ValueError(f"Minute offsets not supported: {offset}")
    return sign * hours


def load_geo(project_root: Path) -> tuple[list[str], dict[str, str], dict[str, int]]:
    # Look for PROVINCES.json in data/input
    input_dir = project_root / "data" / "input"
    provinces_path = input_dir / "PROVINCES.json"
    
    if not provinces_path.exists():
        raise FileNotFoundError(f"PROVINCES.json not found at {provinces_path}")
        
    zones = load_zones(provinces_path)
    all_provinces, province_to_zone = build_province_lookup(zones)
    zone_to_utc_offset_hours = {
        abbr: parse_utc_offset_hours(zone.utc_offset)
        for abbr, zone in zones.items()
    }
    return all_provinces, province_to_zone, zone_to_utc_offset_hours


def validate_outputs(
    users: pd.DataFrame,
    cells: pd.DataFrame,
    sessions: pd.DataFrame,
    events: pd.DataFrame,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    def warn(condition: bool, message: str) -> None:
        if not condition:
            warnings.append(message)

    def check_columns(df: pd.DataFrame, required: list[str], table: str) -> None:
        missing = sorted(set(required) - set(df.columns))
        require(not missing, f"{table}: missing columns: {missing}")

    def check_no_nulls(df: pd.DataFrame, cols: list[str], table: str) -> None:
        for col in cols:
            if col not in df.columns:
                continue
            require(not df[col].isna().any(), f"{table}: column '{col}' has nulls")

    def check_unique(df: pd.DataFrame, cols: list[str], table: str) -> None:
        if any(col not in df.columns for col in cols):
            return
        dup = df.duplicated(subset=cols).any()
        require(not dup, f"{table}: duplicate values for {cols}")

    def check_range(
        df: pd.DataFrame, col: str, lo: float | None, hi: float | None, table: str
    ) -> None:
        if col not in df.columns:
            return
        s = df[col].dropna()
        if lo is not None:
            require((s >= lo).all(), f"{table}: '{col}' has values below {lo}")
        if hi is not None:
            require((s <= hi).all(), f"{table}: '{col}' has values above {hi}")

    users_required = [
        "user_id",
        "home_province",
        "zone",
        "segment",
        "plan_type",
        "device_class",
        "tenure_days",
        "arpu",
    ]
    cells_required = [
        "cell_id",
        "province",
        "zone",
        "band",
        "bandwidth_mhz",
        "backhaul_capacity_mbps",
    ]
    sessions_required = [
        "session_id",
        "user_id",
        "cell_id",
        "timestamp_start",
        "duration_sec",
        "app_type",
        "utilization_pct_hourly",
        "congestion_flag",
        "bandwidth_mhz",
        "dl_throughput_mbps",
        "ul_throughput_mbps",
        "latency_ms",
        "jitter_ms",
        "packet_loss_pct",
        "buffering_ratio",
        "qoe_score",
    ]
    events_required = [
        "event_id",
        "event_type",
        "severity",
        "timestamp",
        "user_id",
        "session_id",
    ]

    check_columns(users, users_required, "users")
    check_columns(cells, cells_required, "cells")
    check_columns(sessions, sessions_required, "sessions")
    check_columns(events, events_required, "events")

    check_no_nulls(
        users,
        ["user_id", "home_province", "zone", "plan_type", "device_class"],
        "users",
    )
    check_no_nulls(
        cells,
        [
            "cell_id",
            "province",
            "zone",
            "band",
            "bandwidth_mhz",
            "backhaul_capacity_mbps",
        ],
        "cells",
    )
    check_no_nulls(
        sessions,
        ["session_id", "user_id", "cell_id", "timestamp_start", "duration_sec"],
        "sessions",
    )
    check_no_nulls(
        events, ["event_id", "event_type", "severity", "timestamp"], "events"
    )

    check_unique(users, ["user_id"], "users")
    check_unique(cells, ["cell_id"], "cells")
    check_unique(sessions, ["session_id"], "sessions")
    check_unique(events, ["event_id"], "events")

    if "user_id" in sessions.columns:
        orphan_users = ~sessions["user_id"].isin(users["user_id"])
        require(
            not orphan_users.any(),
            f"sessions: {orphan_users.sum()} user_id values not in users",
        )

    if "cell_id" in sessions.columns:
        orphan_cells = ~sessions["cell_id"].isin(cells["cell_id"])
        require(
            not orphan_cells.any(),
            f"sessions: {orphan_cells.sum()} cell_id values not in cells",
        )

    if "user_id" in events.columns:
        ev_user = events["user_id"].dropna()
        if len(ev_user) > 0:
            missing_users = ~ev_user.isin(users["user_id"])
            require(
                not missing_users.any(),
                f"events: {missing_users.sum()} user_id values not in users",
            )

    if "session_id" in events.columns:
        ev_session = events["session_id"].dropna()
        if len(ev_session) > 0:
            missing_sessions = ~ev_session.isin(sessions["session_id"])
            require(
                not missing_sessions.any(),
                f"events: {missing_sessions.sum()} session_id values not in sessions",
            )

    sessions["timestamp_start"] = pd.to_datetime(
        sessions["timestamp_start"], utc=True, errors="coerce"
    )
    require(
        not sessions["timestamp_start"].isna().any(),
        "sessions: timestamp_start contains invalid datetimes",
    )
    require(
        (sessions["duration_sec"] > 0).all(), "sessions: duration_sec must be positive"
    )

    session_end = sessions["timestamp_start"] + pd.to_timedelta(
        sessions["duration_sec"], unit="s"
    )
    window_start = sessions["timestamp_start"].min()
    window_end = session_end.max()

    require(
        (session_end >= sessions["timestamp_start"]).all(),
        "sessions: derived end earlier than start",
    )
    if window_start is not None and window_end is not None:
        in_window = sessions["timestamp_start"].between(
            window_start, window_end, inclusive="both"
        )
        require(in_window.all(), "sessions: start outside window")

    events["timestamp"] = pd.to_datetime(events["timestamp"], utc=True, errors="coerce")
    require(
        not events["timestamp"].isna().any(),
        "events: timestamp contains invalid datetimes",
    )
    if window_start is not None and window_end is not None:
        in_window = events["timestamp"].between(
            window_start, window_end, inclusive="both"
        )
        require(in_window.all(), "events: timestamp outside session window")

    for col in ("episode_hours", "duration_min"):
        if col in events.columns:
            require(
                (events[col].dropna() >= 0).all(), f"events: {col} must be non-negative"
            )

    check_range(sessions, "utilization_pct_hourly", 0.0, 100.0, "sessions")
    check_range(sessions, "dl_throughput_mbps", 0.0, None, "sessions")
    check_range(sessions, "ul_throughput_mbps", 0.0, None, "sessions")
    check_range(sessions, "latency_ms", 0.0, None, "sessions")
    check_range(sessions, "jitter_ms", 0.0, None, "sessions")
    check_range(sessions, "packet_loss_pct", 0.0, 100.0, "sessions")
    check_range(sessions, "buffering_ratio", 0.0, 1.0, "sessions")
    check_range(sessions, "qoe_score", 1.0, 5.0, "sessions")
    check_range(events, "severity", 1, 3, "events")

    window_days = None
    if window_start is not None and window_end is not None:
        window_days = int((window_end - window_start).days) + 1
        warn(
            80 <= window_days <= 100,
            f"sessions: window length is {window_days} days (expected ~90)",
        )

    return errors, warnings


def run_pipeline(cfg: PipelineConfig) -> int:
    # Resolve project root from this file location:
    # src/telecom_digital_twin/cli.py -> ../../.. -> project root
    project_root = Path(__file__).resolve().parent.parent.parent
    data_dir = project_root / "data"
    final_dir = data_dir / "final"
    inter_dir = data_dir / "intermediate"
    final_dir.mkdir(parents=True, exist_ok=True)
    inter_dir.mkdir(parents=True, exist_ok=True)

    set_global_seed(cfg.seed)

    console = Console() if RICH_AVAILABLE else None

    try:
        all_provinces, province_to_zone, zone_to_utc_offset_hours = load_geo(project_root)
    except FileNotFoundError as e:
        if console:
            console.print(f"[red]Configuration Error:[/red] {e}")
        else:
            print(f"Configuration Error: {e}")
        return 1

    def log(msg: str) -> None:
        if console:
            console.log(msg)
        else:
            print(msg)
    
    def debug(msg: str) -> None:
        """Print debug message only if verbose is enabled."""
        if cfg.verbose:
            if console:
                console.print(f"[dim]{msg}[/dim]")
            else:
                print(f"[DEBUG] {msg}")

    if cfg.verbose:
        debug(f"Pipeline configuration:")
        debug(f"  seed: {cfg.seed}")
        debug(f"  n_cells: {cfg.n_cells} (proto: {cfg.n_cells_proto})")
        debug(f"  n_users: {cfg.n_users} (proto: {cfg.n_users_proto})")
        debug(f"  days: {cfg.days}")
        debug(f"  sample_users: {cfg.sample_users}")
        debug(f"  sample_days: {cfg.sample_days}")
        debug(f"  mean_sessions_per_day: {cfg.mean_sessions_per_day}")
        debug(f"  start_date_local: {cfg.start_date_local}")

    if cfg.sample_users is not None or cfg.sample_days is not None:
        log("Note: sampling is enabled. Sessions and events reflect the sampled window.")

    steps = [
        "STEP 02 - Cells",
        "STEP 03 - Users",
        "STEP 04 - Behavior",
        "STEP 05 - Sessions",
        "STEP 06 - Events",
    ]
    if not cfg.skip_validation:
        steps.append("STEP 07 - Validation")

    if console:
        console.rule("telecom-digital-twin pipeline")
        progress = Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            BarColumn(),
            TimeElapsedColumn(),
            console=console,
        )
        progress.start()
        task = progress.add_task("Starting", total=len(steps))
    else:
        progress = None
        task = None

    def step(label: str, fn):
        if progress:
            progress.update(task, description=label)
        else:
            print(f"== {label} ==")
        start = time.time()
        result = fn()
        elapsed = time.time() - start
        if progress:
            progress.advance(task)
        log(f"{label} done in {elapsed:.2f}s")
        return result

    def finalize_progress():
        if progress:
            progress.stop()

    try:
        def run_cells():
            debug(f"Generating {cfg.n_cells_proto} prototype cells...")
            proto = make_cells_prototype(
                n=cfg.n_cells_proto,
                provinces=all_provinces,
                province_to_zone=province_to_zone,
                seed=cfg.seed,
            )
            debug(f"Synthesizing {cfg.n_cells} cells from prototype...")
            cells = synthesize_cells(
                proto,
                num_rows=cfg.n_cells,
                province_to_zone=province_to_zone,
                seed=cfg.seed,
            )
            cells.to_parquet(final_dir / "cells.parquet", index=False)
            debug(f"Generated {len(cells)} cells, saved to {final_dir / 'cells.parquet'}")
            return cells

        cells = step("STEP 02 - Cells", run_cells)

        def run_users():
            debug(f"Generating {cfg.n_users_proto} prototype users...")
            proto = make_users_prototype(
                n=cfg.n_users_proto,
                provinces=all_provinces,
                province_to_zone=province_to_zone,
                seed=cfg.seed,
            )
            debug(f"Synthesizing {cfg.n_users} users from prototype...")
            users = synthesize_users(
                proto,
                num_rows=cfg.n_users,
                province_to_zone=province_to_zone,
                seed=cfg.seed,
            )
            users.to_parquet(final_dir / "users.parquet", index=False)
            debug(f"Generated {len(users)} users, saved to {final_dir / 'users.parquet'}")
            if cfg.sample_users is not None:
                debug(f"Note: Will sample {cfg.sample_users} users for sessions (from {len(users)} total)")
            return users

        users = step("STEP 03 - Users", run_users)

        def run_behavior():
            users_for_sessions = users
            if cfg.sample_users is not None:
                n = min(cfg.sample_users, len(users))
                debug(f"Sampling {n} users from {len(users)} total users...")
                users_for_sessions = users.sample(
                    n=n, random_state=cfg.seed
                ).reset_index(drop=True)
                debug(f"Sampled users: {len(users_for_sessions)}")

            days = cfg.sample_days if cfg.sample_days is not None else cfg.days
            debug(f"Generating sessions for {days} days...")
            sess_cfg = SessionGenConfig(
                days=days,
                mean_sessions_per_day=cfg.mean_sessions_per_day,
                dispersion_k=cfg.dispersion_k,
                seed=cfg.seed,
            )
            sessions = generate_sessions_userdriven(
                users=users_for_sessions,
                cells=cells,
                province_to_zone=province_to_zone,
                zone_to_utc_offset_hours=zone_to_utc_offset_hours,
                start_date_local=cfg.start_date_local,
                cfg=sess_cfg,
            )
            debug(f"Generated {len(sessions)} sessions")

            debug("Generating cell hourly KPIs...")
            cell_cfg = CellHourlyConfig(seed=cfg.seed)
            network_behavior = generate_cell_hourly(
                cells=cells,
                sessions_raw=sessions,
                users=users_for_sessions,
                province_to_zone=province_to_zone,
                zone_to_utc_offset_hours=zone_to_utc_offset_hours,
                cfg=cell_cfg,
            )
            debug(f"Generated {len(network_behavior)} cell-hourly records")

            sessions.to_parquet(inter_dir / "user_behavior.parquet", index=False)
            network_behavior.to_parquet(
                inter_dir / "network_behavior.parquet", index=False
            )
            debug(f"Saved intermediate files to {inter_dir}")
            return sessions, network_behavior

        sessions_raw, network_behavior = step("STEP 04 - Behavior", run_behavior)

        def run_sessions():
            debug("Generating session KPIs (throughput, latency, QoE, etc.)...")
            kpi_cfg = SessionKpiConfig(seed=cfg.seed)
            debug(f"SessionKpiConfig: alpha={kpi_cfg.alpha}, qoe_noise_sigma={kpi_cfg.qoe_noise_sigma}")
            sessions = generate_session_kpis(
                sessions_raw=sessions_raw,
                cells=cells,
                cell_hourly=network_behavior,
                users=users,
                cfg=kpi_cfg,
            )
            debug(f"Generated KPIs for {len(sessions)} sessions")
            sessions.to_parquet(final_dir / "sessions.parquet", index=False)
            debug(f"Saved sessions to {final_dir / 'sessions.parquet'}")
            return sessions

        sessions = step("STEP 05 - Sessions", run_sessions)

        def run_events():
            debug("Generating events (congestion, outage, handover failures, complaints)...")
            events = build_events(
                users=users,
                sessions_kpis=sessions,
                cell_hourly=network_behavior,
                province_to_zone=province_to_zone,
                zone_to_utc_offset_hours=zone_to_utc_offset_hours,
                seed=cfg.seed,
            )
            debug(f"Generated {len(events)} events")
            if cfg.verbose and len(events) > 0:
                event_counts = events["event_type"].value_counts()
                for event_type, count in event_counts.items():
                    debug(f"  {event_type}: {count}")
            write_events_parquet(events, final_dir / "events.parquet")
            debug(f"Saved events to {final_dir / 'events.parquet'}")
            return events

        events = step("STEP 06 - Events", run_events)

        errors: list[str] = []
        warnings: list[str] = []
        if not cfg.skip_validation:

            def run_validation():
                return validate_outputs(users, cells, sessions, events)

            errors, warnings = step("STEP 07 - Validation", run_validation)

        finalize_progress()

        if console:
            table = Table(title="Pipeline outputs")
            table.add_column("Table")
            table.add_column("Rows")
            table.add_column("Columns")
            table.add_row("users", str(len(users)), str(users.shape[1]))
            table.add_row("cells", str(len(cells)), str(cells.shape[1]))
            table.add_row(
                "user_behavior", str(len(sessions_raw)), str(sessions_raw.shape[1])
            )
            table.add_row(
                "network_behavior",
                str(len(network_behavior)),
                str(network_behavior.shape[1]),
            )
            table.add_row("sessions", str(len(sessions)), str(sessions.shape[1]))
            table.add_row("events", str(len(events)), str(events.shape[1]))
            console.print(table)
        else:
            print("Outputs:")
            print(f"  users: {users.shape}")
            print(f"  cells: {cells.shape}")
            print(f"  user_behavior: {sessions_raw.shape}")
            print(f"  network_behavior: {network_behavior.shape}")
            print(f"  sessions: {sessions.shape}")
            print(f"  events: {events.shape}")

        if warnings:
            warn_msg = "\n".join(f"- {w}" for w in warnings)
            log(f"Warnings:\n{warn_msg}")
        if errors:
            err_msg = "\n".join(f"- {e}" for e in errors)
            log(f"Errors:\n{err_msg}")
            return 1

        log("Pipeline completed successfully.")
        return 0
    except Exception as exc:
        finalize_progress()
        if console:
            console.print(f"[red]Pipeline failed:[/red] {exc}")
        else:
            print(f"Pipeline failed: {exc}")
        # Re-raise to see traceback in dev
        raise exc


def main() -> None:
    cfg = parse_args()
    exit_code = run_pipeline(cfg)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
