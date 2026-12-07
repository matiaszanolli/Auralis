#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Chunk encode+persist NaN/Inf guard (#4895)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

ChunkedAudioProcessor had two independent encode-WAV-and-persist call paths:
process_chunk() went through WAVEncoder.encode_and_save() (validates
non-empty / isfinite), while get_wav_chunk_path() — the docstring-labeled
"PRIMARY output method for the unified architecture", actually hit on every
enhanced-playback request — went through the plain encode_to_wav() function,
which had no isfinite/empty-array check at all and would silently persist a
NaN/Inf-poisoned WAV to the on-disk cache.

Fixed by routing get_wav_chunk_path() through the same guarded
WAVEncoder.encode_and_save() primitive process_chunk() already used; #6468 then
deleted get_wav_chunk_path() outright, so these tests hold the guard on process_chunk().

:copyright: (C) 2026 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

backend_path = Path(__file__).parent.parent.parent / "auralis-web" / "backend"
sys.path.insert(0, str(backend_path))

from core.chunked_processor import ChunkedAudioProcessor  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from auralis.io.saver import save as save_audio  # noqa: E402


@pytest.fixture
def test_audio_file(tmp_path):
    """A short valid stereo WAV to drive a ChunkedAudioProcessor from."""
    duration = 20.0
    sample_rate = 44100
    num_samples = int(duration * sample_rate)
    t = np.linspace(0, duration, num_samples)
    audio = np.sin(2 * np.pi * 440.0 * t)
    audio_stereo = np.column_stack([audio, audio])

    filepath = tmp_path / "test_audio.wav"
    save_audio(str(filepath), audio_stereo, sample_rate, subtype="PCM_16")
    return str(filepath)


@pytest.fixture
def processor(test_audio_file):
    return ChunkedAudioProcessor(
        track_id=1,
        filepath=test_audio_file,
        preset="adaptive",
        intensity=1.0,
        chunk_cache={},
    )


class TestProcessChunkRejectsNonFiniteAudio:
    """A NaN/Inf render raises before anything reaches the on-disk cache."""

    @pytest.mark.parametrize("value", [np.nan, np.inf])
    def test_non_finite_audio_raises_instead_of_writing(self, processor, value):
        bad_chunk = np.full((4410, 2), value, dtype=np.float32)

        with patch.object(processor, "_process_chunk_core", return_value=bad_chunk), \
             patch(
                 "core.chunk_segment_extraction.extract_chunk_segment",
                 return_value=bad_chunk,
             ):
            with pytest.raises(ValueError, match="non-finite"):
                processor.process_chunk(0)

        assert not processor._path_cache.get_chunk_path(0).exists(), (
            "a non-finite WAV was written to the on-disk cache instead of raising before the write"
        )


class TestProcessChunkStillEncodesFiniteAudio:
    def test_finite_audio_round_trips_to_a_playable_wav(self, processor):
        from auralis.io.unified_loader import load_audio

        chunk_path, _ = processor.process_chunk(0)
        assert Path(chunk_path).stat().st_size > 44  # more than just a WAV header
        audio, sr = load_audio(chunk_path)
        assert np.isfinite(audio).all()
        assert sr == processor.sample_rate
