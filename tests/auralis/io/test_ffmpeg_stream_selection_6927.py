"""Probe and decode must refer to the same container stream."""
import json
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

from auralis.io.loaders.ffmpeg_probe import _probe_audio
from auralis.io.loaders.ffmpeg_stream_decode import decode_to_wav
from auralis.io.loaders.ffprobe_output import parse_ffprobe_output
from auralis.io.unified_loader import load_audio


def test_absolute_index_takes_precedence_over_array_offset():
    fields = parse_ffprobe_output(json.dumps({"streams": [{"codec_type": "audio", "index": 3}]}))
    assert fields.stream_index == 3


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs FFmpeg")
@pytest.mark.parametrize("extra_audio", [False, True])
def test_text_first_m4a_decodes_the_probed_default(tmp_path, extra_audio):
    text = tmp_path / "text.srt"
    text.write_text("1\n00:00:00,000 --> 00:00:01,000\ncaption\n")
    path = tmp_path / "tracks.m4a"
    cmd = ["ffmpeg", "-v", "error", "-i", str(text),
           "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1",
           "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1",
           "-map", "0:s", "-map", "1:a"]
    if extra_audio:
        cmd += ["-map", "2:a", "-ac:a:1", "2", "-disposition:a:1", "0"]
    subprocess.run([*cmd, "-disposition:a:0", "default", "-c:a", "aac", "-c:s", "mov_text",
                    "-f", "mp4", str(path)], check=True)
    probe = _probe_audio(path)
    assert probe["stream_index"] == 1
    disk = decode_to_wav(path, str(tmp_path))
    for audio, rate in (load_audio(str(path)), sf.read(disk)):
        assert rate == probe["sample_rate"] == 44100
        assert audio.squeeze().ndim == probe["channels"] == 1
        magnitudes = np.abs(np.fft.rfft(audio.squeeze()[:rate]))
        assert np.argmax(magnitudes) == 440
