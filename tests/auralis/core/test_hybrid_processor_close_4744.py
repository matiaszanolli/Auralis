"""Eviction must not infer resource ownership from processor attributes (#6793)."""

from unittest.mock import Mock, patch

from auralis.core.config import UnifiedConfig
from auralis.core.hybrid_processor import HybridProcessor


def test_close_does_not_forward_to_attached_components() -> None:
    processor = HybridProcessor(UnifiedConfig())
    component = Mock()
    processor.content_analyzer = component
    processor.close()
    processor.close()
    component.close.assert_not_called()
    assert processor.content_analyzer is component


def test_close_leaves_the_shared_optimizer_alone() -> None:
    first = HybridProcessor(UnifiedConfig())
    second = HybridProcessor(UnifiedConfig())
    assert first.performance_optimizer is second.performance_optimizer
    with patch.object(second.performance_optimizer, "close", create=True) as close:
        first.close()
        close.assert_not_called()


class TestTheDocumentationIsHonest:
    def test_no_call_site_still_claims_a_thread_pool_is_reclaimed(self) -> None:
        """The five files whose #3746 comments described a live executor."""
        from pathlib import Path

        repo = Path(__file__).resolve().parents[3]
        files = [
            repo / "auralis" / "core" / "hybrid_processor.py",
            repo / "auralis-web" / "backend" / "core" / "processor_pool.py",
            repo / "auralis-web" / "backend" / "core" / "processor_factory.py",
            repo / "auralis-web" / "backend" / "core" / "processing_engine.py",
            # config/startup became a package (#5236); check all of it.
            *sorted((repo / "auralis-web" / "backend" / "config" / "startup").glob("*.py")),
        ]
        offenders = []
        for path in files:
            for lineno, line in enumerate(path.read_text().splitlines(), start=1):
                lowered = line.lower()
                # A present-tense claim that closing reclaims threads. Historical
                # references ("#3746 also cited...", "that executor is gone") are
                # fine and are what these comments were rewritten into.
                if "release thread pools" in lowered or "release evicted thread pools" in lowered:
                    offenders.append(f"{path.name}:{lineno}")
        assert not offenders, (
            f"still describing close() as a thread-pool reclaim: {offenders}"
        )
