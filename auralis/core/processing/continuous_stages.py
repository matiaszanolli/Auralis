"""
Continuous-Mode DSP Stage Sequence
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The ordered DSP pipeline ``ContinuousMode`` runs, one method per stage: each
applies a single DSP operation, then the cross-dimensional guard that keeps that
operation from disturbing a dimension it was not asked to touch.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)

Split out of ``continuous_mode.py`` as a mixin (#4254). The class file was 789
lines holding three separable jobs — parameter resolution, this stage sequence,
and the DSP primitives it drives. Mixed in rather than composed because every
stage reads processor state (``self.config``, the journal, the sampled quality
measurements) and the individual methods must stay directly callable and
monkeypatchable, which the existing stage-order tests rely on. Same reasoning as
``AudioPlayer``'s mixins in ``player/``.
"""

from collections.abc import Callable
from typing import Any

import numpy as np

from ...dsp.basic import amplify
from ...utils.logging import debug
from .base import StereoWidthProcessor
from .continuous_dsp_ops import ContinuousDSPOpsMixin
from .continuous_quality import ContinuousQualityMixin
from .continuous_guards import (
    EQ_DRIFT_KNEE_END,
    EQ_DRIFT_KNEE_START,
    GUARD_EPSILON_BLEND,
    GUARD_EPSILON_DB,
    MAX_PHASE_BLEND,
    PHASE_DROP_KNEE_END,
    PHASE_DROP_KNEE_START,
    PHASE_LEVEL_KNEE_END,
    PHASE_LEVEL_KNEE_START,
    _apply_spectral_tilt_correction,
    _quick_3band,
    tilt_correction_db,
)
from .cross_dimensional_guard import (
    STAGE_DYNAMICS,
    STAGE_EQ,
    STAGE_INPUT,
    STAGE_NORMALIZATION,
    STAGE_STEREO,
    CrossDimensionalGuard,
    smooth_gate,
)
from .stage_snapshot import PipelineJournal
from ...dsp.dynamics.soft_clipper import soft_clip
from ...dsp.utils.conversion import db_to_amplitude

# Inter-stage peak clipping prevention threshold (matches offline Stage 1: -0.5 dBFS)
# Applied after high-gain stages (EQ, dynamics) to prevent compounding distortion
# before the final brick-wall limiter (#6874).
INTER_STAGE_PEAK_THRESHOLD_DB: float = -0.5


def _check_and_reduce_peak(
    audio: np.ndarray,
    threshold_db: float = INTER_STAGE_PEAK_THRESHOLD_DB,
) -> np.ndarray:
    """
    Check peak level and apply soft-clipping if above threshold.

    Mirrors offline Stage 1 peak reduction (`mastering_process_chunk.py:53-63`).
    Only activates when peak exceeds threshold, preserving dynamics below it.

    Args:
        audio: Input audio array
        threshold_db: Peak threshold in dBFS (default -0.5 dBFS)

    Returns:
        Audio with peaks reduced if they exceeded threshold
    """
    # Quick peak check - if already below threshold, return copy (matching no_op contract)
    peak_abs = float(np.max(np.abs(audio)))
    if peak_abs <= 0.0:
        return audio.copy()

    peak_db = float(20 * np.log10(peak_abs))
    if peak_db <= threshold_db:
        return audio.copy()

    # Apply soft-clipping to reduce peak
    threshold_linear = db_to_amplitude(threshold_db)
    processed = soft_clip(audio, threshold=threshold_linear, ceiling=min(0.99, threshold_linear * 1.05))
    return processed


