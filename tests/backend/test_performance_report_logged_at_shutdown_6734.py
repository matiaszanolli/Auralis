"""Backend shutdown logs what the mastering profiler measured (#6734).

The profiler wrapped ``AdaptiveMode.process`` but nothing in production read its report.
"""

import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "auralis-web" / "backend"))

from config.startup import shutdown  # noqa: E402

from auralis.core import hybrid_setup  # noqa: E402
from auralis.optimization.performance_optimizer import PerformanceOptimizer  # noqa: E402


@pytest.fixture
def optimizer(monkeypatch) -> PerformanceOptimizer:
    fresh = PerformanceOptimizer()
    monkeypatch.setattr(hybrid_setup, "get_performance_optimizer", lambda: fresh)
    return fresh


def _profiled_calls(optimizer: PerformanceOptimizer, count: int) -> None:
    wrapped = optimizer.profiler.time_function("AdaptiveMode.process")(lambda: None)
    for _ in range(count):
        wrapped()


@pytest.mark.asyncio
async def test_shutdown_logs_the_call_count(optimizer, caplog):
    _profiled_calls(optimizer, 3)

    with caplog.at_level(logging.INFO, logger=shutdown.logger.name):
        await shutdown._stop_components({})

    reported = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Performance:")]
    assert len(reported) == 1
    assert reported[0].startswith("Performance: AdaptiveMode.process: 3 calls, avg ")


def test_nothing_profiled_logs_nothing(optimizer, caplog):
    with caplog.at_level(logging.INFO, logger=shutdown.logger.name):
        shutdown._log_performance_report()

    assert caplog.records == []


def test_the_production_wrap_reports_under_the_method_name():
    from auralis.core.processing import AdaptiveMode

    assert getattr(AdaptiveMode, "_optimized", False)
    assert AdaptiveMode.process.__qualname__ == "AdaptiveMode.process"
