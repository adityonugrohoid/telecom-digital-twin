"""Cell-level hourly KPI generation with diurnal patterns."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from telecom_digital_twin.utils.seeds import set_global_seed


@dataclass(frozen=True)
class CellHourlyConfig:
    """Configuration for cell hourly KPI generation.
    
    Attributes:
        seed: Random seed for reproducibility.
        days: Number of days (used for alignment).
        start_date_utc: Start date in UTC.
        noise_sigma: Utilization noise standard deviation.
        drift_sigma_daily: Daily drift standard deviation.
        persistence_boost: Extra utilization when already congested.
        congestion_threshold_pct: Threshold for congestion flag (%).
    """
    seed: int = 42
    days: int = 14
    start_date_utc: str = "2024-12-31"
    noise_sigma: float = 0.08
    drift_sigma_daily: float = 0.015
    persistence_boost: float = 0.08
    congestion_threshold_pct: float = 85.0


def _gaussian(h: np.ndarray, mu: float, sigma: float) -> np.ndarray:
    """Gaussian kernel for diurnal curve."""
    return np.exp(-0.5 * ((h - mu) / sigma) ** 2)


def diurnal_curve_local_hour(local_hour: np.ndarray) -> np.ndarray:
    """Compute diurnal utilization curve with morning and evening peaks.
    
    Args:
        local_hour: Array of local hour values (0-23).
        
    Returns:
        Normalized diurnal curve values in [0, 1].
    """
    morning = _gaussian(local_hour, mu=8.0, sigma=2.0)
    evening = _gaussian(local_hour, mu=20.0, sigma=3.0)
    d = 0.35 * morning + 0.65 * evening
    d = (d - d.min()) / (d.max() - d.min() + 1e-9)
    return d


def _resolve_user_offsets(
    users: pd.DataFrame,
    province_to_zone: dict[str, str],
    zone_to_utc_offset_hours: dict[str, int],
) -> pd.DataFrame:
    """Resolve UTC offsets for each user based on their zone."""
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

    offsets = zones.map(zone_to_utc_offset_hours)
    if offsets.isna().any():
        missing = zones.loc[offsets.isna()].unique()[:10]
        raise ValueError(f"Missing UTC offset for zones: {missing}")

    return pd.DataFrame({"user_id": users["user_id"].to_numpy(), "utc_offset_h": offsets.to_numpy()})


def _compute_cell_base_util(cells: pd.DataFrame, rng: np.random.Generator) -> dict[str, float]:
    """Compute base utilization for each cell."""
    if "utilization_pct" in cells.columns:
        return (cells.set_index("cell_id")["utilization_pct"] / 100.0).to_dict()

    cell_ids = cells["cell_id"].to_numpy()
    bw = cells.get("bandwidth_mhz")
    bh = cells.get("backhaul_capacity_mbps")

    if bw is None or bh is None:
        base = np.clip(rng.normal(loc=0.55, scale=0.12, size=len(cell_ids)), 0.05, 0.95)
        return dict(zip(cell_ids, base))

    bw = bw.astype(float).to_numpy()
    bh = bh.astype(float).to_numpy()

    bw_norm = (bw - bw.min()) / (bw.max() - bw.min() + 1e-9)
    bh_norm = (bh - bh.min()) / (bh.max() - bh.min() + 1e-9)

    base = 0.65 - 0.30 * bw_norm - 0.20 * bh_norm
    base += rng.normal(0.0, 0.07, size=len(cell_ids))
    base = np.clip(base, 0.05, 0.95)
    return dict(zip(cell_ids, base))


def generate_cell_hourly(
    cells: pd.DataFrame,
    sessions_raw: pd.DataFrame,
    users: pd.DataFrame,
    province_to_zone: dict[str, str],
    zone_to_utc_offset_hours: dict[str, int],
    cfg: CellHourlyConfig = CellHourlyConfig(),
) -> pd.DataFrame:
    """Generate hourly utilization per cell using zone-aware diurnal patterns.
    
    Args:
        cells: DataFrame of cell data.
        sessions_raw: DataFrame of raw session data.
        users: DataFrame of user data.
        province_to_zone: Mapping from province to timezone zone.
        zone_to_utc_offset_hours: Mapping from zone to UTC offset hours.
        cfg: Cell hourly configuration.
        
    Returns:
        DataFrame with columns: cell_id, hour_ts_utc, utilization_pct_hourly, congestion_flag.
    """
    set_global_seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)

    # Build cell-hour load from sessions (proxy for demand)
    s = sessions_raw.copy()
    s["timestamp_start"] = pd.to_datetime(s["timestamp_start"])
    s["hour_ts_utc"] = s["timestamp_start"].dt.floor("h")

    # Join user zone offsets for local hour calculation
    u = _resolve_user_offsets(users, province_to_zone, zone_to_utc_offset_hours)
    s = s.merge(u, on="user_id", how="left")
    if s["utc_offset_h"].isna().any():
        raise ValueError("Missing utc_offset_h for some sessions. Check province_to_zone mapping.")

    # Local hour per session for diurnal validation only
    s["hour_local"] = (s["timestamp_start"] + pd.to_timedelta(s["utc_offset_h"], unit="h")).dt.hour

    # Cell-hour demand proxy: number of sessions in the hour
    demand = (
        s.groupby(["cell_id", "hour_ts_utc"])
         .size()
         .rename("sessions_in_hour")
         .reset_index()
    )

    # Construct a complete grid for all cells and all hours in the observed window
    min_hour = s["hour_ts_utc"].min()
    max_hour = s["hour_ts_utc"].max()
    hours = pd.date_range(min_hour, max_hour, freq="h")

    cell_ids = cells["cell_id"].unique()
    grid = pd.MultiIndex.from_product([cell_ids, hours], names=["cell_id", "hour_ts_utc"]).to_frame(index=False)
    grid = grid.merge(demand, on=["cell_id", "hour_ts_utc"], how="left")
    grid["sessions_in_hour"] = grid["sessions_in_hour"].fillna(0).astype(int)

    # Baseline utilization from cells table (0-1) or static capacity attributes
    cell_base_u = _compute_cell_base_util(cells, rng)

    # Busy factor per cell: stable heterogeneity
    busy_factor = {cid: float(rng.beta(2.0, 2.0)) for cid in cell_ids}

    # Daily drift per cell (random walk step applied per day)
    start_day = pd.Timestamp(min_hour).normalize()
    grid["day_idx"] = ((grid["hour_ts_utc"].dt.normalize() - start_day).dt.days).astype(int)

    # Compute local hour per row using cell zone when available
    dominant_offset = None
    if "zone" in cells.columns:
        cell_offsets = cells.set_index("cell_id")["zone"].map(zone_to_utc_offset_hours)
        grid["utc_offset_h"] = grid["cell_id"].map(cell_offsets)
    else:
        grid["utc_offset_h"] = np.nan

    if grid["utc_offset_h"].isna().any():
        dominant_offset = {}
        tmp = s.groupby(["cell_id", "utc_offset_h"]).size().reset_index(name="n")
        for cid in cell_ids:
            sub = tmp[tmp["cell_id"] == cid]
            if len(sub) == 0:
                dominant_offset[cid] = zone_to_utc_offset_hours["WIB"]
            else:
                dominant_offset[cid] = int(sub.sort_values("n", ascending=False).iloc[0]["utc_offset_h"])

        grid["utc_offset_h"] = grid["utc_offset_h"].fillna(grid["cell_id"].map(dominant_offset))

    grid["utc_offset_h"] = grid["utc_offset_h"].astype(int)
    grid["hour_local"] = (grid["hour_ts_utc"] + pd.to_timedelta(grid["utc_offset_h"], unit="h")).dt.hour

    # Demand normalization per cell to [0,1]
    grid["demand_norm"] = grid.groupby("cell_id")["sessions_in_hour"].transform(
        lambda x: (x - x.min()) / (x.max() - x.min() + 1e-9)
    )

    # Diurnal curve D(h)
    grid["diurnal"] = diurnal_curve_local_hour(grid["hour_local"].to_numpy())

    # Generate drift per cell per day
    max_day = int(grid["day_idx"].max())
    drift_steps = rng.normal(0.0, cfg.drift_sigma_daily, size=(len(cell_ids), max_day + 1))
    drift_cumsum = np.cumsum(drift_steps, axis=1)
    cell_index = {cid: idx for idx, cid in enumerate(cell_ids)}
    grid_cell_idx = grid["cell_id"].map(cell_index).to_numpy()
    grid_day_idx = grid["day_idx"].to_numpy()
    grid["drift"] = drift_cumsum[grid_cell_idx, grid_day_idx]

    # Utilization construction (0-1)
    grid["u0"] = grid["cell_id"].map(cell_base_u).astype(float)
    grid["bf"] = grid["cell_id"].map(busy_factor).astype(float)
    noise = rng.normal(0.0, cfg.noise_sigma, size=len(grid))
    grid["u"] = (
        0.35 * grid["u0"].to_numpy()
        + 0.55 * grid["diurnal"].to_numpy()
        + 0.10 * grid["bf"].to_numpy()
        + 0.10 * grid["demand_norm"].to_numpy()
        + noise
        + grid["drift"].to_numpy()
    )
    grid["u"] = grid["u"].clip(0.0, 1.0)

    # Add persistence: if already congested, next hour tends to stay high
    grid = grid.sort_values(["cell_id", "hour_ts_utc"]).reset_index(drop=True)
    u_adj = []
    prev_cid = None
    prev_u = 0.0
    for _, r in grid.iterrows():
        cid = r["cell_id"]
        u = float(r["u"])
        if cid == prev_cid and prev_u >= cfg.congestion_threshold_pct / 100.0:
            u = float(np.clip(u + cfg.persistence_boost, 0.0, 1.0))
        u_adj.append(u)
        prev_cid = cid
        prev_u = u

    grid["u"] = u_adj
    grid["utilization_pct_hourly"] = (100.0 * grid["u"]).astype(float)

    # Congestion flag (>= 85%)
    grid["congestion_flag"] = (grid["utilization_pct_hourly"] >= cfg.congestion_threshold_pct)

    out = grid[["cell_id", "hour_ts_utc", "utilization_pct_hourly", "congestion_flag"]].copy()
    return out
