"""Congestion event generation from cell hourly data."""

from __future__ import annotations

import pandas as pd

ALLOWED_EVENT_TYPES = {"congestion", "outage", "handover_fail", "complaint"}


def _severity_from_max_util(max_util_pct: float) -> int:
    """Map maximum utilization to severity level."""
    if max_util_pct < 90.0:
        return 1
    if max_util_pct < 95.0:
        return 2
    return 3


def generate_congestion_events(cell_hourly: pd.DataFrame) -> pd.DataFrame:
    """Extract congestion episodes per cell from cell_hourly data.
    
    A congestion episode is triggered when utilization >= 85% for >= 2
    consecutive hours. One event is created per episode per cell.
    
    Args:
        cell_hourly: DataFrame with cell_id, hour_ts_utc, utilization_pct_hourly.
        
    Returns:
        DataFrame with congestion event records.
    """
    required = {"cell_id", "hour_ts_utc", "utilization_pct_hourly"}
    missing = required - set(cell_hourly.columns)
    if missing:
        raise ValueError(f"cell_hourly missing required columns: {missing}")

    df = cell_hourly[["cell_id", "hour_ts_utc", "utilization_pct_hourly"]].copy()
    df = df.sort_values(["cell_id", "hour_ts_utc"]).reset_index(drop=True)

    df["is_congested"] = df["utilization_pct_hourly"] >= 85.0

    events = []
    eid = 1

    for cell_id, g in df.groupby("cell_id", sort=False):
        g = g.sort_values("hour_ts_utc").reset_index(drop=True)

        # Identify consecutive runs of congested hours
        prev = g["is_congested"].shift(1, fill_value=False)
        g["run_start"] = g["is_congested"] & (~prev)

        # Assign a run_id by cumulative sum of run_start
        g["run_id"] = g["run_start"].cumsum()

        # Filter congested hours only and aggregate runs
        congested = g[g["is_congested"]].copy()
        if congested.empty:
            continue

        run_agg = (
            congested.groupby("run_id")
            .agg(
                start_ts=("hour_ts_utc", "min"),
                end_ts=("hour_ts_utc", "max"),
                hours=("hour_ts_utc", "count"),
                max_util=("utilization_pct_hourly", "max"),
            )
            .reset_index(drop=True)
        )

        # Keep only episodes >= 2 hours
        run_agg = run_agg[run_agg["hours"] >= 2]
        if run_agg.empty:
            continue

        for _, r in run_agg.iterrows():
            events.append(
                {
                    "event_id": f"E{eid:010d}",
                    "user_id": None,
                    "session_id": None,
                    "event_type": "congestion",
                    "severity": _severity_from_max_util(float(r["max_util"])),
                    "timestamp": pd.to_datetime(r["start_ts"]),
                    # optional debugging columns
                    "cell_id": cell_id,
                    "episode_hours": int(r["hours"]),
                    "episode_max_util": float(r["max_util"]),
                }
            )
            eid += 1

    out = pd.DataFrame(events)

    if not out.empty:
        out["severity"] = out["severity"].astype(int)
        out["timestamp"] = pd.to_datetime(out["timestamp"], utc=False)

    return out
