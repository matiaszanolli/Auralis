"""Transient Shaper Stage — restore kick/bass attack on compressed low-end."""

from typing import TYPE_CHECKING, Any

import numpy as np

from . import MIN_AUDIBLE_BOOST_DB, no_op

from ..dsp import TransientShaper
from ..processing.cross_dimensional_guard import smooth_gate
from ..utils import SmoothCurveUtilities

if TYPE_CHECKING:
    from ..mastering_config import SimpleMasteringConfig


def apply(
    audio: np.ndarray,
    bass_pct: float,
    low_mid_pct: float,
    crest_db: float,
    intensity: float,
    sample_rate: int,
    verbose: bool,
    config: 'SimpleMasteringConfig',
) -> tuple[np.ndarray, dict[str, Any] | None]:
    """Restore kick/bass attack on compressed low-end.

    Activates when the overall crest factor suggests the bass/lo-mid bands
    have been compressed flat. Global crest <= TRANSIENT_ACTIVATE_CREST_DB is
    a strong signal that the low end has been levelled.

    Args:
        audio: Audio array [channels, samples]
        bass_pct: Fingerprint bass percentage (0-1)
        low_mid_pct: Fingerprint low-mid percentage (0-1)
        crest_db: Global crest factor in dB
        intensity: Processing intensity 0.0-1.0
        sample_rate: Audio sample rate in Hz
        verbose: Print progress
        config: SimpleMasteringConfig instance for threshold constants

    Returns:
        (processed_audio, stage_info) or (audio, None) if stage did not fire
    """
    threshold = config.TRANSIENT_ACTIVATE_CREST_DB
    if crest_db >= threshold:
        return no_op(audio)

    # Compressed-ness factor: 0 at threshold, 1 at very compressed (8 dB)
    compress_factor = SmoothCurveUtilities.ramp_to_s_curve(
        threshold - crest_db, 0.0, threshold - 8.0
    )

    max_boost = config.TRANSIENT_MAX_BOOST_DB * intensity
    boost_db = max_boost * compress_factor

    if boost_db < MIN_AUDIBLE_BOOST_DB:
        return no_op(audio)

    # On already bass-dominant material a full attack boost on the low band
    # piles more energy onto the band that is already loudest, feeding the
    # limiter and reading as low-end overdrive. Taper the bass-band boost as
    # bass dominance climbs past ~50% (down to 0.6× at fully bass-dominated),
    # so we restore *snap* without inflating the bass further. The lo-mid band
    # is left at full boost — that's where kick/snare attack definition lives.
    bass_dominance = np.clip((bass_pct - 0.50) / 0.30, 0.0, 1.0)
    bass_band_boost = boost_db * (1.0 - 0.4 * bass_dominance)

    # Copy (not alias) so the both-bands-skipped path returns an independent
    # array, matching the bypass paths above (#4129). The copy is cheap next to
    # the sosfiltfilt filtering in the firing path.
    processed = audio.copy()
    # A band with essentially no energy has nothing to shape; the boost fades in over 0.04-0.06 of the spectrum
    # instead of switching on at 0.05 (a hard `>=` gate: 0.0499 -> 0.0501 went from absent to full, #6304).
    bass_boost = bass_band_boost * smooth_gate(bass_pct, 0.04, 0.06)
    if bass_boost >= MIN_AUDIBLE_BOOST_DB:
        processed = TransientShaper.apply(
            processed, sample_rate,
            band_low_hz=config.TRANSIENT_BASS_LOW_HZ,
            band_high_hz=config.TRANSIENT_BASS_HIGH_HZ,
            attack_boost_db=bass_boost,
            fast_ms=config.TRANSIENT_FAST_MS,
            slow_ms=config.TRANSIENT_SLOW_MS,
        )

    # Lo-mid band — slightly gentler boost (lo-mid attacks are less critical)
    lo_mid_boost = boost_db * 0.7 * smooth_gate(low_mid_pct, 0.04, 0.06)
    if lo_mid_boost >= MIN_AUDIBLE_BOOST_DB:
        processed = TransientShaper.apply(
            processed, sample_rate,
            band_low_hz=config.TRANSIENT_LO_MID_LOW_HZ,
            band_high_hz=config.TRANSIENT_LO_MID_HIGH_HZ,
            attack_boost_db=lo_mid_boost,
            fast_ms=config.TRANSIENT_FAST_MS,
            slow_ms=config.TRANSIENT_SLOW_MS,
        )

    if verbose:
        print(
            f"   Transient shaper: +{boost_db:.1f} dB attack on "
            f"{config.TRANSIENT_BASS_LOW_HZ:.0f}-{config.TRANSIENT_BASS_HIGH_HZ:.0f}Hz "
            f"(crest {crest_db:.1f} dB)"
        )

    return processed, {
        'stage': 'transient_shaper',
        'boost_db': boost_db,
        'crest_db': crest_db,
    }
