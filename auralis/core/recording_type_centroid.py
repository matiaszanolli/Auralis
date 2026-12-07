"""
Recording-type centroid helper
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Its own module so the parameter tables can use it without importing the
detector, which imports them back (offline scripts only, #4873).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from ..analysis.fingerprint.schema import centroid_to_hz


def _centroid_hz(
    fingerprint: dict[str, float],
    default_normalized: float | None = None,
) -> float | None:
    """Spectral centroid in Hz from the normalized 25D dimension.

    The single denormalization point for this class (#4538). ``_classify()``
    was fixed in 7f937cca to use ``centroid_to_hz`` (8 kHz), but the three
    parameter generators kept a hand-rolled ``* 20000`` and so drove every
    per-recording-type EQ decision from a value 2.5x too large. Re-deriving Hz
    at four call sites inside one class is the mechanism of that bug, so the
    derivation now lives here and nowhere else.

    Args:
        fingerprint: 25D fingerprint dict, ``spectral_centroid`` normalized 0-1.
        default_normalized: Fallback in *normalized* units (not Hz), so a
            missing key still round-trips through ``centroid_to_hz``.

    Returns:
        Centroid in Hz, or ``None`` when the key is absent and no default was
        supplied — callers gate their fine-tuning on that.
    """
    value = fingerprint.get('spectral_centroid', default_normalized)
    if value is None:
        return None
    return centroid_to_hz(value)
