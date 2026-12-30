"""Exercise the actual native FFT, loader, schema and sidecar boundary together."""
import numpy as np
import pytest
import soundfile as sf

from auralis.__version__ import FINGERPRINT_ALGORITHM_VERSION
from auralis.analysis.fingerprint import track_audio, windows
from auralis.analysis.fingerprint.audio_fingerprint_analyzer import AudioFingerprintAnalyzer
from auralis.analysis.fingerprint.fingerprint_storage import FingerprintStorage
from auralis.analysis.fingerprint.preloaded_fingerprint import fingerprint_preloaded
from auralis.analysis.fingerprint.rust_fingerprint import compute_fingerprint_schema
from auralis.analysis.fingerprint.windowed_compute import compute_windowed_fingerprint


@pytest.mark.parametrize("rate,hz", [(48000, 6000), (48000, 15000), (44100, 15000), (16000, 6000)])
@pytest.mark.parametrize("whole", [True, False])
def test_native_bands_match_a_single_full_rate_fft(tmp_path, monkeypatch, rate, hz, whole):
    monkeypatch.setattr(track_audio, "FINGERPRINT_SEGMENT_S", 2)
    if not whole:
        monkeypatch.setattr(windows, "FINGERPRINT_FULL_TRACK_MAX_S", 1)
    monkeypatch.setattr(FingerprintStorage, "_get_cache_dir", staticmethod(lambda: tmp_path))
    t = np.arange(rate * 5) / rate
    source = (0.1 * (np.sin(2*np.pi*500*t) + np.sin(2*np.pi*hz*t))).astype(np.float32)
    source[:rate] += 0.05 * np.sin(2*np.pi*100*t[:rate])
    expected = compute_fingerprint_schema(source, rate)
    stereo = np.column_stack([source, source])
    path = tmp_path / "track.wav"
    sf.write(path, stereo, rate, subtype="FLOAT")
    analyzer = AudioFingerprintAnalyzer()
    for fp in (analyzer.analyze(stereo, rate), fingerprint_preloaded(analyzer, stereo, rate),
               compute_windowed_fingerprint(analyzer, path),
               compute_windowed_fingerprint(analyzer, path, stereo.T, rate)):
        assert fp and len(fp) == 25
        shares = [key for key in fp if key.endswith("_pct")]
        assert len(shares) == 7
        assert sum(fp[key] for key in shares) == pytest.approx(1.0, abs=1e-6)
        assert fp["air_pct"] == pytest.approx(0.49 if hz == 15000 else 0, abs=0.02)
        for key in [*shares, "bass_mid_ratio", "spectral_centroid", "spectral_rolloff"]:
            assert fp[key] == pytest.approx(expected[key], abs=1e-5)
    FingerprintStorage.save(path, fp, {}, sample_rate=rate, duration=5.0)
    cached = FingerprintStorage.load(path)
    assert cached and cached[0]["fingerprint_version"] == FINGERPRINT_ALGORITHM_VERSION >= 19
    assert cached[0]["air_pct"] == pytest.approx(expected["air_pct"])
