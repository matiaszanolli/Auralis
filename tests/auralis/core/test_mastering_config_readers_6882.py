"""Keep offline mastering and HybridProcessor settings tied to their own readers.

Count loads in processing code, excluding constructors of the configs themselves,
serialization and processor status reports. Quality measurements are legitimate
readers even though they are advisory. An attribute read establishes wiring,
not that changing every setting changes every render.
"""

import ast
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np
import pytest

from auralis.core.config.unified_config import UnifiedConfig
from auralis.core.hybrid_processor import HybridProcessor
from auralis.core.mastering_config import SimpleMasteringConfig
from auralis.core.simple_mastering import SimpleMasteringPipeline

_CORE = Path(__file__).resolve().parents[3] / "auralis/core"
_OFFLINE = (
    "simple_mastering.py", "mastering_prepare.py", "mastering_notch_context.py",
    "mastering_chunk_loop.py", "mastering_process_chunk.py",
    "mastering_branches/*.py", "stages/*.py",
)
_ONLINE = ("hybrid_setup.py", "analysis/target_generator.py", "processing/*.py")


def _readers(patterns: tuple[str, ...]) -> dict[str, set[str]]:
    sites: dict[str, set[str]] = {}
    for pattern in patterns:
        for path in _CORE.glob(pattern):
            tree = ast.parse(path.read_text(), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Attribute) or not isinstance(node.ctx, ast.Load):
                    continue
                if ast.unparse(node.value) in {"config", "self.config", "mode.config", "processor.config"}:
                    sites.setdefault(node.attr, set()).add(f"{path.name}:{node.lineno}")
    return sites


def _online_readers() -> dict[str, set[str]]:
    sites = _readers(_ONLINE)
    # Target generation reads the genre table through a config method. Only
    # count the indirection when both the caller and the field load exist.
    tree = ast.parse((_CORE / "config/unified_config.py").read_text())
    for method in ast.walk(tree):
        if isinstance(method, ast.FunctionDef) and method.name in {"get_genre_profile", "get_preset_profile"}:
            for node in ast.walk(method):
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load) and ast.unparse(node.value) == "self":
                    sites.setdefault(node.attr, set()).update(sites.get(method.name, set()))
    return sites


def _check(fields_to_read: set[str], sites: dict[str, set[str]]) -> None:
    missing = sorted(name for name in fields_to_read if not sites.get(name))
    assert not missing, f"No processing reader for {missing}. Wire the setting into its pipeline."


def test_offline_config_including_inherited_presets() -> None:
    _check({field.name for field in fields(SimpleMasteringConfig)}, _readers(_OFFLINE))


def test_hybrid_config_including_continuous_mode() -> None:
    _check(set(vars(UnifiedConfig())), _online_readers())


def test_orphans_are_detected_on_both_configs() -> None:
    @dataclass
    class ExtendedConfig(SimpleMasteringConfig):
        orphan_setting: float = 1.0

    online = UnifiedConfig()
    vars(online)["orphan_setting"] = 1.0
    with pytest.raises(AssertionError, match="orphan_setting"):
        _check({field.name for field in fields(ExtendedConfig)}, _readers(_OFFLINE))
    with pytest.raises(AssertionError, match="orphan_setting"):
        _check(set(vars(online)), _online_readers())


def _clip_threshold(threshold: float) -> float:
    config = SimpleMasteringConfig(HARMONIC_PRESERVATION_THRESHOLD=threshold)
    pipeline = SimpleMasteringPipeline(config)
    audio = np.random.default_rng(6882).normal(0, 0.05, (44100, 2)).astype(np.float32)
    fp = {"harmonic_ratio": 0.8, "pitch_stability": 0.8}
    _, info = pipeline._process(audio, fp, -12.0, 1.0, 44100, False)
    return float(next(s["threshold_db"] for s in info["stages"] if s["stage"] == "soft_clip"))


def test_offline_threshold_reaches_soft_clipper() -> None:
    assert _clip_threshold(0.4) > _clip_threshold(0.9)


def test_hybrid_config_reaches_continuous_measurement_gate() -> None:
    config = UnifiedConfig()
    config.quality_gate_enabled = True
    config.quality_gate_interval = 3
    processor = HybridProcessor(config)
    try:
        mode = processor.continuous_mode
        audio = np.zeros((128, 2), dtype=np.float32)
        mode._quality_gate_call_count = 1
        mode._record_quality_measurements(audio, audio)
        assert mode._quality_gate_call_count == 2
        config.quality_gate_enabled = False
        mode._record_quality_measurements(audio, audio)
        assert mode._quality_gate_call_count == 2
    finally:
        processor.close()
