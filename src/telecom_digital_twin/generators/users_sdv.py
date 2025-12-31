"""Synthetic user data generation using SDV."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sdv.metadata import Metadata
from sdv.single_table import GaussianCopulaSynthesizer

from telecom_digital_twin.utils.seeds import set_global_seed

ALLOWED_PLAN = ["prepaid", "postpaid"]
ALLOWED_DEVICE = ["low", "mid", "high"]
ALLOWED_SEGMENT = ["basic", "mainstream", "premium"]


def _derive_segment(plan: np.ndarray, device: np.ndarray) -> np.ndarray:
    """Derive user segment from plan type and device class."""
    premium = (plan == "postpaid") & (device == "high")
    mainstream = (plan == "postpaid") | (device == "high")
    segment = np.where(premium, "premium", np.where(mainstream, "mainstream", "basic"))
    return segment


def make_users_prototype(
    n: int,
    provinces: list[str],
    wib_share: float = 0.60,
    wita_share: float = 0.25,
    wit_share: float = 0.15,
    province_to_zone: dict[str, str] | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Create a prototype user DataFrame for SDV training.
    
    Args:
        n: Number of prototype users to generate.
        provinces: List of province names.
        wib_share: Proportion of users in WIB zone.
        wita_share: Proportion of users in WITA zone.
        wit_share: Proportion of users in WIT zone.
        province_to_zone: Mapping from province to timezone zone.
        seed: Random seed for reproducibility.
        
    Returns:
        DataFrame with prototype user data.
    """
    set_global_seed(seed)

    zone_labels = ["WIB", "WITA", "WIT"]
    zone_probs = np.array([wib_share, wita_share, wit_share], dtype=float)
    zone_probs = zone_probs / zone_probs.sum()

    if province_to_zone is None:
        # If not provided, assume uniform zones (not recommended)
        zones = np.random.choice(zone_labels, size=n, p=zone_probs)
        home_provinces = np.random.choice(provinces, size=n)
    else:
        zones = np.random.choice(zone_labels, size=n, p=zone_probs)
        # choose province conditioned on zone
        home_provinces = []
        for z in zones:
            z_provs = [p for p in provinces if province_to_zone[p] == z]
            home_provinces.append(np.random.choice(z_provs))
        home_provinces = np.array(home_provinces)

    plan = np.random.choice(ALLOWED_PLAN, size=n, p=[0.7, 0.3])

    # tenure: skewed towards shorter tenure but with long tail
    tenure = np.clip(np.random.gamma(shape=2.0, scale=300.0, size=n), 0, 3650).astype(int)

    device = np.random.choice(ALLOWED_DEVICE, size=n, p=[0.35, 0.45, 0.20])
    segment = _derive_segment(plan, device)

    # ARPU depends on plan + device (simple causal seed; SDV will learn it)
    base = np.where(plan == "postpaid", 180_000, 60_000)
    device_bonus = np.select(
        [device == "low", device == "mid", device == "high"],
        [0, 40_000, 120_000],
        default=0,
    )
    noise = np.random.normal(loc=0.0, scale=25_000.0, size=n)
    arpu = np.clip(base + device_bonus + noise, 0, 1_000_000).astype(float)

    df = pd.DataFrame({
        "user_id": [f"U{idx:06d}" for idx in range(1, n + 1)],
        "home_province": home_provinces,
        "zone": zones,
        "plan_type": plan,
        "segment": segment,
        "tenure_days": tenure,
        "arpu": arpu,
        "device_class": device,
    })
    return df


def synthesize_users(
    prototype_df: pd.DataFrame,
    num_rows: int,
    province_to_zone: dict[str, str] | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Synthesize user data from a prototype DataFrame using SDV.
    
    Args:
        prototype_df: Prototype DataFrame to train the synthesizer on.
        num_rows: Number of synthetic rows to generate.
        province_to_zone: Mapping from province to timezone zone.
        seed: Random seed for reproducibility.
        
    Returns:
        DataFrame with synthesized user data.
    """
    set_global_seed(seed)

    metadata = Metadata.detect_from_dataframe(prototype_df)
    metadata.update_column("home_province", sdtype="categorical")
    metadata.update_column("zone", sdtype="categorical")
    metadata.update_column("plan_type", sdtype="categorical")
    metadata.update_column("device_class", sdtype="categorical")
    metadata.update_column("segment", sdtype="categorical")

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="We strongly recommend saving the metadata",
            category=UserWarning,
        )
        synthesizer = GaussianCopulaSynthesizer(metadata)
        synthesizer.fit(prototype_df)
        syn = synthesizer.sample(num_rows=num_rows)

    # Rebuild user_id as deterministic unique key
    syn["user_id"] = [f"U{idx:06d}" for idx in range(1, num_rows + 1)]

    if "segment" in syn.columns and "plan_type" in syn.columns and "device_class" in syn.columns:
        syn["segment"] = _derive_segment(syn["plan_type"].to_numpy(), syn["device_class"].to_numpy())

    if province_to_zone is not None:
        mapped_zone = syn["home_province"].map(province_to_zone)
        if mapped_zone.isna().any():
            missing = syn.loc[mapped_zone.isna(), "home_province"].unique()[:5]
            raise ValueError(f"Missing zone mapping for provinces: {missing}")
        syn["zone"] = mapped_zone

    return syn
