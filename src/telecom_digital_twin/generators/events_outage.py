"""Outage event generation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class OutageConfig:
    """Configuration for outage event generation.
    
    Attributes:
        seed: Random seed for reproducibility.
        wib_min: Minimum outage episodes per day in WIB zone.
        wib_max: Maximum outage episodes per day in WIB zone.
        wita_min: Minimum outage episodes per day in WITA zone.
        wita_max: Maximum outage episodes per day in WITA zone.
        wit_min: Minimum outage episodes per day in WIT zone.
        wit_max: Maximum outage episodes per day in WIT zone.
        dur_min: Minimum outage duration in minutes.
        dur_max: Maximum outage duration in minutes.
    """
    seed: int = 42
    wib_min: int = 2
    wib_max: int = 4
    wita_min: int = 1
    wita_max: int = 3
    wit_min: int = 0
    wit_max: int = 2
    dur_min: int = 10
    dur_max: int = 180


def _severity_from_duration_min(duration_min: int) -> int:
    """Map outage duration to severity level."""
    if duration_min < 30:
        return 1
    if duration_min <= 90:
        return 2
    return 3


def generate_outage_events(
    sessions_kpis: pd.DataFrame,
    users: pd.DataFrame,
    province_to_zone: dict[str, str],
    zone_to_utc_offset_hours: dict[str, int],
    cfg: OutageConfig = OutageConfig(),
) -> pd.DataFrame:
    """Generate zone-scoped outage episodes within the session time span.
    
    Outages are network-wide, so session_id is null.
    
    Args:
        sessions_kpis: Session KPI DataFrame for time span extraction.
        users: User DataFrame (unused but kept for API consistency).
        province_to_zone: Mapping from province to timezone zone.
        zone_to_utc_offset_hours: Mapping from zone to UTC offset hours.
        cfg: Outage configuration.
        
    Returns:
        DataFrame with outage event records.
    """
    rng = np.random.default_rng(cfg.seed)

    # Determine time range from sessions (UTC window)
    ts_start = pd.to_datetime(sessions_kpis["timestamp_start"])
    ts_min = ts_start.min()
    ts_max = ts_start.max()
    if "duration_sec" in sessions_kpis.columns:
        duration = pd.to_numeric(sessions_kpis["duration_sec"], errors="coerce").fillna(0)
        ts_end = ts_start + pd.to_timedelta(duration, unit="s")
        ts_max = max(ts_max, ts_end.max())

    # Build list of UTC days covered
    days = pd.date_range(ts_min.normalize(), ts_max.normalize(), freq="D")

    zone_episode_ranges = {
        "WIB": (cfg.wib_min, cfg.wib_max),
        "WITA": (cfg.wita_min, cfg.wita_max),
        "WIT": (cfg.wit_min, cfg.wit_max),
    }

    events = []
    eid = 1

    for day in days:
        for zone, (mn, mx) in zone_episode_ranges.items():
            n = int(rng.integers(mn, mx + 1))
            for _ in range(n):
                # sample a local-time start (more likely during busy hours)
                if rng.random() < 0.35:
                    center_h, spread_h = 8, 2
                else:
                    center_h, spread_h = 20, 3

                start_local_h = int(np.clip(rng.normal(loc=center_h, scale=spread_h), 0, 23))
                start_local_m = int(rng.integers(0, 60))

                # Construct local datetime, then convert to UTC using zone offset
                start_local = pd.Timestamp(day.date()) + pd.Timedelta(hours=start_local_h, minutes=start_local_m)
                offset_h = zone_to_utc_offset_hours[zone]
                start_utc = start_local - pd.Timedelta(hours=offset_h)

                duration_min = int(rng.integers(cfg.dur_min, cfg.dur_max + 1))
                severity = _severity_from_duration_min(duration_min)

                events.append(
                    {
                        "event_id": f"EOT{eid:010d}",
                        "user_id": None,
                        "session_id": None,
                        "event_type": "outage",
                        "severity": int(severity),
                        "timestamp": start_utc,
                        # optional debug
                        "zone": zone,
                        "duration_min": int(duration_min),
                    }
                )
                eid += 1

    out = pd.DataFrame(events)
    if out.empty:
        return out

    out["timestamp"] = pd.to_datetime(out["timestamp"])
    in_window = out["timestamp"].between(ts_min, ts_max, inclusive="both")
    return out.loc[in_window].reset_index(drop=True)
