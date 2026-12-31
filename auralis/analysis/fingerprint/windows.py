"""
Fingerprint analysis window geometry
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Where in a track the fingerprint is measured, and at what rate. These were
function-local variables inside ``compute_windowed_fingerprint`` (a 300-line
function) and a second ``_TARGET_SR = 22050`` in ``audio_fingerprint_analyzer``.
The 90 s body window matters beyond tidiness: the multi-window study that chose
it showed LUFS bias moving with the window (single window RMSE 1.96 dB vs
1.07 dB with the probes below).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from pathlib import Path

import numpy as np

#: Every input is normalised to this rate before analysis, so the same file yields
#: the same fingerprint however it was loaded (#3657). librosa's native analysis
#: rate; halves the data for 44.1 kHz files.
FINGERPRINT_SAMPLE_RATE: int = 22050

#: Tracks up to this long are analysed whole: analysis is a property of the
#: entire track, and a 90 s window cannot see a track's loudness variation, its
#: dynamics over time or its section-to-section spectrum (measured on four
#: reference records: window vs whole-track ``crest_db`` ranked a flat master
#: above an excellent one). 900 s keeps the largest buffer at ~160 MB
#: (stereo float32 at ``FINGERPRINT_SAMPLE_RATE``) per fingerprint worker; the
#: queue runs up to dozens of workers, so this bounds peak memory, it is not a
#: musical limit. Longer files (DJ mixes, podcasts) keep the body + probe
#: windows below.
FINGERPRINT_FULL_TRACK_MAX_S: float = 900.0

#: A whole track is decoded in segments of this length, so the buffer at the
#: file's NATIVE rate (a 24/192 file is 25x the 22.05 kHz size) never exceeds
#: one segment.
FINGERPRINT_SEGMENT_S: float = 60.0

#: Extra audio decoded on each side of a segment and trimmed off after
#: resampling, so the resampler's edge response never lands in the result and
#: the segments join without a seam. A whole number of seconds keeps the trim an
#: exact sample count at every rate.
FINGERPRINT_SEGMENT_MARGIN_S: float = 1.0

#: Length of the full 25D analysis window ("body") for a track longer than
#: ``FINGERPRINT_FULL_TRACK_MAX_S``, or one whose duration is unknown, in seconds.
FINGERPRINT_BODY_WINDOW_S: float = 90.0

#: Length of each lightweight LUFS/crest probe window, in seconds.
FINGERPRINT_PROBE_WINDOW_S: float = 30.0

#: Where the body window is centred, as a fraction of the track duration. It is
#: the most likely span to represent the track's timbral character.
FINGERPRINT_BODY_POSITION: float = 0.50

#: Where the two probe windows start, as fractions of the track duration. Their
#: LUFS/crest are medianed with the body's to correct a single-window bias when
#: the body lands on an ambient or instrumental intro.
FINGERPRINT_PROBE_POSITIONS: tuple[float, float] = (0.25, 0.75)


def probe_duration_s(audio_path: Path) -> float | None:
    """Track length from the container header, without decoding; None if unreadable.

    The one duration probe for the fingerprint loaders (#6393): FFmpeg-only
    containers go through ffprobe, everything else through the soundfile
    header. Any probe failure is None so callers fall back to the bounded
    body window instead of guessing a duration.
    """
    from auralis.io.formats import FFMPEG_FORMATS

    try:
        if audio_path.suffix.lower() in FFMPEG_FORMATS:
            from auralis.io.loaders.ffmpeg_probe import _probe_audio

            duration = _probe_audio(audio_path).get('duration')
            return float(duration) if duration else None
        import soundfile as sf

        with sf.SoundFile(str(audio_path)) as handle:
            return float(handle.frames) / float(handle.samplerate)
    except Exception:
        return None


def analyses_whole_track(total_s: float | None) -> bool:
    """True when a track of *total_s* seconds is analysed in full, not windowed."""
    return total_s is not None and 0.0 < total_s <= FINGERPRINT_FULL_TRACK_MAX_S


def window_offset_s(fraction: float, total_s: float, window_s: float) -> float:
    """Start time of a *window_s*-long window placed at *fraction* of *total_s*,
    pulled back so the window never runs past the end of the track."""
    return min(fraction * total_s, max(0.0, total_s - window_s))


def stereo_window(window: np.ndarray) -> np.ndarray:
    """Fold a (channels, samples) window to at most two channels (#5711).

    Every window -- body and probes, whichever loader produced it -- goes
    through this, so the body's spectral analysis and the probes' LUFS/crest
    see the same signal and a 5.1 FLAC fingerprints like the same mix as M4A
    (whose FFmpeg decode already applies ``-ac 2``). Canonical 5.1/7.1 uses the
    BS.775 matrix (Center and surrounds included, LFE dropped). A count that
    does not identify its layout (quad, 5.0, ...) keeps its first two channels,
    as the analyzer always did, rather than guessing a matrix. Mono, stereo and
    1-D input pass through unchanged.
    """
    if window.ndim != 2 or window.shape[0] <= 2:
        return window
    from auralis.io.processing import downmix_to_stereo, requires_layout_aware_downmix

    if requires_layout_aware_downmix(window.shape[0]):
        return window[:2]
    return np.ascontiguousarray(downmix_to_stereo(window.T).T)
