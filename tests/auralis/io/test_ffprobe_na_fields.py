"""ffprobe reports an undeterminable field as "N/A"; both probe paths share one parse.

Before the shared ``parse_ffprobe_output``, ``format.duration == "N/A"`` made
``ffmpeg_probe._probe_audio`` discard a valid sample rate and channel count
(``float('N/A')`` raised before the stream loop, so ``_probe_or_fail`` refused a
playable file as corrupted), and made ``audio_probe._get_info_with_ffprobe``
escape with a bare ``ValueError``.

:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from auralis.io import audio_probe
from auralis.io.loaders import ffmpeg_probe
from auralis.io.loaders.ffprobe_output import FfprobeFields, parse_ffprobe_output


def _ffprobe_json(duration: str, sample_rate: str = "44100", channels: object = 2) -> str:
    return json.dumps({
        "format": {"duration": duration},
        "streams": [
            {"codec_type": "video", "codec_name": "mjpeg"},
            {
                "codec_type": "audio",
                "codec_name": "flac",
                "sample_rate": sample_rate,
                "channels": channels,
                "bit_rate": "N/A",
            },
        ],
    })


def _completed(stdout: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=["ffprobe"], returncode=0, stdout=stdout, stderr="")


def test_parse_keeps_stream_fields_when_duration_is_na() -> None:
    assert parse_ffprobe_output(_ffprobe_json("N/A")) == FfprobeFields(
        has_audio_stream=True,
        duration=None,
        sample_rate=44100,
        channels=2,
        codec="flac",
        bit_rate=None,
    )


def test_parse_reports_each_na_field_as_none() -> None:
    fields = parse_ffprobe_output(_ffprobe_json("12.5", sample_rate="N/A", channels="N/A"))
    assert (fields.duration, fields.sample_rate, fields.channels) == (12.5, None, None)


def test_parse_without_audio_stream() -> None:
    fields = parse_ffprobe_output(json.dumps({"format": {"duration": "3.0"}, "streams": []}))
    assert fields == FfprobeFields(False, 3.0, None, None, None, None)


def test_parse_non_json_raises_decode_error() -> None:
    with pytest.raises(json.JSONDecodeError):
        parse_ffprobe_output("not json")


def test_probe_audio_keeps_rate_and_channels_when_duration_is_na(tmp_path: Path) -> None:
    path = tmp_path / "track.m4a"
    path.write_bytes(b"")
    with patch.object(ffmpeg_probe.subprocess, "run", return_value=_completed(_ffprobe_json("N/A"))):
        result = ffmpeg_probe._probe_audio(path)
    assert result == {"duration": None, "sample_rate": 44100, "channels": 2}


def test_info_path_reports_na_duration_as_zero_instead_of_raising(tmp_path: Path) -> None:
    path = tmp_path / "track.m4a"
    path.write_bytes(b"")
    with (
        patch.object(audio_probe, "check_ffprobe", return_value=True),
        patch.object(audio_probe.subprocess, "run", return_value=_completed(_ffprobe_json("N/A"))),
    ):
        info = audio_probe._get_info_with_ffprobe(path)
    assert info == {
        "sample_rate": 44100,
        "channels": 2,
        "duration_seconds": 0.0,
        "codec": "flac",
        "bit_rate": 0,
    }
