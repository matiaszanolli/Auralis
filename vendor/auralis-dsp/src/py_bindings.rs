/// Python bindings via PyO3
///
/// Exposes Rust DSP functions to Python
///
/// The Python analyzer feeds native segments to the fingerprint. Do not add bindings
/// without a production Python caller (#5738).

use pyo3::prelude::*;
use pyo3::types::{PyModule, PyDict};
use numpy::PyReadonlyArray1;
use crate::fingerprint_compute;
use crate::ALGORITHM_VERSION;
use crate::frequency_analysis::{MAX_FRAME_SAMPLES, accumulate_into, accumulated_power};

/// One full-band spectrum per track. Only the unfinished FFT frame survives a segment.
#[pyclass]
#[derive(Default)]
struct NativeSpectrum {
    rate: u32,
    power: Vec<f64>,
    tail: Vec<f32>,
}

#[pymethods]
impl NativeSpectrum {
    #[new]
    fn new() -> Self {
        Self::default()
    }

    fn push(&mut self, py: Python<'_>, mono: PyReadonlyArray1<'_, f32>, rate: u32) -> PyResult<()> {
        if rate == 0 || (self.rate != 0 && self.rate != rate) {
            return Err(pyo3::exceptions::PyValueError::new_err("Inconsistent source rate"));
        }
        self.rate = rate;
        let mut samples = std::mem::take(&mut self.tail);
        samples.extend(mono.as_array().iter().copied());
        py.detach(move || {
            let end = samples.len() / MAX_FRAME_SAMPLES * MAX_FRAME_SAMPLES;
            if end > 0 {
                self.power.resize(MAX_FRAME_SAMPLES / 2 + 1, 0.0);
                accumulate_into(&samples[..end], &mut self.power, MAX_FRAME_SAMPLES);
            }
            self.tail = samples[end..].to_vec();
        });
        Ok(())
    }
}

impl NativeSpectrum {
    fn finish(mut self) -> Option<(Vec<f64>, usize, u32)> {
        if self.power.is_empty() {
            if self.tail.is_empty() {
                return None;
            }
            let (power, size) = accumulated_power(&self.tail);
            return Some((power, size, self.rate));
        }
        if self.tail.len() >= MAX_FRAME_SAMPLES / 2 {
            accumulate_into(&self.tail, &mut self.power, MAX_FRAME_SAMPLES);
        }
        Some((self.power, MAX_FRAME_SAMPLES, self.rate))
    }
}

/// Extract a human-readable message from a Rust panic payload (issue #2225).
fn format_panic(e: Box<dyn std::any::Any + Send>) -> String {
    if let Some(s) = e.downcast_ref::<&str>() {
        (*s).to_string()
    } else if let Some(s) = e.downcast_ref::<String>() {
        s.clone()
    } else {
        "unknown panic".to_string()
    }
}

/// PyO3 module initialization
/// Exposes all DSP functions to Python
#[pymodule]
fn auralis_dsp(_py: Python<'_>, m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<NativeSpectrum>()?;
    m.add("ALGORITHM_VERSION", ALGORITHM_VERSION)?;
    // Fingerprint - register directly
    m.add_function(wrap_pyfunction!(compute_fingerprint_wrapper, m)?)?;

    // Also add under clean name
    let wrapper_fn = m.getattr("compute_fingerprint_wrapper")?;
    m.add("compute_fingerprint", wrapper_fn)?;

    Ok(())
}

