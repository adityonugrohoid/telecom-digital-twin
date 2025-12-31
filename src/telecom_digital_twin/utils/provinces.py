"""Province and timezone zone utilities for Indonesian geography."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Zone:
    """Represents a timezone zone with associated provinces.
    
    Attributes:
        abbreviation: Short zone name (e.g., "WIB", "WITA", "WIT").
        utc_offset: UTC offset string (e.g., "UTC+07:00").
        provinces: List of province names in this zone.
    """
    abbreviation: str
    utc_offset: str
    provinces: List[str]


def load_zones(path: str | Path) -> Dict[str, Zone]:
    """Load timezone zone definitions from a JSON file.
    
    Args:
        path: Path to the PROVINCES.json file.
        
    Returns:
        Dictionary mapping zone abbreviation to Zone object.
    """
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    zones: Dict[str, Zone] = {}
    for z in data:
        zones[z["abbreviation"]] = Zone(
            abbreviation=z["abbreviation"],
            utc_offset=z["utc_offset"],
            provinces=z["provinces"],
        )
    return zones


def build_province_lookup(zones: Dict[str, Zone]) -> Tuple[List[str], Dict[str, str]]:
    """Build lookup structures from zone definitions.
    
    Args:
        zones: Dictionary of zone abbreviation to Zone object.
        
    Returns:
        Tuple of (list of all provinces, dict of province to zone abbreviation).
    """
    all_provinces: List[str] = []
    province_to_zone: Dict[str, str] = {}
    for abbr, zone in zones.items():
        for p in zone.provinces:
            all_provinces.append(p)
            province_to_zone[p] = abbr
    return all_provinces, province_to_zone
