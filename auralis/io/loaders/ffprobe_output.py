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
    """Read duration and the first audio stream's fields from ffprobe JSON.

    The one parse both ``ffmpeg_probe._probe_audio`` and
    ``audio_probe._get_info_with_ffprobe`` run. ffprobe reports a field it
    cannot determine as the string ``"N/A"``; each field degrades to ``None``
    on its own, so an unknown duration no longer discards a valid sample rate
    and channel count, and no field raises.

    Raises ``json.JSONDecodeError`` for output that is not JSON.
    """
    probe_data = json.loads(stdout)
    duration = _to_float(probe_data.get('format', {}).get('duration'))
    for stream in probe_data.get('streams', []):
        if stream.get('codec_type') == 'audio':
            return FfprobeFields(
                has_audio_stream=True,
                duration=duration,
                sample_rate=_to_int(stream.get('sample_rate')),
                channels=_to_int(stream.get('channels')),
                codec=stream.get('codec_name'),
                bit_rate=_to_int(stream.get('bit_rate')),
            )
    return FfprobeFields(False, duration, None, None, None, None)
