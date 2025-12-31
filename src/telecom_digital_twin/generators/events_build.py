"""Event aggregation and output utilities."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from telecom_digital_twin.generators.events_congestion import generate_congestion_events
from telecom_digital_twin.generators.events_outage import generate_outage_events, OutageConfig
from telecom_digital_twin.generators.events_user_session import (
    generate_handover_fail_events,
    generate_complaint_events,
)


ALLOWED_EVENT_TYPES = {"complaint", "outage", "congestion", "handover_fail"}


def build_events(
    users: pd.DataFrame,
    sessions_kpis: pd.DataFrame,
    cell_hourly: pd.DataFrame,
    province_to_zone: dict[str, str],
    zone_to_utc_offset_hours: dict[str, int],
    seed: int = 42,
) -> pd.DataFrame:
    """Build all event types and combine into a single DataFrame.
    
    Generates congestion, outage, handover failure, and complaint events,
    then canonicalizes the output schema.
    
    Args:
        users: User DataFrame.
        sessions_kpis: Session KPI DataFrame.
        cell_hourly: Cell hourly utilization DataFrame.
        province_to_zone: Mapping from province to timezone zone.
        zone_to_utc_offset_hours: Mapping from zone to UTC offset hours.
        seed: Random seed for reproducibility.
        
    Returns:
        Combined events DataFrame with canonical schema.
    """
    cong = generate_congestion_events(cell_hourly)
    outg = generate_outage_events(
        sessions_kpis=sessions_kpis,
        users=users,
        province_to_zone=province_to_zone,
        zone_to_utc_offset_hours=zone_to_utc_offset_hours,
        cfg=OutageConfig(seed=seed),
    )
    hof = generate_handover_fail_events(sessions_kpis, seed=seed, target_rate=0.005)
    comp = generate_complaint_events(sessions_kpis)

    events = pd.concat([cong, outg, hof, comp], ignore_index=True)
    
    # ----------------------------
    # Canonicalize columns
    # ----------------------------
    # 1) Normalize timestamp
    events["timestamp"] = pd.to_datetime(events["timestamp"])

    # Ensure missing IDs are proper NA (not Python None)
    events["user_id"] = events["user_id"].astype("string")
    events["session_id"] = events["session_id"].astype("string")

    # 2) If any "user_id*" variants exist, collapse to a single canonical user_id
    user_candidates = [c for c in ["user_id", "user_id_y", "user_id_sess", "user_id_x", "user_id_event"] if c in events.columns]
    if "user_id" not in events.columns and user_candidates:
        events["user_id"] = None

    if user_candidates:
        # Fill user_id from other variants only when user_id is null
        for c in user_candidates:
            if c == "user_id":
                continue
            events["user_id"] = events["user_id"].where(events["user_id"].notna(), events[c])

        # Drop non-canonical variants
        drop_variants = [c for c in ["user_id_x", "user_id_y", "user_id_event", "user_id_sess"] if c in events.columns]
        if drop_variants:
            events = events.drop(columns=drop_variants)

    # 3) Enforce core schema columns exist
    required_cols = ["event_id", "user_id", "session_id", "event_type", "severity", "timestamp"]
    missing = set(required_cols) - set(events.columns)
    if missing:
        raise ValueError(f"Events missing required cols: {missing}")

    # 4) Normalize types
    events["event_type"] = events["event_type"].astype(str)
    events["severity"] = events["severity"].astype(int)

    # 5) Validate domains
    if not events["event_type"].isin(ALLOWED_EVENT_TYPES).all():
        bad = events.loc[~events["event_type"].isin(ALLOWED_EVENT_TYPES), "event_type"].unique()
        raise ValueError(f"Invalid event_type values: {bad}")
    if not events["severity"].isin([1, 2, 3]).all():
        raise ValueError("severity contains values outside {1,2,3}")

    # 6) Optional: keep a controlled set of debug columns
    debug_cols = [c for c in ["cell_id", "episode_hours", "episode_max_util", "zone", "duration_min"] if c in events.columns]
    keep_cols = required_cols + debug_cols
    events = events[keep_cols].copy()

    # 7) Sort for readability
    events = events.sort_values(["timestamp", "event_type"]).reset_index(drop=True)

    return events


def write_events_parquet(events: pd.DataFrame, out_path: str | Path) -> None:
    """Write events DataFrame to Parquet file.
    
    Args:
        events: Events DataFrame to write.
        out_path: Output file path.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    events.to_parquet(out_path, index=False)
