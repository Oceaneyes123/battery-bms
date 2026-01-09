from dataclasses import dataclass, field
from typing import List, Optional

from config import (
    DEFAULT_SCAN_SECONDS,
    DEFAULT_NAME_FILTERS,
    DEFAULT_FRAME_INTERVAL_S,
    DEFAULT_POLL_INTERVAL_S,
)


@dataclass
class Settings:
    scan_seconds: int = DEFAULT_SCAN_SECONDS
    name_filters: List[str] = field(default_factory=lambda: list(DEFAULT_NAME_FILTERS))
    frame_interval_s: float = DEFAULT_FRAME_INTERVAL_S
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S


@dataclass
class BatteryThresholds:
    temp_max_enabled: bool = False
    temp_max_c: float = 60.0
    soc_min_enabled: bool = False
    soc_min_pct: float = 20.0
    volt_min_enabled: bool = False
    volt_min_v: float = 11.0
    volt_max_enabled: bool = False
    volt_max_v: float = 14.6


def parse_name_filters(text: str) -> List[str]:
    parts = [p.strip() for p in text.split(",")]
    return [p for p in parts if p]


def format_name_filters(filters: List[str]) -> str:
    return ", ".join(filters or [])
