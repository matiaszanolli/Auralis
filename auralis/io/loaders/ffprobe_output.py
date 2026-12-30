"""
Parse ffprobe's JSON output (#5326 shares the argv; this shares the parse).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import json
import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FfprobeFields:
    """The fields both probe paths read; ``None`` means ffprobe did not report it."""

    has_audio_stream: bool
    duration: float | None
    sample_rate: int | None
    channels: int | None
    codec: str | None
    bit_rate: int | None
    # Index of the selected audio stream within the container's stream list.
    # Used by the decoder to ensure probe and decode select the same stream.
    stream_index: int | None = None


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _to_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) else None


def parse_ffprobe_output(stdout: str) -> FfprobeFields:
    """Read duration and the primary audio stream's fields from ffprobe JSON.

    The one parse both ``ffmpeg_probe._probe_audio`` and
    ``audio_probe._get_info_with_ffprobe`` run. ffprobe reports a field it
    cannot determine as the string ``"N/A"``; each field degrades to ``None``
    on its own, so an unknown duration no longer discards a valid sample rate
    and channel count, and no field raises.

    Stream selection prefers the "primary" audio stream:
    1. Stream with disposition.default=1 (the default audio track)
    2. Stream with disposition.dub=1 (dub track)
    3. First audio stream by index (fallback)

    This ensures the probe and decoder select the same stream for multi-audio files.

    Raises ``json.JSONDecodeError`` for output that is not JSON.
    """
    probe_data = json.loads(stdout)
    duration = _to_float(probe_data.get('format', {}).get('duration'))

    audio_streams = [
        (idx, stream)
        for idx, stream in enumerate(probe_data.get('streams', []))
        if stream.get('codec_type') == 'audio'
    ]

    if not audio_streams:
        return FfprobeFields(False, duration, None, None, None, None, None)

    # Select primary stream: prefer default, then dub, then first by index
    selected_idx = 0
    for i, (idx, stream) in enumerate(audio_streams):
        disposition = stream.get('disposition', {})
        if disposition.get('default') == 1:
            selected_idx = i
            break
        if disposition.get('dub') == 1 and selected_idx == 0:
            # Prefer dub over first if no default found yet
            selected_idx = i

    chosen_stream = audio_streams[selected_idx][1]
    chosen_index = _to_int(chosen_stream.get('index'))
    if chosen_index is None:
        chosen_index = audio_streams[selected_idx][0]

    if len(audio_streams) > 1:
        import logging
        logging.getLogger(__name__).debug(
            f"Multi-audio file: {len(audio_streams)} streams found, "
            f"selected stream index {chosen_index} (disposition: {chosen_stream.get('disposition', {})})"
        )

    return FfprobeFields(
        has_audio_stream=True,
        duration=duration,
        sample_rate=_to_int(chosen_stream.get('sample_rate')),
        channels=_to_int(chosen_stream.get('channels')),
        codec=chosen_stream.get('codec_name'),
        bit_rate=_to_int(chosen_stream.get('bit_rate')),
        stream_index=chosen_index,
    )
