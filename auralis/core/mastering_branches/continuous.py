"""
Continuous Mastering Path
~~~~~~~~~~~~~~~~~~~~~~~~~

One measurement-driven processing path for every source.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from auralis.dsp.utils.conversion import amplitude_to_db, db_to_amplitude
from typing import TYPE_CHECKING, Any

import numpy as np

from ...dsp.basic import amplify, normalize
from ...dsp.dynamics.soft_clipper import soft_clip
from ...dsp.utils.adaptive_loudness import AdaptiveLoudnessControl
from ...utils.audio_validation import validate_audio_finite
from ..mastering_config import SimpleMasteringConfig
from ..processing.continuous_space import ProcessingSpaceMapper
from ..stages.hf_budget import hf_lift_factor
from ..utils import FingerprintUnpacker, StageRecorder
from ..utils.smooth_curves import smooth_unit
from .soft_clip_params import compute_soft_clip_threshold

if TYPE_CHECKING:
    from ..simple_mastering import SimpleMasteringPipeline


# Inter-stage peak clipping prevention threshold (matches offline Stage 1: -0.5 dBFS)
# Applied after high-gain stage groups to prevent intermediate clipping from
# compounding before the final normalization (#6875).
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


class ContinuousMasteringBranch:
    """
    Apply one continuous signal path without classifying the source.

    Processing steps:
    1. Calculate adaptive makeup gain
    2. Apply makeup gain
    3. Bass enhancement
    4. Sub-bass control
    5. Mid warmth
    6. Presence + air enhancements
    7. Adaptive soft clipping (multi-dimensional awareness)
    8. Stereo width expansion
    9. Peak normalize to target LUFS

    The strength of each stage is derived from numeric fingerprint measurements.
    No whole-track label chooses a branch or prevents processing.

    This is the only processing branch: ``SimpleMasteringPipeline._process()``
    performs the safety pre-stage, then calls ``apply()`` for every source. An
    abstract ``ProcessingBranch`` base used to sit above it with this as its sole
    implementation (#5806); its constructor and finite-audio guard live here now.
    """

    def __init__(self, pipeline: "SimpleMasteringPipeline"):
        """
        Args:
            pipeline: SimpleMasteringPipeline instance for enhancement method delegation
        """
        self.pipeline = pipeline

    def _assert_finite(self, audio: np.ndarray, stage: str) -> np.ndarray:
        """Inter-stage NaN/Inf spot-check (#4099).

        The pipeline validates only at entry and (with repair) at exit, so a
        non-finite value produced by any one of the ~10 intermediate stages
        propagates silently to the end, where ``sanitize_audio`` zeros the whole
        output — erasing which stage was at fault. Calling this at stage-group
        boundaries with ``repair=False`` raises immediately, naming the group,
        so the root-cause stage is localized. The all-finite fast path is two
        cheap array scans. The final ``sanitize_audio`` boundary is unchanged,
        preserving production resilience.

        Returns ``audio`` unchanged (for inline use:
        ``processed = self._assert_finite(processed, "...")``).
        """
        return validate_audio_finite(audio, context=f"SimpleMastering {stage}", repair=False)

    def apply(
        self,
        audio: np.ndarray,
        unpacker: FingerprintUnpacker,
        peak_db: float,
        effective_intensity: float,
        sample_rate: int,
        config: SimpleMasteringConfig,
        verbose: bool
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Apply the continuous mastering path."""

        processed = audio.copy()
        recorder = StageRecorder()

        # Resonance notches first — surgical narrow cuts in 150-1200 Hz so all
        # subsequent EQ stages see the post-notch energy balance. No-op if no
        # resonances were detected for this file.
        processed, notch_info = self.pipeline._apply_resonance_notches(
            processed, sample_rate, verbose
        )
        recorder.add(notch_info)

        # Calculate adaptive makeup gain
        makeup_gain, _ = AdaptiveLoudnessControl.calculate_adaptive_gain(
            unpacker.lufs, effective_intensity, unpacker.crest_db, peak_db
        )

        # Apply makeup gain with modest safety margin for headroom
        makeup_gain = max(0.0, makeup_gain - 0.5)
        if makeup_gain > 0.0:
            if verbose:
                print(f"   Makeup gain: +{makeup_gain:.1f} dB")
            processed = amplify(processed, makeup_gain)
            recorder.add({'stage': 'makeup_gain', 'gain_db': makeup_gain})

        # Bass enhancement OR de-congestion (bidirectional based on bass_pct).
        # mid_pct/upper_mid_pct feed the de-mask cut that lowers the masking
        # bass when the voice is buried (paired with the clarity-boost lift).
        processed, bass_info = self.pipeline._apply_bass_enhancement(
            processed, unpacker.bass_pct, effective_intensity, sample_rate, verbose,
            unpacker.mid_pct, unpacker.upper_mid_pct, unpacker.presence_pct
        )
        recorder.add(bass_info)

        # Inter-stage peak check: prevent makeup gain + bass boost from causing clipping
        # that would compound in downstream stages (#6875).
        processed = _check_and_reduce_peak(processed)

        # Sub-bass control - tighten rumble (with HP for bursty rumble)
        processed, sub_bass_info = self.pipeline._apply_sub_bass_control(
            processed, unpacker.sub_bass_pct,
            effective_intensity, sample_rate, verbose
        )
        recorder.add(sub_bass_info)

        # Transient shaper — restore attack on compressed kick/bass. Applied
        # after bass EQ (so we shape the final levels) but before mid-warmth
        # (so the warmth doesn't sustain over the restored attacks).
        processed, transient_info = self.pipeline._apply_transient_shaper(
            processed, unpacker.bass_pct, unpacker.low_mid_pct,
            unpacker.crest_db, effective_intensity, sample_rate, verbose
        )
        recorder.add(transient_info)

        # Mid-range warmth for thin mixes
        processed, warmth_info = self.pipeline._apply_mid_warmth(
            processed, unpacker.low_mid_pct, unpacker.mid_pct,
            effective_intensity, sample_rate, verbose
        )
        recorder.add(warmth_info)

        processed = self._assert_finite(processed, "continuous path after low-end/warmth")

        # Shared HF response from the corpus-calibrated spectral coordinate.
        # This prevents a source with high upper-mid/presence energy from being
        # treated as "dark" merely because a normalized rolloff is far below 1.
        spectral_balance = ProcessingSpaceMapper().map_fingerprint_to_space(
            unpacker.as_dict()
        ).spectral_balance
        hf_lift = hf_lift_factor(spectral_balance)

        # Harmonic exciter — generate new HF content for bandwidth-limited
        # sources. Runs after mid-warmth (donor band is now shaped) and before
        # presence/air (so those shelves can lift the new harmonics). Its wet
        # amplitude follows the same continuous corpus-calibrated response.
        #
        # Crest factor attenuates excitation smoothly. The asymptotic floor
        # preserves a small response without a bypass boundary.
        crest_preservation = smooth_unit(unpacker.crest_db, 16.0, 2.0)
        exciter_factor = 1.0 - 0.85 * crest_preservation
        exciter_intensity = effective_intensity * exciter_factor

        processed, exciter_info = self.pipeline._apply_harmonic_exciter(
            processed, exciter_intensity, sample_rate, verbose, hf_lift
        )
        recorder.add(exciter_info)

        # Clarity boost — Up-Mid bell for vocal/snare definition. Sits between
        # the exciter (which fed new harmonics into 4-8 kHz) and the presence
        # shelf (which lifts 2-8 kHz broadly). The clarity bell narrows the
        # focus to 1.5-3.5 kHz where consonants and attack-snap live. bass_pct/
        # mid_pct enable the relative vocal-masking trigger (voice buried under
        # a dominant bass), which the absolute Up-Mid deficit alone misses.
        processed, clarity_info = self.pipeline._apply_clarity_boost(
            processed, unpacker.upper_mid_pct,
            effective_intensity, sample_rate, verbose, hf_lift,
            unpacker.bass_pct, unpacker.mid_pct
        )
        recorder.add(clarity_info)

        # Presence enhancement for dull mixes
        processed, presence_info = self.pipeline._apply_presence_enhancement(
            processed, unpacker.presence_pct, unpacker.upper_mid_pct,
            effective_intensity, sample_rate, verbose, hf_lift
        )
        recorder.add(presence_info)

        # Air enhancement for dark mixes
        processed, air_info = self.pipeline._apply_air_enhancement(
            processed, unpacker.air_pct, unpacker.spectral_rolloff,
            effective_intensity, sample_rate, verbose, hf_lift
        )
        recorder.add(air_info)

        # Inter-stage peak check: prevent exciter + clarity + presence + air
        # from causing clipping that would compound in downstream stages (#6875).
        processed = _check_and_reduce_peak(processed)

        processed = self._assert_finite(processed, "continuous path after spectral")

        # Soft clipping with multi-dimensional awareness.
        threshold_db, ceiling = compute_soft_clip_threshold(unpacker, config, verbose)

        # Larger crest factors move the knee continuously toward 0 dB, so the
        # stage becomes asymptotically transparent without a hard bypass.
        clip_transparency = smooth_unit(unpacker.crest_db, 18.0, 1.5)
        threshold_db *= 1.0 - clip_transparency
        ceiling += clip_transparency * (0.97 - ceiling)
        threshold_linear = db_to_amplitude(threshold_db)
        if verbose:
            print(f"   Soft clip: {threshold_db:.1f} dB, ceiling {ceiling*100:.0f}%")
        processed = soft_clip(processed, threshold=threshold_linear, ceiling=ceiling)
        recorder.add({'stage': 'soft_clip', 'threshold_db': threshold_db})

        # Stereo expansion for narrow mixes (brightness-aware)
        processed, width_info = self.pipeline._apply_stereo_expansion(
            processed, unpacker.stereo_width, effective_intensity, sample_rate, verbose,
            unpacker.spectral_centroid, unpacker.air_pct, unpacker.phase_correlation
        )
        recorder.add(width_info)

        # Continuous file-level loudness/crest response. Runs after stereo
        # expansion so the limiter catches any mid/side peaks the widening
        # introduced, and before the final normalization. Its pre-gain
        # approaches transparency smoothly as source loudness rises.
        # Prefer the accurate ITU-R BS.1770 loudness measured per-file in
        # master_file; fall back to the fingerprint values on the direct
        # _process() path (e.g. unit tests) where it was not measured.
        src_lufs = self.pipeline._source_lufs
        src_crest = self.pipeline._source_crest_db
        processed, loudness_info = self.pipeline._apply_loudness_maximizer(
            processed,
            src_lufs if src_lufs is not None else unpacker.lufs,
            src_crest if src_crest is not None else unpacker.crest_db,
            sample_rate, verbose
        )
        recorder.add(loudness_info)

        # Final normalization — useful level with inter-sample headroom.
        #
        # A pure peak-normalize is gain only, so crest factor (transient punch)
        # is preserved exactly. Keep about 1.0-1.5 dB of sample-peak headroom so
        # reconstructed true peaks do not cross the -0.5 dBTP safety ceiling.
        # Loudness is established by the maximizer above, not by forcing every
        # source close to full scale.
        target_peak, _ = AdaptiveLoudnessControl.calculate_adaptive_peak_target(unpacker.lufs)
        # target_peak is 0.85 (loud) … 0.90 (quiet).
        adapted_peak = float(np.clip(target_peak - 0.01, 0.84, 0.89))

        # #5559: derive a FILE-level gain from prepare_file's whole-song peak
        # scan instead of normalizing each chunk to its own peak — the
        # per-chunk normalize raised a quiet movement/fade-out/near-silent
        # tail to the loudest section's level, erasing macro-dynamics and
        # raising noise floors. A constant gain preserves relative levels
        # between sections while capping the loudest at adapted_peak.
        # Falls back to the per-chunk normalize only when no pre-scan ran
        # (direct _process() test path).
        song_peak_db = getattr(self.pipeline, '_song_peak_db', None)
        if song_peak_db is not None:
            song_peak_linear = db_to_amplitude(song_peak_db)
            file_gain = adapted_peak / song_peak_linear \
                if song_peak_linear > 0 else 1.0
        else:
            file_gain = None

        if verbose:
            if file_gain is not None:
                print(
                    f"   Normalize: file-level gain {amplitude_to_db(max(file_gain, 1e-9)):+.1f} dB "
                    "(true-peak headroom, crest-preserving, macro-dynamics preserved)"
                )
            else:
                print(
                    f"   Normalize: {adapted_peak*100:.0f}% peak "
                    "(true-peak headroom, crest-preserving)"
                )

        if file_gain is not None:
            processed = processed * file_gain
            recorder.add({'stage': 'normalize', 'file_gain': file_gain,
                          'target_peak': adapted_peak})
        else:
            processed = normalize(processed, adapted_peak)
            recorder.add({'stage': 'normalize', 'target_peak': adapted_peak})

        processed = self._assert_finite(
            processed, "continuous path after soft-clip/stereo/normalize"
        )

        # This path performs its own final normalization (the normalize()
        # call above); #5245 removed process_chunk's dead
        # needs_output_normalize stage, so no flag is needed here either.
        info = recorder.to_dict()
        return processed, info