/// Python wrapper for complete 25D fingerprint computation
///
/// Computes a comprehensive audio fingerprint with 25 dimensions covering:
/// - Frequency distribution (7D)
/// - Dynamics (3D)
/// - Temporal characteristics (4D)
/// - Spectral features (3D)
/// - Harmonic content (3D)
/// - Variation metrics (3D)
/// - Stereo field (2D)
///
/// Arguments:
///     audio: numpy array of shape (n_samples,) with dtype float32
///     sample_rate: Audio sample rate in Hz (typically 48000)
///     channels: Number of audio channels (1 = mono, 2 = stereo)
///
/// Returns:
///     Dictionary with 25 fingerprint dimensions
///
/// Example:
///     >>> import numpy as np
///     >>> import auralis_dsp
///     >>> audio = np.random.randn(48000).astype(np.float32)
///     >>> fingerprint = auralis_dsp.compute_fingerprint(audio, 48000, 1)
///     >>> print(fingerprint['lufs'], fingerprint['tempo_bpm'])
#[pyfunction(signature = (audio, sample_rate, channels, spectrum=None))]
fn compute_fingerprint_wrapper(
    py: Python<'_>,
    audio: PyReadonlyArray1<'_, f32>,
    sample_rate: u32,
    channels: u32,
    spectrum: Option<PyRefMut<'_, NativeSpectrum>>,
) -> PyResult<Py<PyDict>> {
    let native = spectrum.map(|mut source| std::mem::take(&mut *source));
    // Convert numpy array to Rust vec
    let audio_vec: Vec<f32> = audio.as_array().to_vec();

    if audio_vec.is_empty() {
        return Err(PyErr::new::<pyo3::exceptions::PyValueError, _>(
            "Audio array is empty",
        ));
    }

    if sample_rate == 0 {
        return Err(PyErr::new::<pyo3::exceptions::PyValueError, _>(
            "Sample rate must be > 0",
        ));
    }

    if channels == 0 || channels > 2 {
        return Err(PyErr::new::<pyo3::exceptions::PyValueError, _>(
            "Channels must be 1 (mono) or 2 (stereo)",
        ));
    }

    // Release GIL during CPU-bound computation (#2447).
    // The inner Result uses Box<dyn Error> which is not Send/Ungil, so convert
    // to String (which is) before the detach boundary.
    let fingerprint = py.detach(|| std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        fingerprint_compute::compute_with_spectrum(
            &audio_vec, sample_rate, channels, native.and_then(NativeSpectrum::finish),
        )
            .map_err(|e| e.to_string())
    })))
    .map_err(|e| {
        PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            format!("Rust DSP panic in compute_fingerprint: {}", format_panic(e)),
        )
    })?
    .map_err(|e| {
        PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e)
    })?;

    // Convert fingerprint to Python dict
    let dict = PyDict::new(py);

    // Frequency (7D)
    dict.set_item("sub_bass", fingerprint.sub_bass)?;
    dict.set_item("bass", fingerprint.bass)?;
    dict.set_item("low_mid", fingerprint.low_mid)?;
    dict.set_item("mid", fingerprint.mid)?;
    dict.set_item("upper_mid", fingerprint.upper_mid)?;
    dict.set_item("presence", fingerprint.presence)?;
    dict.set_item("air", fingerprint.air)?;

    // Dynamics (3D)
    dict.set_item("lufs", fingerprint.lufs)?;
    dict.set_item("crest_db", fingerprint.crest_db)?;
    dict.set_item("bass_mid_ratio", fingerprint.bass_mid_ratio)?;

    // Temporal (4D)
    dict.set_item("tempo_bpm", fingerprint.tempo_bpm)?;
    dict.set_item("rhythm_stability", fingerprint.rhythm_stability)?;
    dict.set_item("transient_density", fingerprint.transient_density)?;
    dict.set_item("silence_ratio", fingerprint.silence_ratio)?;

    // Spectral (3D)
    dict.set_item("spectral_centroid", fingerprint.spectral_centroid)?;
    dict.set_item("spectral_rolloff", fingerprint.spectral_rolloff)?;
    dict.set_item("spectral_flatness", fingerprint.spectral_flatness)?;

    // Harmonic (3D)
    dict.set_item("harmonic_ratio", fingerprint.harmonic_ratio)?;
    dict.set_item("pitch_stability", fingerprint.pitch_stability)?;
    dict.set_item("chroma_energy", fingerprint.chroma_energy)?;

    // Variation (3D)
    dict.set_item("dynamic_range_variation", fingerprint.dynamic_range_variation)?;
    dict.set_item("loudness_variation", fingerprint.loudness_variation)?;
    dict.set_item("peak_consistency", fingerprint.peak_consistency)?;

    // Stereo (2D)
    dict.set_item("stereo_width", fingerprint.stereo_width)?;
    dict.set_item("phase_correlation", fingerprint.phase_correlation)?;

    Ok(dict.into())
}
