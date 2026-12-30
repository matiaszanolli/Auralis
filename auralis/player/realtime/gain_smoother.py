"""
Adaptive Gain Smoother
~~~~~~~~~~~~~~~~~~~~~~

Advanced gain smoothing to prevent audio artifacts

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import numpy as np

from auralis.dsp.constants import DEFAULT_SAMPLE_RATE


class AdaptiveGainSmoother:
    """Advanced gain smoothing to prevent audio artifacts

    Time constants (per-second) are used instead of per-sample alphas so that
    attack/release times remain consistent across sample rates. The default
    values (attack=1.12 ms, release=4.52 ms) match the original per-sample
    alphas (0.02/0.005) at 44.1 kHz.
    """

    # Time constants in milliseconds (per-second, not per-sample)
    DEFAULT_ATTACK_MS: float = 1.12
    DEFAULT_RELEASE_MS: float = 4.52

    def __init__(
        self,
        attack_alpha: float | None = None,
        release_alpha: float | None = None,
        attack_ms: float | None = None,
        release_ms: float | None = None,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
    ) -> None:
        """
        Initialize gain smoother.

        Args:
            attack_alpha: Per-sample attack alpha (deprecated; use attack_ms)
            release_alpha: Per-sample release alpha (deprecated; use release_ms)
            attack_ms: Attack time in milliseconds (per-second constant)
            release_ms: Release time in milliseconds (per-second constant)
            sample_rate: Sample rate in Hz (required if using ms constants)
        """
        # Backward compatibility: if per-sample alphas provided, use them directly
        # but warn they don't scale with sample rate.
        if attack_alpha is not None and attack_ms is None:
            self._attack_ms = None
            self.attack_alpha = attack_alpha
        else:
            self._attack_ms = attack_ms if attack_ms is not None else self.DEFAULT_ATTACK_MS
            self.attack_alpha = self._compute_alpha(self._attack_ms, sample_rate)

        if release_alpha is not None and release_ms is None:
            self._release_ms = None
            self.release_alpha = release_alpha
        else:
            self._release_ms = release_ms if release_ms is not None else self.DEFAULT_RELEASE_MS
            self.release_alpha = self._compute_alpha(self._release_ms, sample_rate)

        self.current_gain = 1.0
        self.target_gain = 1.0
        self._sample_rate = sample_rate

    @staticmethod
    def _compute_alpha(time_ms: float, sample_rate: int) -> float:
        """Convert per-second time constant (ms) to per-sample alpha."""
        # alpha = 1 - exp(-1 / (time_s * sample_rate))
        time_s = time_ms * 1e-3
        return float(1.0 - np.exp(-1.0 / (time_s * sample_rate)))

    def set_sample_rate(self, sample_rate: int) -> None:
        """Re-derive per-sample alphas for a new sample rate using per-second time constants.

        Called when the track's sample rate changes (e.g., gapless swap to a track
        at a different rate). No-op if rate unchanged. Uses per-second time constants
        (ms) so attack/release times remain consistent in real time across rates.
        """
        if sample_rate == self._sample_rate:
            return
        if self._attack_ms is not None:
            self.attack_alpha = self._compute_alpha(self._attack_ms, sample_rate)
        if self._release_ms is not None:
            self.release_alpha = self._compute_alpha(self._release_ms, sample_rate)
        self._sample_rate = sample_rate

    def set_target(self, target: float) -> None:
        """Set target gain; a non-finite request (a corrupt buffer's NaN RMS) is ignored, since
        ``min(10.0, nan)`` is 10.0 and would otherwise ramp to the maximum +20 dB (#6299)."""
        if not np.isfinite(target):
            return
        self.target_gain = max(0.0, min(10.0, target))  # Clamp to reasonable range

    def process(self, num_samples: int) -> np.ndarray:
        """Get per-sample smoothed gain ramp for a chunk of *num_samples* samples.

        Returns a 1-D float32 array of shape ``(num_samples,)``.  Each element
        is the gain to apply to the corresponding sample, smoothly transitioning
        from ``current_gain`` toward ``target_gain`` using exponential smoothing.

        The analytical closed form of the first-order IIR recurrence
            g[n] = g[n-1] + (target - g[n-1]) * alpha
        is used so the entire ramp is computed in one vectorised operation
        instead of a per-sample Python loop:
            g[n] = target + (g[0] - target) * (1 - alpha)^n
        ``current_gain`` is advanced to the end-of-chunk value after the call.
        """
        if num_samples == 0:
            return np.empty(0, dtype=np.float32)

        if abs(self.current_gain - self.target_gain) < 1e-6:
            # Already at target — constant ramp, no state update needed
            return np.full(num_samples, self.current_gain, dtype=np.float32)

        # Different smoothing rates for attack vs release
        alpha = self.attack_alpha if self.target_gain > self.current_gain else self.release_alpha

        # Analytical solution: g[n] = target + (g[0] - target) * (1 - alpha)^n
        # n is 1-indexed: sample 0 of the output uses the update after step 1.
        n = np.arange(1, num_samples + 1, dtype=np.float64)
        gains = self.target_gain + (self.current_gain - self.target_gain) * (1.0 - alpha) ** n

        # Advance internal state to end-of-chunk value
        self.current_gain = float(gains[-1])

        return gains.astype(np.float32)
