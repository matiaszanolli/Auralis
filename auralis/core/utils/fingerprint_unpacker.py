"""
Fingerprint Unpacker
~~~~~~~~~~~~~~~~~~~~

Type-safe unpacker for 25D fingerprint dictionary.

Provides semantic property access instead of repeated fp.get() calls,
with centralized defaults and lazy evaluation.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from auralis.dsp.constants import SPECTRAL_CENTROID_HZ_DEFAULT
from dataclasses import dataclass

from ...analysis.fingerprint.audio_fingerprint_analyzer import require_finite
from ...analysis.fingerprint.schema import DIMENSION_NAMES
from ...dsp.utils.loudness_targets import DEFAULT_TARGET_LUFS

# The one table of values assumed for a dimension a fingerprint does not carry
# (a partial or old .25d cache, a failed analyzer). Raw `fp.get('<dim>', <n>)`
# fallbacks elsewhere re-typed these and had drifted apart (#5795): read them
# through FingerprintUnpacker, or fingerprint_default() where an unpacker is
# overkill. A site whose "default" is really a neutral element of its own
# computation (a band share that equals its ideal, a term in a sum) is not a
# fingerprint default and keeps its local value.
FINGERPRINT_DEFAULTS: dict[str, float] = {
    # A track with no measured loudness is assumed to sit at the default
    # target (#6226) — the value downstream target-derivation expects.
    'lufs': DEFAULT_TARGET_LUFS,
    'crest_db': 12.0,
    'bass_mid_ratio': 0.0,
    'sub_bass_pct': 0.05,
    'bass_pct': 0.15,
    'low_mid_pct': 0.10,
    'mid_pct': 0.20,
    'upper_mid_pct': 0.25,
    'presence_pct': 0.15,
    'air_pct': 0.10,
    'tempo_bpm': 120.0,
    'rhythm_stability': 0.5,
    'transient_density': 0.5,
    'silence_ratio': 0.0,
    'spectral_centroid': 0.5,
    # The SAME name in hertz, for the consumers that adapt EQ curves from a
    # raw centroid (#6219): the normalised 0.5 above and this value describe
    # the same default centre through two unit conventions. The hertz value
    # lives in dsp/constants.py so dsp-layer consumers need not import core.
    'spectral_centroid_hz': SPECTRAL_CENTROID_HZ_DEFAULT,
    'spectral_rolloff': 0.5,
    'spectral_flatness': 0.5,
    'harmonic_ratio': 0.5,
    'pitch_stability': 0.5,
    'chroma_energy': 0.5,
    'dynamic_range_variation': 0.5,
    'loudness_variation_std': 0.0,
    'peak_consistency': 0.5,
    'stereo_width': 0.5,
    'phase_correlation': 1.0,
}


@dataclass
class FingerprintUnpacker:
    """
    Type-safe unpacker for 25D fingerprint dictionary.

    Provides semantic property access instead of repeated fp.get() calls.
    Lazy extraction: only retrieves values when accessed.

    Fingerprint structure:
    - Dynamics (3D): LUFS, crest factor, bass/mid ratio
    - Frequency (7D): Energy distribution across 7 bands
    - Temporal (4D): Tempo, rhythm, transients, silence
    - Spectral (3D): Centroid, rolloff, flatness
    - Harmonic (3D): Harmonic ratio, pitch stability, chroma
    - Variation (3D): Dynamic range variation, loudness variation, peak consistency
    - Stereo (2D): Stereo width, phase correlation

    Total: 25 dimensions

    Usage:
        >>> unpacker = FingerprintUnpacker.from_dict(fp)
        >>> print(unpacker.lufs)  # Access via property
        -14.5
        >>> print(unpacker.bass_pct)
        0.23

    Benefits:
    - Type safety: Properties return typed values
    - Semantic access: unpacker.lufs instead of fp.get('lufs', <literal>)
    - Single source of truth for defaults
    - Lazy evaluation: Only extract what's needed
    - Better IDE autocomplete and type checking
    """

    _fp: dict[str, float]

    def __post_init__(self) -> None:
        # Partial fingerprints keep their defaults. Ignore unrelated metadata.
        require_finite(self.as_dict(), "mastering")

    def _get(self, key: str) -> float:
        return self._fp.get(key, FINGERPRINT_DEFAULTS[key])

    def __getattr__(self, name: str) -> float:
        """One accessor per schema dimension, so there is no list of them here."""
        if name not in DIMENSION_NAMES:
            raise AttributeError(name)
        return self._get(name)


    def as_dict(self) -> dict[str, float]:
        """Return the complete defaulted 25D numeric fingerprint, in schema order."""
        return {name: self._get(name) for name in DIMENSION_NAMES}

    @classmethod
    def from_dict(cls, fp: dict[str, float]) -> FingerprintUnpacker:
        """
        Create unpacker from raw fingerprint dict.

        Args:
            fp: Fingerprint dictionary with up to 25 dimensions

        Returns:
            FingerprintUnpacker instance

        Example:
            >>> fp = {'lufs': -12.5, 'crest_db': 10.0, 'bass_pct': 0.20}
            >>> unpacker = FingerprintUnpacker.from_dict(fp)
            >>> print(unpacker.lufs)
            -12.5
            >>> print(unpacker.bass_pct)
            0.20
            >>> print(unpacker.air_pct)  # Not in dict, uses default
            0.10
        """
        return cls(_fp=fp)


def fingerprint_default(dimension: str) -> float:
    """The assumed value of ``dimension`` when a fingerprint does not carry it."""
    return FINGERPRINT_DEFAULTS[dimension]
