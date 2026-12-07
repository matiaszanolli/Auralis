"""
Dynamics Settings
~~~~~~~~~~~~~~~~~

Configuration classes for dynamics processing

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from dataclasses import dataclass

# Valid ranges for the two settings whose limits tests pin by name (#5022).
THRESHOLD_DB_BOUNDS: tuple[float, float] = (-80.0, 0.0)
RATIO_BOUNDS: tuple[float, float] = (1.0, 100.0)


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    """Clamp ``value`` to the closed interval ``(lo, hi)``."""
    lo, hi = bounds
    return max(lo, min(hi, value))


@dataclass
class CompressorSettings:
    """Compressor configuration"""
    threshold_db: float = -18.0
    ratio: float = 4.0
    attack_ms: float = 10.0
    release_ms: float = 100.0
    knee_db: float = 2.0
    makeup_gain_db: float = 0.0

    def __post_init__(self) -> None:
        self.threshold_db = _clamp(self.threshold_db, THRESHOLD_DB_BOUNDS)
        self.ratio = _clamp(self.ratio, RATIO_BOUNDS)
        self.attack_ms = _clamp(self.attack_ms, (0.01, 500.0))
        self.release_ms = _clamp(self.release_ms, (1.0, 5000.0))
        self.knee_db = _clamp(self.knee_db, (0.0, 24.0))