class ContinuousStagesMixin(ContinuousQualityMixin, ContinuousDSPOpsMixin):
    """The guarded DSP stage sequence, mixed into :class:`ContinuousMode`.

    Layered on top of :class:`ContinuousDSPOpsMixin` and
    :class:`ContinuousQualityMixin` rather than sitting beside them: every stage
    here drives one of those mixins' methods, so the ordering is a real
    dependency and not just a bundling convenience.
    """

    # Pipeline results this sequence publishes on the concrete processor.
    # Declared, never assigned here — `ContinuousMode.__init__` owns the values.
    last_journal: PipelineJournal | None
    last_side_effects: list[Any]

    def _apply_dsp_stages(
        self,
        target_audio: np.ndarray,
        processed_audio: np.ndarray,
        eq_processor: Any,
        params: Any,
        input_lufs: float | None = None,
        overwrite_input: bool = False,
    ) -> np.ndarray:
        """Apply all DSP processing stages to ``processed_audio``.

        Runs steps 5b-5e (EQ, dynamics, stereo width, normalization, each with
        its cross-dimensional guard), then the final side-effect report
        and the sampled advisory quality measurements. ``target_audio`` is the
        unmodified original, used only by the before/after comparison.
        ``input_lufs`` is its K-weighted loudness when the caller has measured it.

        ``overwrite_input`` (#6717): ``processed_audio`` is the caller's to give
        away, so each stage's output is copied back into it and released. One
        whole-track buffer then carries the pipeline instead of that buffer, held
        by the caller's frames, plus each stage's separate input. An output of
        another dtype or shape is kept as is, as without the flag.

        The stage sequence is the ordered ``stages`` list below and nothing else,
        so adding, removing, or reordering a stage is a one-line edit here rather
        than a rewrite of this method (#4254).
        """
        journal = PipelineJournal(self.config.internal_sample_rate)
        journal.snapshot(processed_audio, STAGE_INPUT, lufs=input_lufs)

        # Ordered DSP stages (steps 5b-5e). Single source of truth for order.
        stages: list[Callable[[np.ndarray], np.ndarray]] = [
            lambda a: self._stage_eq(a, eq_processor, params, journal),
            lambda a: self._stage_dynamics(a, params, journal),
            lambda a: self._stage_stereo_width(a, params, journal),
            lambda a: self._stage_normalization(a, params, journal),
        ]
        for stage in stages:
            output = stage(processed_audio)
            if overwrite_input and output is not processed_audio \
                    and output.dtype == processed_audio.dtype and output.shape == processed_audio.shape:
                journal.moved(output, processed_audio)
                processed_audio[...] = output
            else:
                processed_audio = output
            del output

        # Step 6: Cross-dimensional side-effect detection (final report)
        guard = CrossDimensionalGuard()
        side_effects = guard.analyze_full_pipeline(journal)
        self.last_journal = journal
        self.last_side_effects = side_effects

        self._record_quality_measurements(target_audio, processed_audio)
        return processed_audio

    def _stage_eq(
        self, processed_audio: np.ndarray, eq_processor: Any, params: Any,
        journal: PipelineJournal,
    ) -> np.ndarray:
        """5b. Apply psychoacoustic EQ, then guard against LUFS drift.

        EQ should change spectral shape, not overall loudness — compensate
        drift (capped at ±3 dB), eased in across a 1.0-2.0 dB knee centred on
        the old 1.5 dB threshold so the correction ramps instead of snapping
        on (#4860).
        """
        # Both readings come from the journal: the input snapshot measured this
        # buffer when EQ runs first, and the STAGE_EQ snapshot measures the output.
        pre_eq_lufs = journal.lufs(processed_audio)
        processed_audio = self._apply_eq(processed_audio, eq_processor, params)
        journal.snapshot(processed_audio, STAGE_EQ)
        if self.config.enable_cross_dimensional_guard:
            lufs_drift = journal.lufs(processed_audio) - pre_eq_lufs
            # Ramp 0 -> full compensation across |drift| in [1.0, 2.0] dB
            # instead of jumping to -1.5 dB the instant 1.5 is crossed.
            gate = smooth_gate(abs(lufs_drift), EQ_DRIFT_KNEE_START, EQ_DRIFT_KNEE_END)
            correction = max(-3.0, min(3.0, -lufs_drift)) * gate
            if abs(correction) > GUARD_EPSILON_DB:
                processed_audio = amplify(processed_audio, correction)
                debug(f"[Guard] EQ LUFS compensation: {correction:+.2f} dB (drift was {lufs_drift:+.2f}, gate {gate:.2f})")
        # Inter-stage peak check: prevent EQ boost from causing clipping
        # that would compound in downstream stages (#6874).
        processed_audio = _check_and_reduce_peak(processed_audio)
        return processed_audio

    def _stage_dynamics(
        self, processed_audio: np.ndarray, params: Any, journal: PipelineJournal
    ) -> np.ndarray:
        """5c. Apply dynamics (compression/expansion), then guard spectral tilt.

        Compression should not shift spectral tilt — correct a dominant bass/high
        energy shift beyond 10% (capped at ±2 dB).
        """
        pre_dyn_snap = journal.get(STAGE_EQ)
        processed_audio = self._apply_dynamics(processed_audio, params)
        journal.snapshot(processed_audio, STAGE_DYNAMICS)
        if self.config.enable_cross_dimensional_guard and pre_dyn_snap is not None:
            post_dyn_bass, post_dyn_mid, post_dyn_high = _quick_3band(
                processed_audio, self.config.internal_sample_rate
            )
            bass_shift = post_dyn_bass - pre_dyn_snap.bass_energy_pct
            high_shift = post_dyn_high - pre_dyn_snap.high_energy_pct
            # Two hard gates lived here: the 0.10 shift trigger and a second
            # `abs(tilt) > 0.3` cutoff, each its own discontinuity. The first
            # becomes a knee centred on 0.10; the second is replaced by
            # GUARD_EPSILON_DB, which only skips corrections small enough to be
            # numerically pointless rather than gating an audible one (#4860).
            tilt_correction, gate = tilt_correction_db(bass_shift, high_shift)
            if abs(tilt_correction) > GUARD_EPSILON_DB:
                processed_audio = _apply_spectral_tilt_correction(
                    processed_audio, tilt_correction, self.config.internal_sample_rate
                )
                debug(f"[Guard] Dynamics spectral tilt compensation: {tilt_correction:+.2f} dB (gate {gate:.2f})")
        # Inter-stage peak check: prevent dynamics makeup gain from causing clipping
        # that would compound in downstream stages (#6874).
        processed_audio = _check_and_reduce_peak(processed_audio)
        return processed_audio

    def _stage_stereo_width(
        self, processed_audio: np.ndarray, params: Any, journal: PipelineJournal
    ) -> np.ndarray:
        """5d. Apply stereo width, then guard against phase-correlation loss.

        Stereo processing should not degrade phase correlation — blend 50% toward
        mid when correlation drops sharply below 0.3.
        """
        processed_audio = self._apply_stereo_width(processed_audio, params)
        journal.snapshot(processed_audio, STAGE_STEREO)
        if self.config.enable_cross_dimensional_guard:
            if StereoWidthProcessor.validate_stereo(processed_audio):
                from .stage_snapshot import _compute_phase_correlation
                post_phase = _compute_phase_correlation(processed_audio, self.config.internal_sample_rate)
                pre_phase = (journal.get(STAGE_DYNAMICS) or journal.get(STAGE_EQ))
                pre_phase_val = pre_phase.phase_correlation if pre_phase else None
                if post_phase is not None and pre_phase_val is not None:
                    phase_drop = post_phase - pre_phase_val
                    # Both conditions were hard AND-ed gates onto a FIXED 50%
                    # blend, so a 0.002 phase difference decided between "no
                    # change" and "half-collapsed to mono". Each becomes its own
                    # knee centred on its old threshold, and the blend is now
                    # their product — continuous in both inputs (#4860).
                    drop_gate = smooth_gate(-phase_drop, PHASE_DROP_KNEE_START, PHASE_DROP_KNEE_END)
                    level_gate = smooth_gate(-post_phase, -PHASE_LEVEL_KNEE_START, -PHASE_LEVEL_KNEE_END)
                    blend = MAX_PHASE_BLEND * drop_gate * level_gate
                    if blend > GUARD_EPSILON_BLEND:
                        mid = (processed_audio[:, 0] + processed_audio[:, 1]) / 2
                        corrected = processed_audio.copy()
                        corrected[:, 0] = processed_audio[:, 0] * (1 - blend) + mid * blend
                        corrected[:, 1] = processed_audio[:, 1] * (1 - blend) + mid * blend
                        processed_audio = corrected
                        debug(f"[Guard] Phase compensation: blended {blend:.1%} toward mid (phase was {post_phase:.3f}, drop {phase_drop:+.3f})")
        return processed_audio

    def _stage_normalization(
        self, processed_audio: np.ndarray, params: Any, journal: PipelineJournal
    ) -> np.ndarray:
        """5e. Apply final normalization.

        #5309: this stage used to also run a "crest preservation" guard that
        called `amplify()` (a uniform scalar gain) whenever the limiter
        crushed crest factor by more than 4 dB. A uniform gain multiplies
        peak and RMS by the same factor, so crest (`peak_db - rms_db`) is
        invariant under it by construction — the guard could never restore
        crest, and its only real effect was pulling the whole track up to
        3 dB below its computed `target_lufs` while logging a "Crest
        preservation" message describing a correction that never happened.
        Removed rather than reworked: a genuine fix would need to feed back
        into the pre-limiter gain that produced the crush, before
        normalization runs, which this stage has no way to do after the
        fact with a single scalar. The other three cross-dimensional guards
        in this pipeline (EQ->LUFS, dynamics->tilt, stereo->phase) are
        unaffected — each corrects the quantity it measures.
        """
        # journal.lufs: the chunk normaliser's input is the STAGE_STEREO snapshot's
        # buffer whenever the phase guard left it alone.
        processed_audio = self._apply_final_normalization(processed_audio, params, journal.lufs)
        journal.snapshot(processed_audio, STAGE_NORMALIZATION)
        return processed_audio
