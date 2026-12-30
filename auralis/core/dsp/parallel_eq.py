"""
Parallel EQ Utilities
~~~~~~~~~~~~~~~~~~~~~

Parallel EQ processing utilities for additive frequency enhancement.

Implements parallel filter processing where the filtered band is amplified
and added back to the original signal, preserving phase coherence while
enabling precise spectral shaping.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from auralis.dsp.utils.conversion import db_to_amplitude
import numpy as np
from scipy.signal import butter
from ...dsp.utils.filters import (
    MAX_NORMALIZED_CORNER,
    MIN_NORMALIZED_CORNER,
    normalized_corner,
    sosfiltfilt_padlen,
    sosfiltfilt_safe,
)


class ParallelEQUtilities:
    """
    Parallel EQ processing utilities for additive frequency enhancement.

    Parallel EQ works by:
    1. Filtering to extract a specific frequency band
    2. Amplifying the extracted band
    3. Adding the amplified band back to the original signal

    This approach preserves phase coherence better than traditional EQ
    while allowing precise control over frequency balance.

    Benefits:
    - Phase-linear processing (no phase distortion)
    - Surgical frequency enhancement
    - Additive (never subtractive) processing
    - Musical and transparent

    All methods are static for easy reuse across modules.
    """


    @staticmethod
    def _parallel_add(
        audio: np.ndarray, sos: np.ndarray, boost_db: float, context: str
    ) -> np.ndarray:
        """Filter out a band and add a boosted copy of it back (parallel EQ).

        The extract-plus-parallel-add tail the three shelf/bandpass boosts
        shared as three copies (#6215; #5116 previously had to edit all
        three by hand). axis=-1 is the sample axis for both 1-D input and
        the (channels, samples) chunk layout, so the ndim branch the copies
        carried is unnecessary. sosfiltfilt_safe returns the input dtype
        contract with the #2158 cast; buffers shorter than padlen are padded
        and trimmed so the boost still applies (#6880). Never modifies `audio`
        in place.
        """
        # #6880: pad a too-short buffer to padlen+1 before band extraction so the
        # shelf/bandpass boost does not drop out at a chunk boundary. Padding with
        # reflected samples keeps the band content instead of zero-filling the
        # edge; the filtered result is trimmed back to the original length. This
        # also avoids #6120's broadband gain (passthrough band = whole signal).
        n_samples = audio.shape[-1]
        min_length = sosfiltfilt_padlen(sos) + 1
        work = audio
        if n_samples < min_length:
            pad_width = [(0, 0)] * audio.ndim
            pad_width[-1] = (0, min_length - n_samples)
            if n_samples == 1:
                work = np.pad(audio, pad_width, mode="edge")
            else:
                work = np.pad(audio, pad_width, mode="reflect")
        band = sosfiltfilt_safe(
            sos, work, axis=-1, context=context, on_too_short="zeros"
        ).astype(audio.dtype)
        if work is not audio:
            band = band[..., :n_samples]

        # boost_linear = 1.0 -> no change; 2.0 -> +6 dB. boost_diff is what
        # gets ADDED. A Python float never promotes an array's dtype (NEP 50),
        # so the add stays audio.dtype.
        boost_diff = db_to_amplitude(boost_db) - 1.0
        result: np.ndarray = (audio + band * boost_diff).astype(audio.dtype)
        return result

    @staticmethod
    def apply_low_shelf_boost(
        audio: np.ndarray,
        boost_db: float,
        freq_hz: float,
        sample_rate: int,
        order: int = 2
    ) -> np.ndarray:
        """
        Apply parallel low-shelf boost (bass enhancement).

        Extracts low frequencies below freq_hz, amplifies them by boost_db,
        and adds them back to the original signal.

        Process:
        1. Create low-pass filter at freq_hz
        2. Extract low-frequency band
        3. Calculate boost linear gain from dB
        4. Add boosted band back to original (parallel processing)

        Args:
            audio: Input audio (channels, samples) or (samples,)
            boost_db: Boost amount in dB (can be negative for cut)
            freq_hz: Shelf frequency in Hz
            sample_rate: Sample rate in Hz
            order: Filter order (default 2 for gentle slope)

        Returns:
            Enhanced audio with same shape as input

        Examples:
            >>> audio = np.random.randn(2, 44100)  # 1 second stereo
            >>> enhanced = ParallelEQUtilities.apply_low_shelf_boost(
            ...     audio, boost_db=2.0, freq_hz=100.0, sample_rate=44100
            ... )
            >>> enhanced.shape == audio.shape
            True

        Notes:
            - Negative boost_db reduces bass (parallel cut)
            - freq_hz is clamped only for filter stability (see normalized_corner)
            - Preserves DC offset (if present)
            - Phase-coherent with original signal
        """
        normalized_freq = normalized_corner(freq_hz, sample_rate)

        # Create low-pass filter
        sos_filter = butter(order, normalized_freq, btype='low', output='sos')

        # Extract low-frequency band
        # Handle both mono (samples,) and stereo (channels, samples).
        # #3666: switched from sosfilt to sosfiltfilt (zero-phase) so the
        # extracted band is time-aligned with the dry signal. Causal sosfilt
        # produced a comb-filter artefact at the shelf frequency when the
        # band was added back to the un-delayed dry audio (same pattern as
        # already fixed in #3469 / #3470 / #3468).
        # Cast to audio.dtype immediately: sosfiltfilt() returns float64
        # regardless of input dtype (issue #2158).
        # #5116: sosfiltfilt_safe — the chunk loop's final iteration can hand
        # a chunk shorter than padlen, which raised ValueError and aborted
        # mastering for the whole file. The band shapes the signal in place,
        # so too-short degrades to passthrough ("no shaping applied"); the
        # cast keeps the #2158 float32 contract.
        return ParallelEQUtilities._parallel_add(
            audio, sos_filter, boost_db, context="parallel_eq band"
        )

    @staticmethod
    def apply_high_shelf_boost(
        audio: np.ndarray,
        boost_db: float,
        freq_hz: float,
        sample_rate: int,
        order: int = 2
    ) -> np.ndarray:
        """
        Apply parallel high-shelf boost (air enhancement).

        Extracts high frequencies above freq_hz, amplifies them by boost_db,
        and adds them back to the original signal.

        Process:
        1. Create high-pass filter at freq_hz
        2. Extract high-frequency band
        3. Calculate boost linear gain from dB
        4. Add boosted band back to original (parallel processing)

        Args:
            audio: Input audio (channels, samples) or (samples,)
            boost_db: Boost amount in dB (can be negative for cut)
            freq_hz: Shelf frequency in Hz
            sample_rate: Sample rate in Hz
            order: Filter order (default 2 for gentle slope)

        Returns:
            Enhanced audio with same shape as input

        Examples:
            >>> audio = np.random.randn(2, 44100)  # 1 second stereo
            >>> enhanced = ParallelEQUtilities.apply_high_shelf_boost(
            ...     audio, boost_db=2.5, freq_hz=8000.0, sample_rate=44100
            ... )
            >>> enhanced.shape == audio.shape
            True

        Notes:
            - Negative boost_db reduces treble (parallel cut)
            - freq_hz automatically clamped to valid range
            - Preserves phase coherence
            - Gentle on high-frequency transients
        """
        normalized_freq = normalized_corner(freq_hz, sample_rate)

        # Create high-pass filter
        sos_filter = butter(order, normalized_freq, btype='high', output='sos')

        # Extract high-frequency band; cast for dtype preservation (issue #2158).
        # #5116 sibling: sosfiltfilt_safe, same padlen rationale as the band
        # extraction above.
        return ParallelEQUtilities._parallel_add(
            audio, sos_filter, boost_db, context="parallel_eq HP band"
        )

    @staticmethod
    def apply_bandpass_boost(
        audio: np.ndarray,
        boost_db: float,
        low_hz: float,
        high_hz: float,
        sample_rate: int,
        order: int = 2
    ) -> np.ndarray:
        """
        Apply parallel bandpass boost (mid/presence enhancement).

        Extracts frequencies between low_hz and high_hz, amplifies them by boost_db,
        and adds them back to the original signal.

        Process:
        1. Create bandpass filter between low_hz and high_hz
        2. Extract mid-range band
        3. Calculate boost linear gain from dB
        4. Add boosted band back to original (parallel processing)

        Args:
            audio: Input audio (channels, samples) or (samples,)
            boost_db: Boost amount in dB (can be negative for cut)
            low_hz: Lower cutoff frequency in Hz
            high_hz: Upper cutoff frequency in Hz
            sample_rate: Sample rate in Hz
            order: Filter order (default 2 for gentle slope)

        Returns:
            Enhanced audio with same shape as input

        Examples:
            >>> audio = np.random.randn(2, 44100)  # 1 second stereo
            >>> # Boost presence range (2-8 kHz)
            >>> enhanced = ParallelEQUtilities.apply_bandpass_boost(
            ...     audio, boost_db=2.0, low_hz=2000.0, high_hz=8000.0,
            ...     sample_rate=44100
            ... )
            >>> enhanced.shape == audio.shape
            True

        Notes:
            - Negative boost_db reduces the band (parallel cut)
            - Both frequencies automatically clamped to valid range
            - Preserves phase coherence
            - Ideal for mid-range body and presence enhancement
            - Can be used for surgical frequency shaping
        """
        low_norm = normalized_corner(low_hz, sample_rate)
        high_norm = normalized_corner(high_hz, sample_rate)

        # Ensure low < high (swap if needed)
        if low_norm >= high_norm:
            low_norm, high_norm = high_norm * 0.9, low_norm * 1.1
            low_norm = min(MAX_NORMALIZED_CORNER, max(MIN_NORMALIZED_CORNER, low_norm))
            high_norm = min(MAX_NORMALIZED_CORNER, max(MIN_NORMALIZED_CORNER, high_norm))

        # Create bandpass filter
        sos_filter = butter(order, [low_norm, high_norm], btype='band', output='sos')

        # Extract mid-range band; cast for dtype preservation (issue #2158).
        # #5116 sibling: sosfiltfilt_safe, same padlen rationale as above.
        return ParallelEQUtilities._parallel_add(
            audio, sos_filter, boost_db, context="parallel_eq bandpass"
        )
