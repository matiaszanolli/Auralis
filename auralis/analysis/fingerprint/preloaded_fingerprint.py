"""
Fingerprint a decoded in-memory buffer by the same rule as every other 25D producer (#6114).

A whole-file processing job hands ``ContinuousMode`` the entire decoded file, and that mode used to
fingerprint all of it: O(duration) memory and CPU (a 1 h mix needed about 8 GB on top of the audio).
Every other producer follows ``analyses_whole_track``: a track up to ``FINGERPRINT_FULL_TRACK_MAX_S``
is analysed in full, a longer one through the body window plus two probes whose median corrects the
loudness and crest (#4595). This applies that rule to a buffer that is already in memory.

The whole-track branch reserves from ``analysis_budget`` so concurrent jobs and the background
queue cannot exceed the ~3.4 GB cap together (#6364).
"""

import numpy as np
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from .analysis_budget import analysis_budget
from .audio_fingerprint_analyzer import spectrum_options
from .windowed_compute import _apply_probe_correction
from .windowed_loading import crop_preloaded_windows
from .windows import analyses_whole_track


@contextmanager
def _maybe_reserve(
    minutes: float,
    *,
    interactive: bool = False,
    should_stop: Callable[[], bool] | None = None,
) -> Iterator[None]:
    """Context manager that reserves from analysis_budget if minutes > 0."""
    if minutes > 0:
        with analysis_budget.reserve(minutes, interactive=interactive, should_stop=should_stop):
            yield
    else:
        yield


def fingerprint_preloaded(
    analyzer: object,
    audio: np.ndarray,
    sr: int,
    *,
    interactive: bool = False,
    should_stop: Callable[[], bool] | None = None,
) -> dict[str, float]:
    """The analyzer's fingerprint of ``audio`` (``(samples,)`` or ``(samples, channels)``).

    Exceptions from the analyzer (``FingerprintUnavailable``) propagate: an engine failure must
    never read as "nothing to fingerprint".

    If ``interactive`` is True, the analysis jumps ahead of the background queue.
    ``should_stop`` lets a caller abort while waiting for the budget gate.
    """
    total_s = audio.shape[0] / sr if sr > 0 else 0.0

    if sr <= 0 or analyses_whole_track(total_s):
        # Whole-track analysis: reserve from the budget proportional to duration.
        minutes = total_s / 60.0
        with _maybe_reserve(minutes, interactive=interactive, should_stop=should_stop):
            return analyzer.analyze(audio, sr)  # type: ignore[attr-defined, no-any-return]

    # Windowed branch (longer tracks): small memory footprint, no budget needed.
    # crop_preloaded_windows takes librosa layout (channels, samples); .T is a view, not a copy.
    options = spectrum_options(analyzer)
    body, rate, probes = crop_preloaded_windows(audio.T if audio.ndim == 2 else audio, sr, **options)
    fingerprint: dict[str, float] = analyzer.analyze(body, rate, **options)  # type: ignore[attr-defined]
    _apply_probe_correction(fingerprint, body, probes)
    return fingerprint
