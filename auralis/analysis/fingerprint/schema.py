"""
Fingerprint Dimension Schema
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Single source of truth for what each of the 25 fingerprint dimensions means,
what unit it's stored in, and what its semantic range is.

Historical context: several downstream consumers were written assuming band
energy percentages were stored as 0–100 percentages and spectral_centroid in
Hz, but the actual fingerprint stores them as 0–1 fractions / 0–1 normalized
values. The bug collapsed the "continuous space" to a single point per source
because every deficit calculation hit the clip floor. This module centralizes
the conventions so consumers can't get them wrong again.

Use the constants and helpers here instead of hard-coding magic numbers.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from collections.abc import Mapping
from enum import Enum
from typing import Any


class Unit(str, Enum):
    """How a fingerprint dimension is encoded."""

    FRACTION = "fraction"          # 0.0 - 1.0
    NORMALIZED = "normalized"      # scaled value; range defined per dimension
    DECIBELS = "dB"                # true dB value
    LUFS = "LUFS"                  # ITU-R BS.1770 loudness
    BPM = "BPM"


# Centroid is normalized so 1.0 corresponds to this frequency. The consumer is
# rust_fingerprint.py, which divides the Rust analyzer's raw Hz value by it
# (`_clip01(raw / CENTROID_NORMALIZATION_HZ)`); `centroid_to_hz` below is the
# inverse. (An earlier comment here cited a placeholder issue and a
# `normalize_to_range` call that never existed, #5345.)
CENTROID_NORMALIZATION_HZ: float = 8000.0

# Rolloff is normalized against a DIFFERENT frequency to the centroid — 10 kHz,
# the Python analyzer's historical convention, which `rust_fingerprint.py`
# matches when it divides the raw Hz value. The two constants being unequal is
# the whole trap: `rolloff_to_hz` used to denormalize with the centroid's 8 kHz
# and returned Hz values 20% low (#4863). Lives here, next to the helper that
# consumes it, so producer and inverse cannot disagree again.
ROLLOFF_NORMALIZATION_HZ: float = 10_000.0


# (unit, semantic_min, semantic_max) per dimension.
# semantic_min/max are typical, not absolute — used for normalization.
DIMENSION_SCHEMA: dict[str, tuple[Unit, float, float]] = {
    # 7-band spectral energy distribution (sums to ~1.0 across the bands)
    'sub_bass_pct':              (Unit.FRACTION,   0.00, 0.30),
    'bass_pct':                  (Unit.FRACTION,   0.05, 0.50),
    'low_mid_pct':               (Unit.FRACTION,   0.05, 0.40),
    'mid_pct':                   (Unit.FRACTION,   0.05, 0.50),
    'upper_mid_pct':             (Unit.FRACTION,   0.02, 0.30),
    'presence_pct':              (Unit.FRACTION,   0.00, 0.20),
    'air_pct':                   (Unit.FRACTION,   0.00, 0.25),

    # Loudness / dynamics
    'lufs':                      (Unit.LUFS,      -40.0,  -6.0),
    'crest_db':                  (Unit.DECIBELS,   5.0,  22.0),
    'bass_mid_ratio':            (Unit.DECIBELS, -10.0,  20.0),

    # Rhythm / temporal
    'tempo_bpm':                 (Unit.BPM,       40.0, 200.0),
    'rhythm_stability':          (Unit.NORMALIZED, 0.0, 1.0),
    'transient_density':         (Unit.NORMALIZED, 0.0, 1.0),
    'silence_ratio':             (Unit.NORMALIZED, 0.0, 1.0),

    # Spectral character (centroid/rolloff are normalized 0-1 where 1.0 = CENTROID_NORMALIZATION_HZ)
    'spectral_centroid':         (Unit.NORMALIZED, 0.0, 1.0),
    'spectral_rolloff':          (Unit.NORMALIZED, 0.0, 1.0),
    'spectral_flatness':         (Unit.NORMALIZED, 0.0, 1.0),

    # Tonal
    'harmonic_ratio':            (Unit.NORMALIZED, 0.0, 1.0),
    'pitch_stability':           (Unit.NORMALIZED, 0.0, 1.0),
    'chroma_energy':             (Unit.NORMALIZED, 0.0, 1.0),

    # Variation / consistency
    'dynamic_range_variation':   (Unit.NORMALIZED, 0.0, 1.0),
    'loudness_variation_std':    (Unit.DECIBELS,   0.0, 10.0),
    'peak_consistency':          (Unit.NORMALIZED, 0.0, 1.0),

    # Stereo
    'stereo_width':              (Unit.NORMALIZED, 0.0, 1.0),
    'phase_correlation':         (Unit.NORMALIZED, -1.0, 1.0),
}


# The 25 dimension names, in vector order (the order the quantizer, the
# normalizer and TrackFingerprint.to_vector() depend on). Derived from
# DIMENSION_SCHEMA so adding or reordering a dimension is one edit; every other
# list of these names in the codebase must be built from this, not retyped (#5786).
DIMENSION_NAMES: tuple[str, ...] = tuple(DIMENSION_SCHEMA)

# The seven spectral-band fractions (they sum to ~1.0 in a valid fingerprint).
BAND_PCT_KEYS: tuple[str, ...] = tuple(name for name in DIMENSION_NAMES if name.endswith('_pct'))

# Tolerance on the band-fraction sum: Rust's band split loses a little energy
# to the bins outside its edges, so a valid fingerprint is 1 +- 0.05.
_BAND_SUM_TOLERANCE = 0.05


def band_pct_valid(fingerprint: Mapping[str, Any]) -> bool:
    """True if the seven band fractions sum to 1 +- 0.05.

    The one definition shared by the stored-fingerprint check in
    FingerprintService and the freshly-computed check in windowed_compute.
    """
    total = float(sum(fingerprint.get(key, 0.0) for key in BAND_PCT_KEYS))
    return (1.0 - _BAND_SUM_TOLERANCE) <= total <= (1.0 + _BAND_SUM_TOLERANCE)


# Bands of the 7-band fingerprint energy split, in Hz. Useful for EQ targeting.
#
# These are documentation of an existing computation, not an input to it: the
# split is performed in Rust, by the `freqs` edge array in
# `vendor/auralis-dsp/src/frequency_analysis.rs`. Keep the two in lockstep — a
# consumer that trusts these bounds while the DSP uses different ones computes
# against the wrong slice of the spectrum with nothing to signal it (#4862).
BAND_RANGES_HZ: dict[str, tuple[float, float]] = {
    'sub_bass_pct': (20.0,    60.0),
    'bass_pct':     (60.0,   250.0),
    'low_mid_pct':  (250.0,  500.0),
    'mid_pct':      (500.0,  2000.0),
    'upper_mid_pct':(2000.0, 4000.0),
    'presence_pct': (4000.0, 8000.0),
    'air_pct':      (8000.0, 20000.0),
}


def centroid_to_hz(centroid_normalized: float) -> float:
    """Convert a normalized centroid value back to Hz.

    The fingerprint stores spectral_centroid clipped to [0, 1] where 1.0
    corresponds to CENTROID_NORMALIZATION_HZ (8 kHz). Use this anywhere a
    consumer needs to reason about brightness in Hz units.
    """
    return float(centroid_normalized) * CENTROID_NORMALIZATION_HZ


def rolloff_to_hz(rolloff_normalized: float) -> float:
    """Convert a normalized 85%-rolloff value back to Hz.

    Note the constant differs from :func:`centroid_to_hz`: rolloff is stored
    against ROLLOFF_NORMALIZATION_HZ (10 kHz), not the centroid's 8 kHz. This
    helper multiplied by the centroid constant until #4863, so every value it
    produced was 20% low.
    """
    return float(rolloff_normalized) * ROLLOFF_NORMALIZATION_HZ


__all__ = [
    "Unit",
    "CENTROID_NORMALIZATION_HZ",
    "ROLLOFF_NORMALIZATION_HZ",
    "DIMENSION_SCHEMA",
    "BAND_RANGES_HZ",
    "centroid_to_hz",
    "rolloff_to_hz",
    "prepare_fingerprint_for_storage",
]


from ...__version__ import FINGERPRINT_ALGORITHM_VERSION


def prepare_fingerprint_for_storage(
    fingerprint: dict[str, Any],
) -> dict[str, Any] | None:
    """
    Prepare a fingerprint for database storage.

    Strips non-dimension keys, validates completeness (all 25 dimensions),
    and stamps the algorithm version.

    Args:
        fingerprint: Raw fingerprint dictionary from the analyzer

    Returns:
        Cleaned fingerprint dictionary with only the 25 dimensions + version,
        or None if the fingerprint is incomplete/missing dimensions.

    This is the single shared preparation step used by both:
    - FingerprintExtractor.extract_and_store (batch library scan)
    - FingerprintGenerator.get_or_generate (on-demand queue)
    - FingerprintService._save_to_database (player path)
    """
    # Keep only the 25 known dimensions
    stored = {k: v for k, v in fingerprint.items() if k in DIMENSION_NAMES}

    # Reject incomplete vectors - a fingerprint must have all 25 dimensions
    if len(stored) < len(DIMENSION_NAMES):
        from ...utils.logging import warning
        warning(
            f"Fingerprint incomplete: {len(stored)}/{len(DIMENSION_NAMES)} dimensions. "
            f"Missing: {set(DIMENSION_NAMES) - set(stored.keys())}. "
            f"Skipping storage."
        )
        return None

    # Stamp the algorithm version for cache invalidation (#5697)
    stored['fingerprint_version'] = FINGERPRINT_ALGORITHM_VERSION
    return stored
