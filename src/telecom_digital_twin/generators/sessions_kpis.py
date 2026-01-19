"""Session-level KPI generation based on network conditions."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from telecom_digital_twin.utils.seeds import set_global_seed

BW_TO_MAX_DL = {5: 20.0, 10: 50.0, 15: 90.0, 20: 150.0}


@dataclass(frozen=True)
class SessionKpiConfig:
    """Configuration for session KPI generation.
    
    Attributes:
        seed: Random seed for reproducibility.
        alpha: Throughput degradation exponent.
        base_latency_ms_min: Minimum base latency in ms.
        base_latency_ms_max: Maximum base latency in ms.
        qoe_noise_sigma: Standard deviation of noise added to QoE calculation.
    """
    seed: int = 42
    alpha: float = 1.7
    base_latency_ms_min: float = 30.0
    base_latency_ms_max: float = 60.0
    qoe_noise_sigma: float = 0.12


def _clip(x, lo, hi):
    """Clip value to range."""
    return float(np.clip(x, lo, hi))


def compute_qoe_score(
    dl_throughput_mbps: float,
    latency_ms: float,
    packet_loss_pct: float,
    buffering_ratio: float,
    rng: np.random.Generator | None = None,
    qoe_noise_sigma: float = 0.12,
    device_class: str | None = None,
    app_type: str | None = None,
) -> float:
    """Compute QoE score from network metrics with added noise and modifiers.
    
    Uses a weighted formula combining throughput, latency, packet loss,
    and buffering ratio to produce a score in [1, 5]. Adds noise and
    device/app-specific modifiers for realism.
    
    Args:
        dl_throughput_mbps: Download throughput in Mbps.
        latency_ms: Latency in milliseconds.
        packet_loss_pct: Packet loss percentage.
        buffering_ratio: Buffering ratio (0-1).
        rng: Random number generator for noise (optional).
        qoe_noise_sigma: Standard deviation of noise to add to QoE.
        device_class: Device class ("low", "mid", "high") for modifier (optional).
        app_type: Application type for modifier (optional).
        
    Returns:
        QoE score in range [1, 5].
    """
    # Locked formula from Phase 0
    t = 1.0 - np.exp(-dl_throughput_mbps / 25.0)
    l = np.clip((latency_ms - 50.0) / 450.0, 0.0, 1.0)
    p = np.clip(packet_loss_pct / 5.0, 0.0, 1.0)
    b = np.clip(buffering_ratio / 0.10, 0.0, 1.0)

    Q = np.clip(
        0.50 * t + 0.25 * (1.0 - l) + 0.15 * (1.0 - p) + 0.10 * (1.0 - b),
        0.0,
        1.0,
    )
    
    # Add noise to Q before scaling
    if rng is not None and qoe_noise_sigma > 0.0:
        Q = Q + rng.normal(0.0, qoe_noise_sigma)
        Q = np.clip(Q, 0.0, 1.0)
    
    # Device class modifier: low-end devices more tolerant, high-end more sensitive
    if device_class is not None:
        device_modifier = {
            "low": 0.15,
            "mid": 0.0,
            "high": -0.10,
        }.get(device_class, 0.0)
        Q = Q + device_modifier * 0.2
        Q = np.clip(Q, 0.0, 1.0)
    
    # App-specific modifier: video/gaming more sensitive, voice more tolerant
    if app_type is not None:
        app_modifier = {
            "video": -0.08,
            "gaming": -0.05,
            "browsing": 0.0,
            "voice_over_lte": 0.03,
        }.get(app_type, 0.0)
        Q = Q + app_modifier * 0.15
        Q = np.clip(Q, 0.0, 1.0)
    
    q = 1.0 + 4.0 * Q
    return float(np.clip(q, 1.0, 5.0))


def generate_session_kpis(
    sessions_raw: pd.DataFrame,
    cells: pd.DataFrame,
    cell_hourly: pd.DataFrame,
    users: pd.DataFrame | None = None,
    cfg: SessionKpiConfig = SessionKpiConfig(),
) -> pd.DataFrame:
    """Generate session-level KPIs by joining sessions to cell_hourly data.
    
    Produces session-level KPI columns including throughput, latency,
    jitter, packet loss, buffering ratio, and QoE score.
    
    Args:
        sessions_raw: Raw session DataFrame (without KPIs).
        cells: Cell DataFrame with bandwidth info.
        cell_hourly: Hourly cell utilization DataFrame.
        cfg: Session KPI configuration.
        
    Returns:
        Session DataFrame with KPI columns added.
    """
    set_global_seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)

    s = sessions_raw.copy()
    s["hour_ts_utc"] = s["timestamp_start"].dt.floor("h")

    # Join utilization
    s = s.merge(cell_hourly, on=["cell_id", "hour_ts_utc"], how="left")
    if s["utilization_pct_hourly"].isna().any():
        missing = s["utilization_pct_hourly"].isna().mean()
        raise ValueError(f"Missing cell_hourly match for some sessions. Missing ratio: {missing:.4f}")

    # Join cell attributes needed for max throughput
    c = cells[["cell_id", "bandwidth_mhz"]].copy()
    s = s.merge(c, on="cell_id", how="left")
    if s["bandwidth_mhz"].isna().any():
        raise ValueError("Missing bandwidth_mhz after joining cells.")
    
    # Join user device_class if users DataFrame is provided
    if users is not None and "device_class" in users.columns:
        u_device = users[["user_id", "device_class"]].copy()
        s = s.merge(u_device, on="user_id", how="left")
    else:
        s["device_class"] = None

    # Per-session KPI generation conditioned on utilization u
    u = (s["utilization_pct_hourly"] / 100.0).to_numpy()
    bw = s["bandwidth_mhz"].astype(int).to_numpy()

    max_dl = np.array([BW_TO_MAX_DL.get(int(x), 50.0) for x in bw], dtype=float)
    max_ul = 0.35 * max_dl

    # DL throughput: max_dl * (1 - u^alpha), lognormal noise (increased)
    dl_mean = max_dl * (1.0 - np.power(u, cfg.alpha))
    dl_noise = rng.lognormal(mean=0.0, sigma=0.50, size=len(s))
    dl = np.clip(dl_mean * dl_noise, 0.0, 300.0)

    # UL throughput: similar but smaller (increased noise)
    ul_mean = max_ul * (1.0 - np.power(u, cfg.alpha))
    ul_noise = rng.lognormal(mean=0.0, sigma=0.55, size=len(s))
    ul = np.clip(ul_mean * ul_noise, 0.0, 100.0)

    # Packet loss: rises after u > 0.7 (compute before latency for interaction)
    loss_mean = 0.1 + 8.0 * np.power(np.clip(u - 0.7, 0.0, 1.0), 2.0)
    loss = np.clip(loss_mean + rng.normal(0.0, 0.7, size=len(s)), 0.0, 20.0)

    # Latency: base + 600*u^2 + interaction with packet loss + noise (increased)
    base_lat = rng.uniform(cfg.base_latency_ms_min, cfg.base_latency_ms_max, size=len(s))
    lat = base_lat + 600.0 * np.power(u, 2.0)
    lat += 50.0 * (loss_mean / 5.0)  # Interaction: latency increases with packet loss
    lat += rng.normal(0.0, 35.0, size=len(s))
    lat = np.clip(lat, 5.0, 2000.0)

    # Jitter: correlated with utilization (increased noise)
    jitter = np.clip(2.0 + 120.0 * np.power(u, 2.0) + rng.normal(0.0, 8.0, size=len(s)), 0.0, 500.0)

    # Buffering: mainly for video, increases after u > 0.8 (increased noise)
    app = s["app_type"].to_numpy()
    app_bonus = np.where(app == "video", 0.03, 0.0)
    buff = 0.02 + 0.25 * np.clip(u - 0.8, 0.0, 1.0) + app_bonus + rng.normal(0.0, 0.035, size=len(s))
    buff = np.clip(buff, 0.0, 1.0)

    s["dl_throughput_mbps"] = dl.astype(float)
    s["ul_throughput_mbps"] = ul.astype(float)
    s["latency_ms"] = lat.astype(float)
    s["jitter_ms"] = jitter.astype(float)
    s["packet_loss_pct"] = loss.astype(float)
    s["buffering_ratio"] = buff.astype(float)

    # QoE score with noise and modifiers
    device_classes = s["device_class"].to_numpy() if "device_class" in s.columns else np.full(len(s), None, dtype=object)
    app_types = s["app_type"].to_numpy() if "app_type" in s.columns else np.full(len(s), None, dtype=object)
    
    s["qoe_score"] = [
        compute_qoe_score(
            float(d), float(l), float(p), float(b), rng, cfg.qoe_noise_sigma,
            device_class=str(dc) if (dc is not None and (isinstance(dc, str) or not pd.isna(dc))) else None,
            app_type=str(at) if (at is not None and (isinstance(at, str) or not pd.isna(at))) else None,
        )
        for d, l, p, b, dc, at in zip(
            s["dl_throughput_mbps"].to_numpy(),
            s["latency_ms"].to_numpy(),
            s["packet_loss_pct"].to_numpy(),
            s["buffering_ratio"].to_numpy(),
            device_classes,
            app_types,
        )
    ]

    # Drop helper join key
    s = s.drop(columns=["hour_ts_utc"], errors="ignore")
    return s
