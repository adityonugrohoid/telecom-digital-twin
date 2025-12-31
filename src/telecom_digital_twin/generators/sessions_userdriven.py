"""User-driven session generation with zone-aware timestamps."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from telecom_digital_twin.utils.seeds import set_global_seed

APP_TYPES = ["video", "browsing", "gaming", "voice_over_lte"]


def _resolve_user_zones(
    users: pd.DataFrame,
    province_to_zone: dict[str, str],
) -> np.ndarray:
    """Resolve user timezone zones from explicit zone column or province mapping."""
    if "zone" in users.columns:
        zones = users["zone"].astype(str)
    else:
        province_col = None
        for col in ("home_province", "region", "province"):
            if col in users.columns:
                province_col = col
                break
        if province_col is None:
            raise ValueError("Users must include 'zone' or a province column.")
        zones = users[province_col].map(province_to_zone)
        if zones.isna().any():
            missing = users.loc[zones.isna(), province_col].unique()[:10]
            raise ValueError(f"Missing zone mapping for provinces: {missing}")
    return zones.to_numpy()


def _build_cell_pool_by_zone(cells: pd.DataFrame) -> dict[str, np.ndarray] | None:
    """Build cell ID pools grouped by timezone zone."""
    if "zone" not in cells.columns:
        return None
    pools = {
        str(zone): group["cell_id"].to_numpy()
        for zone, group in cells.groupby("zone", sort=False)
    }
    return pools


@dataclass(frozen=True)
class SessionGenConfig:
    """Configuration for session generation.
    
    Attributes:
        days: Number of days to simulate.
        mean_sessions_per_day: Average sessions per user per day.
        dispersion_k: Negative binomial dispersion parameter.
        seed: Random seed for reproducibility.
    """
    days: int = 90
    mean_sessions_per_day: float = 8.0
    dispersion_k: float = 2.0
    seed: int = 42


def _neg_binomial(mu: float, k: float, size: int, rng: np.random.Generator) -> np.ndarray:
    """Sample from negative binomial using mean/dispersion parameterization."""
    p = k / (k + mu)
    n = k
    return rng.negative_binomial(n=n, p=p, size=size)


def _app_probs(device_class: str) -> np.ndarray:
    """Get app type probabilities based on device class."""
    # base: video 0.40, browsing 0.35, gaming 0.15, volte 0.10
    p = np.array([0.40, 0.35, 0.15, 0.10], dtype=float)
    if device_class == "high":
        p += np.array([0.05, -0.10, 0.05, 0.00])
    elif device_class == "low":
        p += np.array([-0.05, 0.05, 0.00, 0.00])
    p = np.clip(p, 0.01, 0.97)
    p = p / p.sum()
    return p


def _duration_sec(app_type: str, rng: np.random.Generator) -> int:
    """Sample session duration based on app type."""
    # lognormal parameters chosen to hit approximate medians
    if app_type == "video":
        median = 600
        sigma = 0.9
    elif app_type == "gaming":
        median = 900
        sigma = 0.8
    elif app_type == "browsing":
        median = 120
        sigma = 0.7
    else:  # voice_over_lte
        median = 180
        sigma = 0.6

    mu = np.log(median)  # lognormal median = exp(mu)
    val = rng.lognormal(mean=mu, sigma=sigma)
    return int(np.clip(val, 5, 7200))


def _sample_local_seconds_in_day(rng: np.random.Generator) -> int:
    """Sample time of day with morning/evening peak mixture."""
    # mixture: morning peak (08:00) and evening peak (20:00)
    if rng.random() < 0.35:
        center = 8 * 3600
        spread = 2 * 3600
    else:
        center = 20 * 3600
        spread = 3 * 3600
    sec = int(rng.normal(loc=center, scale=spread))
    return int(np.clip(sec, 0, 86399))


def generate_sessions_userdriven(
    users: pd.DataFrame,
    cells: pd.DataFrame,
    province_to_zone: dict[str, str],
    zone_to_utc_offset_hours: dict[str, int],
    start_date_local: str = "2025-01-01",
    cfg: SessionGenConfig = SessionGenConfig(),
) -> pd.DataFrame:
    """Generate sessions with keys + time + context fields.
    
    KPI fields are NOT generated here (handled by sessions_kpis module).
    
    Args:
        users: DataFrame of user data.
        cells: DataFrame of cell tower data.
        province_to_zone: Mapping from province to timezone zone.
        zone_to_utc_offset_hours: Mapping from zone to UTC offset hours.
        start_date_local: Start date for session generation (local time).
        cfg: Session generation configuration.
        
    Returns:
        DataFrame with session data (without KPI fields).
    """
    set_global_seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)

    # Prepare cell pool
    cell_ids = cells["cell_id"].to_numpy()
    cell_pool_by_zone = _build_cell_pool_by_zone(cells)

    # Precompute zone per user (prefer explicit zone column)
    user_zones = _resolve_user_zones(users, province_to_zone)

    start_date = datetime.fromisoformat(start_date_local)
    local_days = [start_date + timedelta(days=d) for d in range(cfg.days)]

    user_ids = users["user_id"].to_numpy()
    device_classes = users["device_class"].to_numpy()
    app_probs_by_device = {d: _app_probs(d) for d in np.unique(device_classes)}

    offsets = []
    for z in user_zones:
        if z not in zone_to_utc_offset_hours:
            raise ValueError(f"Missing UTC offset for zone: {z}")
        offsets.append(zone_to_utc_offset_hours[z])
    offsets = np.array(offsets, dtype=int)

    rows = []
    session_counter = 1

    # Iterate users, day loop inside
    for idx in range(len(user_ids)):
        uid = user_ids[idx]
        device = device_classes[idx]
        zone = user_zones[idx]
        utc_offset_h = int(offsets[idx])

        if cell_pool_by_zone is None:
            zone_cells = cell_ids
        else:
            zone_cells = cell_pool_by_zone.get(str(zone), cell_ids)
            if len(zone_cells) == 0:
                zone_cells = cell_ids

        n_sessions_per_day = _neg_binomial(cfg.mean_sessions_per_day, cfg.dispersion_k, cfg.days, rng)
        for d, n_sessions in enumerate(n_sessions_per_day):
            if n_sessions <= 0:
                continue
            day_local = local_days[d]

            for _ in range(int(n_sessions)):
                app = rng.choice(APP_TYPES, p=app_probs_by_device[device])
                dur = _duration_sec(app, rng)

                sec_in_day = _sample_local_seconds_in_day(rng)
                ts_local = day_local + timedelta(seconds=sec_in_day)
                ts_utc = ts_local - timedelta(hours=utc_offset_h)

                cid = rng.choice(zone_cells)

                rows.append({
                    "session_id": f"S{session_counter:09d}",
                    "user_id": uid,
                    "cell_id": cid,
                    "timestamp_start": ts_utc,
                    "duration_sec": dur,
                    "app_type": app,
                })
                session_counter += 1

    sessions = pd.DataFrame(rows)
    return sessions
