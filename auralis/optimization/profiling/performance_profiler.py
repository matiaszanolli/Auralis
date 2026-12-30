"""
Performance Profiler
~~~~~~~~~~~~~~~~~~~~

Performance profiling and monitoring for audio processing.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import threading
import time
from collections import defaultdict
from functools import wraps
from inspect import signature
from typing import Any
from collections.abc import Callable

import numpy as np

from ...utils.audio_validation import validate_audio_finite


def _check_audio_output(func: Callable[..., Any], audio_arg: str) -> Callable[..., Any]:
    """Capture the input contract before a stage can mutate its buffer."""
    parameters = signature(func)

    @wraps(func)
    def checked(*args: Any, **kwargs: Any) -> np.ndarray:
        audio = parameters.bind(*args, **kwargs).arguments[audio_arg]
        shape, dtype = audio.shape, audio.dtype
        result = func(*args, **kwargs)
        if not isinstance(result, np.ndarray):
            raise TypeError(f"{func.__qualname__} must return an audio array")
        if result.shape != shape:
            raise RuntimeError(
                f"Sample count mismatch after {func.__qualname__}: expected {shape}, got {result.shape}"
            )
        if result.dtype != dtype:
            raise RuntimeError(
                f"Audio dtype mismatch after {func.__qualname__}: expected {dtype}, got {result.dtype}"
            )
        return validate_audio_finite(result, context=func.__qualname__, repair=False)

    return checked


class PerformanceProfiler:
    """Performance profiling and monitoring"""

    def __init__(self) -> None:
        self.timings: dict[str, list[float]] = defaultdict(list)
        # Lifetime totals: ``timings`` keeps only a recent window, so counts and sums come from here.
        self.counters: dict[str, int] = defaultdict(int)
        self.total_time_ms: dict[str, float] = defaultdict(float)
        self.lock = threading.RLock()

    def time_function(
        self, func_name: str, *, audio_arg: str | None = None
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Time calls. Naming an audio input opts into shape, dtype and finite checks."""
        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            run = _check_audio_output(func, audio_arg) if audio_arg is not None else func

            @wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                start_time = time.perf_counter()
                try:
                    return run(*args, **kwargs)
                finally:
                    end_time = time.perf_counter()
                    execution_time = (end_time - start_time) * 1000  # ms

                    with self.lock:
                        self.timings[func_name].append(execution_time)
                        self.counters[f"{func_name}_calls"] += 1
                        self.total_time_ms[func_name] += execution_time

                        # Keep only recent timings
                        if len(self.timings[func_name]) > 1000:
                            self.timings[func_name] = self.timings[func_name][-500:]

            return wrapper
        return decorator

    def get_performance_report(self) -> dict[str, Any]:
        """Generate performance report"""
        with self.lock:
            report = {}

            for func_name, times in self.timings.items():
                if times:
                    report[func_name] = {
                        'avg_time_ms': np.mean(times),
                        'min_time_ms': np.min(times),
                        'max_time_ms': np.max(times),
                        'std_time_ms': np.std(times),
                        'total_calls': self.counters[f"{func_name}_calls"],
                        'total_time_ms': self.total_time_ms[func_name],
                    }

            return report
