"""Synthetic cell tower data generation using SDV."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sdv.metadata import Metadata
from sdv.single_table import GaussianCopulaSynthesizer

from telecom_digital_twin.utils.seeds import set_global_seed

ALLOWED_BAND = ["L900", "L1800", "L2100", "L2300"]
ALLOWED_BW = [5, 10, 15, 20]


def _sample_provinces(
    n: int,
    provinces: list[str],
    province_to_zone: dict[str, str],
    wib_share: float,
    wita_share: float,
    wit_share: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Sample provinces with zone-weighted distribution."""
    zone_labels = ["WIB", "WITA", "WIT"]
    zone_probs = np.array([wib_share, wita_share, wit_share], dtype=float)
    zone_probs = zone_probs / zone_probs.sum()
    zones = np.random.choice(zone_labels, size=n, p=zone_probs)

    provinces_by_zone = {
        z: [p for p in provinces if province_to_zone.get(p) == z]
        for z in zone_labels
    }
    for z, provs in provinces_by_zone.items():
        if not provs:
            raise ValueError(f"No provinces mapped to zone {z}")

    regions = [np.random.choice(provinces_by_zone[z]) for z in zones]
    return np.array(regions), zones


def make_cells_prototype(
    n: int,
    provinces: list[str],
    province_to_zone: dict[str, str],
    wib_share: float = 0.60,
    wita_share: float = 0.25,
    wit_share: float = 0.15,
    seed: int = 42,
) -> pd.DataFrame:
    """Create a prototype cell DataFrame for SDV training.
    
    Args:
        n: Number of prototype cells to generate.
        provinces: List of province names.
        province_to_zone: Mapping from province to timezone zone.
        wib_share: Proportion of cells in WIB zone.
        wita_share: Proportion of cells in WITA zone.
        wit_share: Proportion of cells in WIT zone.
        seed: Random seed for reproducibility.
        
    Returns:
        DataFrame with prototype cell data.
    """
    set_global_seed(seed)

    provinces_arr, zones = _sample_provinces(
        n=n,
        provinces=provinces,
        province_to_zone=province_to_zone,
        wib_share=wib_share,
        wita_share=wita_share,
        wit_share=wit_share,
    )

    band = np.random.choice(ALLOWED_BAND, size=n, p=[0.15, 0.45, 0.20, 0.20])
    bw = np.random.choice(ALLOWED_BW, size=n, p=[0.10, 0.50, 0.15, 0.25])

    # backhaul loosely tied to bandwidth_mhz
    bw_to_bh = {5: 200, 10: 500, 15: 900, 20: 1500}
    base_bh = np.array([bw_to_bh[int(x)] for x in bw], dtype=float)
    bh_noise = np.random.normal(loc=0.0, scale=150.0, size=n)
    backhaul = np.clip(base_bh + bh_noise, 10, 10_000)

    df = pd.DataFrame({
        "cell_id": [f"C{idx:05d}" for idx in range(1, n + 1)],
        "province": provinces_arr,
        "zone": zones,
        "band": band,
        "bandwidth_mhz": bw,
        "backhaul_capacity_mbps": backhaul.astype(float),
    })
    return df


def synthesize_cells(
    prototype_df: pd.DataFrame,
    num_rows: int,
    province_to_zone: dict[str, str] | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Synthesize cell data from a prototype DataFrame using SDV.
    
    Args:
        prototype_df: Prototype DataFrame to train the synthesizer on.
        num_rows: Number of synthetic rows to generate.
        province_to_zone: Mapping from province to timezone zone.
        seed: Random seed for reproducibility.
        
    Returns:
        DataFrame with synthesized cell data.
    """
    set_global_seed(seed)

    metadata = Metadata.detect_from_dataframe(prototype_df)
    metadata.update_column("province", sdtype="categorical")
    metadata.update_column("zone", sdtype="categorical")
    metadata.update_column("band", sdtype="categorical")

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="We strongly recommend saving the metadata",
            category=UserWarning,
        )
        synthesizer = GaussianCopulaSynthesizer(metadata)
        synthesizer.fit(prototype_df)
        syn = synthesizer.sample(num_rows=num_rows)
    syn["cell_id"] = [f"C{idx:05d}" for idx in range(1, num_rows + 1)]

    if province_to_zone is not None:
        mapped_zone = syn["province"].map(province_to_zone)
        if mapped_zone.isna().any():
            missing = syn.loc[mapped_zone.isna(), "province"].unique()[:5]
            raise ValueError(f"Missing zone mapping for provinces: {missing}")
        syn["zone"] = mapped_zone

    return syn
