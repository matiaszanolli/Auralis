"""Audio diagnostics on the live profiling decorator (#6883)."""

import numpy as np
import pytest

from auralis.core import hybrid_setup
from auralis.optimization.profiling.performance_profiler import PerformanceProfiler
from auralis.utils.logging import ModuleError


def test_adaptive_wrapper_catches_dropped_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    class ShortMode:
        def process(self, target_audio: np.ndarray, eq_processor: object) -> np.ndarray:
            return target_audio[:-1]

    monkeypatch.setattr(hybrid_setup, "AdaptiveMode", ShortMode)
    monkeypatch.setenv("AURALIS_VALIDATE_PROFILED_AUDIO", "1")
    hybrid_setup.apply_module_optimizations()
    audio = np.zeros((257, 2), dtype=np.float32)
    with pytest.raises(RuntimeError, match="Sample count mismatch"):
        ShortMode().process(audio, None)
    with pytest.raises(RuntimeError, match="Sample count mismatch"):
        ShortMode().process(target_audio=audio, eq_processor=None)


def test_dtype_and_failed_calls_are_recorded() -> None:
    profiler = PerformanceProfiler()

    @profiler.time_function("cast", audio_arg="audio")
    def cast(audio: np.ndarray) -> np.ndarray:
        return audio.astype(np.float64)

    with pytest.raises(RuntimeError, match="dtype mismatch"):
        cast(np.zeros(32, dtype=np.float32))
    assert profiler.get_performance_report()["cast"]["total_calls"] == 1


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_finite_check_is_opt_in(value: float) -> None:
    profiler = PerformanceProfiler()

    def passthrough(audio: np.ndarray) -> np.ndarray:
        return audio

    audio = np.array([0.0, value], dtype=np.float32)
    assert profiler.time_function("unchecked")(passthrough)(audio) is audio
    checked = profiler.time_function("checked", audio_arg="audio")(passthrough)
    with pytest.raises(ModuleError, match="passthrough"):
        checked(audio)
    valid = np.zeros((257, 2), dtype=np.float64)
    assert checked(valid) is valid
