"""
Resonance Notcher
~~~~~~~~~~~~~~~~~

Detect narrow spectral peaks in a recording and apply surgical notches to tame
them. Designed for live recordings where room modes (typically in 150-1000 Hz)
hog 10-15 dB above the surrounding spectrum, masking midrange detail.

Two-step usage:
    notches = ResonanceNotcher.detect(sample_segment, sample_rate)
    cleaned = ResonanceNotcher.apply(audio, sample_rate, notches)

Detection is expensive (FFT + peak-finding), so it's run *once* per file on a
representative segment. Application is cheap (cascaded biquads) and runs per
chunk.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks, tf2sos
from scipy.signal.windows import hann

from ...dsp.utils.audio_info import to_mono
from ...dsp.utils.filters import sosfiltfilt_safe

# PSD analysis window anchored in TIME, not samples (#4030). A fixed 16384-sample
# window gave sample-rate-dependent frequency resolution (~1.35 Hz/bin at 22 kHz
# vs ~5.9 Hz/bin at 96 kHz). 0.37 s reproduces the historical N=16384 at 44.1 kHz
# (0.37 * 44100 = 16317 -> next power of two = 16384) so that path is unchanged.
RESONANCE_FFT_WINDOW_SECONDS = 0.37

# Minimum FFT size for the resonance notcher. 4096 bins at the analysis rate
# gives ~10.8 Hz/bin at 44.1 kHz, sufficient to resolve room modes down to
# 150 Hz with ~14 bins across the lowest octave. Below this the frequency
# resolution becomes too coarse to reliably separate adjacent room modes.
MIN_NOTCH_FFT: int = 4096


@dataclass(frozen=True)
class Notch:
    """A single notch to apply: a narrow cut at `freq_hz` of `depth_db` (negative)."""
    freq_hz: float
    depth_db: float  # negative — e.g. -4.0 for a 4 dB cut
    q: float = 6.0   # Q ~ 6 = roughly 1/6 octave wide

    @property
    def gain_linear(self) -> float:
        """Linear gain to apply at the notch frequency (< 1.0)."""
        return float(10.0 ** (self.depth_db / 20.0))


class ResonanceNotcher:
    """Detect and apply narrow-band cuts to tame spectral resonances."""

    @staticmethod
    def detect(
        audio: np.ndarray,
        sample_rate: int,
        min_freq: float = 150.0,
        max_freq: float = 1200.0,
        min_prominence_db: float = 8.0,
        max_notches: int = 5,
        max_depth_db: float = -5.0,
    ) -> list[Notch]:
        """
        Find narrow spectral peaks that stand out from the local spectral floor.

        Args:
            audio: Mono or stereo audio. Stereo is summed to mono internally.
            sample_rate: Sample rate in Hz.
            min_freq, max_freq: Search range. Default 150-1200 Hz covers the
                "mud/honk" region where room modes cause masking. Above 1.2 kHz
                resonances are usually instrument timbre, not problems.
            min_prominence_db: Minimum peak prominence vs local spectral floor
                to count as a resonance. 8 dB is conservative — won't notch
                ordinary musical content.
            max_notches: Cap the number of notches returned. Stacking too many
                narrow cuts thins the sound.
            max_depth_db: Strongest cut allowed. -5 dB is enough to relieve
                masking without making the mix sound notched-out.

        Returns:
            List of Notch objects, sorted by descending prominence.
        """
        # Reduce to mono (analysis only — we don't return modified audio here)
        # Callers hand over (samples, channels) or a 1-D mono signal.
        mono = to_mono(audio)

        # Welch-style averaged PSD. Window size scales with the sample rate so
        # the frequency resolution stays ~constant (#4030); next power of two for
        # FFT efficiency, with a floor of MIN_NOTCH_FFT bins.
        target_window = int(RESONANCE_FFT_WINDOW_SECONDS * sample_rate)
        N = max(MIN_NOTCH_FFT, 1 << (target_window - 1).bit_length())
        if len(mono) < N:
            return []
        hop = N // 2
        window = hann(N)
        psd = np.zeros(N // 2 + 1)
        count = 0
        for i in range(0, len(mono) - N, hop):
            spec = np.fft.rfft(mono[i:i + N] * window)
            psd += spec.real ** 2 + spec.imag ** 2
            count += 1
        if count == 0:
            return []
        psd /= count
        freqs = np.fft.rfftfreq(N, 1.0 / sample_rate)

        # Convert to dB, smooth 3-bin for stable peaks
        log_psd = 10.0 * np.log10(psd + 1e-12)
        smooth = np.convolve(log_psd, np.ones(3) / 3.0, mode='same')

        # Restrict to the search range
        mask = (freqs >= min_freq) & (freqs <= max_freq)
        if not mask.any():
            return []
        sub = smooth[mask]
        sub_f = freqs[mask]

        # find_peaks with prominence gives us "how much does this peak stick out
        # of its local neighbourhood" — exactly the masking metric we want.
        #
        # #3478: previously hardcoded `distance=10` bins, which is ~27 Hz at
        # sr=44100 (FFT size N=16384) but slides with the sample rate. At
        # sr=96000 the same 10 bins maps to ~59 Hz, throwing away nearby
        # resonances; at sr=22050 it's ~13 Hz, splitting a single cluster
        # into multiple notches. Anchor the separation in Hz instead: 25 Hz
        # ≈ half a critical band at the bottom of the search range, broad
        # enough to merge a single resonance's neighbouring bins without
        # collapsing distinct ones.
        min_separation_hz = 25.0
        bin_hz = sample_rate / N
        distance_bins = max(1, int(round(min_separation_hz / bin_hz)))
        peaks, props = find_peaks(
            sub, prominence=min_prominence_db, distance=distance_bins
        )
        if len(peaks) == 0:
            return []

        # Sort by prominence, descending, take the top N
        order = np.argsort(props['prominences'])[::-1][:max_notches]

        # Map prominence (dB above floor) → notch depth (negative dB).
        # 8 dB prominence → -3 dB cut; 20 dB prominence → -5 dB cut. Smooth.
        notches: list[Notch] = []
        for i in order:
            f = float(sub_f[peaks[i]])
            prom = float(props['prominences'][i])
            # Smooth ramp from min_prominence_db (-> -3 dB) to 20 dB (-> max cut)
            depth_factor = min(1.0, (prom - min_prominence_db) / max(20.0 - min_prominence_db, 1e-6))
            depth_db = -3.0 + (max_depth_db - (-3.0)) * depth_factor
            notches.append(Notch(freq_hz=f, depth_db=depth_db))

        return notches

    @staticmethod
    def apply(
        audio: np.ndarray,
        sample_rate: int,
        notches: list[Notch],
    ) -> np.ndarray:
        """
        Apply a list of notches to the audio.

        Implemented as cascaded biquad peaking-EQ cuts. Uses zero-phase
        filtering (sosfiltfilt) so notches don't introduce phase distortion
        that smears transients — these are surgical fixes, not creative tone-shaping.

        Args:
            audio: (channels, samples) or (samples,)
            sample_rate: Sample rate in Hz
            notches: List of Notch objects from detect()

        Returns:
            Audio with notches applied. Same shape and dtype as input.
        """
        if not notches:
            return audio.copy()

        out = audio.astype(audio.dtype, copy=True)
        nyq = sample_rate / 2.0

        for n in notches:
            if n.freq_hz <= 20.0 or n.freq_hz >= nyq * 0.95:
                continue
            # Build a peaking-EQ biquad cut using the standard RBJ formula.
            # We use sosfiltfilt below for zero phase, which applies the
            # filter forward and backward → effective cut is 2× the per-pass
            # depth. Halve the depth here so the user-visible Notch.depth_db
            # matches the actual attenuation at the center frequency.
            per_pass_db = n.depth_db / 2.0
            w0 = 2.0 * np.pi * n.freq_hz / sample_rate
            cos_w0 = np.cos(w0)
            sin_w0 = np.sin(w0)
            A = 10.0 ** (per_pass_db / 40.0)
            alpha = sin_w0 / (2.0 * n.q)

            b0 = 1 + alpha * A
            b1 = -2 * cos_w0
            b2 = 1 - alpha * A
            a0 = 1 + alpha / A
            a1 = -2 * cos_w0
            a2 = 1 - alpha / A

            b = np.array([b0, b1, b2]) / a0
            a = np.array([1.0, a1 / a0, a2 / a0])
            sos = tf2sos(b, a)

            # sosfiltfilt for zero phase. Cast back to preserve dtype (NumPy
            # would otherwise promote to float64 — same issue as parallel_eq.py).
            # A notch shapes in place, so a too-short buffer passes through (#5736).
            out = sosfiltfilt_safe(sos, out, axis=-1, context="resonance_notcher")

        return out
