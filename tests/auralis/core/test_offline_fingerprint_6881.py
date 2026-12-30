"""Reject invalid dimensions before offline mastering can smooth them (#6881)."""

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
import soundfile as sf

from auralis.analysis.fingerprint.audio_fingerprint_analyzer import FingerprintUnavailable
from auralis.analysis.fingerprint.fingerprint_service import FingerprintService
from auralis.analysis.fingerprint.fingerprint_storage import FingerprintStorage
from auralis.core.simple_mastering import SimpleMasteringPipeline
from auralis.core.utils.fingerprint_unpacker import FingerprintUnpacker


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_nonfinite_dimension(bad: float) -> None:
    with pytest.raises(FingerprintUnavailable, match="harmonic_ratio"):
        FingerprintUnpacker.from_dict({"harmonic_ratio": bad})


def test_partial_fingerprint_ignores_metadata() -> None:
    fp = FingerprintUnpacker.from_dict({"lufs": -13.0, "_metadata": np.nan})
    assert fp.lufs == -13.0
    assert fp.crest_db == 12.0


def test_master_file_rejects_bad_database_hit(tmp_path: Path) -> None:
    source = tmp_path / "input.wav"
    output = tmp_path / "output.wav"
    sf.write(source, np.zeros(44100, dtype=np.float32), 44100)
    pipeline = SimpleMasteringPipeline()
    with patch.object(FingerprintService, "_load_from_database", return_value={"bass_pct": np.nan}):
        try:
            with pytest.raises(FingerprintUnavailable, match="bass_pct"):
                pipeline.master_file(str(source), str(output), verbose=False)
        finally:
            pipeline.close()
    assert not output.exists()


def test_corrupt_sidecar_triggers_reanalysis(tmp_path: Path) -> None:
    source = tmp_path / "input.wav"
    sf.write(source, np.zeros(44100, dtype=np.float32), 44100)
    fp = FingerprintUnpacker.from_dict({}).as_dict()
    service = FingerprintService(db_path=tmp_path / "library.db")
    try:
        with patch.object(FingerprintStorage, "_get_cache_dir", return_value=tmp_path):
            FingerprintStorage.save(source, fp, {}, sample_rate=44100, duration=1.0)
            assert FingerprintStorage.load(source)
            fp["lufs"] = np.nan
            FingerprintStorage.save(source, fp, {}, sample_rate=44100, duration=1.0)
            with patch.object(service, "_compute_fingerprint", return_value=None) as compute:
                assert service.get_or_compute(source) is None
                compute.assert_called_once_with(source, None, None)
    finally:
        service.close()
