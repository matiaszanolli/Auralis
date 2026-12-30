#!/usr/bin/env python3

"""
Safe error-message mapping for the processing engine
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Maps exceptions raised while loading, processing, or saving audio to a small
set of user-safe category strings. Extracted from processing_engine.py
(#4250 follow-up: the mechanical pool/worker/process_job split landed in
3b01a65e, but the engine module itself kept growing past the 300-line
convention through unrelated bugfixes — this is the next safe slice out of
it). Routers and tests import `_safe_error_message` from here.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import soundfile as sf
from auralis.analysis.fingerprint.audio_fingerprint_analyzer import FingerprintUnavailable
from auralis.utils.logging import Code, ModuleError
from core.encoding import WAVEncoderError

__all__ = ["_safe_error_message"]

class MissingReferenceError(FileNotFoundError):
    """A required reference disappeared between submission and decoding."""


# Maps exception types to user-safe messages.  Order matters: first
# match wins, so put specific types before broad ones.
_ERROR_CATEGORIES: list[tuple[type[BaseException], str]] = [
    # #5147: WAVEncoderError used to be appended here inside a
    # `try: from encoding.wav_encoder import ... except ImportError: pass`,
    # because that module was only importable when auralis-web/backend
    # happened to be on sys.path. Any environment where that failed silently
    # lost the mapping and reported encoder failures under the generic
    # message. It now comes from the core.encoding package, which is a normal
    # relative sibling and cannot fail to import, so it is stated inline.
    (MissingReferenceError, "Required reference audio file is missing"),
    (WAVEncoderError, "Audio encoding failed"),
    # #6107: used to be a silent bypass reported as "Processing complete".
    (FingerprintUnavailable, "Audio analysis failed; the track was not mastered"),
    (FileNotFoundError, "Audio file not found"),
    (PermissionError, "Permission denied accessing audio file"),
    (OSError, "Audio file could not be read"),
    (ValueError, "Invalid audio data or parameters"),
    (MemoryError, "Insufficient memory to process audio"),
]

# auralis.io.unified_loader (and its loaders/ siblings) raise ModuleError — a
# bare Exception subclass — for every load failure instead of a stdlib
# exception type, so it never matched _ERROR_CATEGORIES above and every load
# failure collapsed into the generic fallback (#4769). ModuleError.code is the
# formatted "<Code.* value>: <detail>" string, so match on its prefix rather
# than isinstance. Order matters: first match wins.
_MODULE_ERROR_CATEGORIES: list[tuple[str, str]] = [
    (Code.ERROR_FILE_NOT_FOUND, "Audio file not found"),
    (Code.ERROR_EMPTY_FILE, "Audio file is empty"),
    (Code.ERROR_EMPTY_AUDIO, "Audio file contains no audio data"),
    (Code.ERROR_UNSUPPORTED_FORMAT, "Unsupported audio format"),
    (Code.ERROR_INVALID_SAMPLE_RATE, "Invalid audio sample rate"),
    (Code.ERROR_INVALID_AUDIO, "Invalid or corrupted audio data"),
    (Code.ERROR_TRUNCATED_FILE, "Audio file appears to be truncated or incomplete"),
    (Code.ERROR_CORRUPTED, "Audio file is corrupted or unsupported"),
    (Code.ERROR_FFMPEG_NOT_FOUND, "Audio decoder unavailable on server"),
    (Code.ERROR_FFMPEG_TIMEOUT, "Audio conversion timed out"),
    (Code.ERROR_FFMPEG_CONVERSION, "Audio file could not be converted"),
    (Code.ERROR_LOADING, "Audio file could not be loaded"),
    (Code.ERROR_VALIDATION, "Audio validation failed"),
    (Code.ERROR_NAN_DETECTED, "Audio file contains invalid sample values"),
]


# libsndfile error codes (sndfile.h SF_ERR_*): 1 unrecognised format, 2 system
# error (open failed: missing or unreadable), 4 unsupported encoding. Anything
# else is a format-specific "malformed" code (e.g. 71, no WAV 'data' chunk).
_LIBSNDFILE_SYSTEM_ERROR = 2
_LIBSNDFILE_UNSUPPORTED_ENCODING = 4


def _libsndfile_message(exc: "sf.LibsndfileError") -> str:
    """Category for a libsndfile failure. The normal-stream path opens FLAC/WAV/AIFF
    with ``sf.SoundFile`` directly (no unified loader), and LibsndfileError is a
    RuntimeError, so it matched no category and every corrupt, empty or missing file
    read as the generic default (#5957)."""
    code = getattr(exc, "code", None)
    if code == _LIBSNDFILE_SYSTEM_ERROR:
        return "Audio file not found or could not be opened"
    if code == _LIBSNDFILE_UNSUPPORTED_ENCODING:
        return "Unsupported audio format"
    return "Audio file is corrupted or unsupported"


def _safe_error_message(
    exc: Exception,
    default: str = "An unexpected error occurred during processing",
) -> str:
    """Return a user-safe error category for *exc*.

    *default* is returned when *exc* matches no category — the streaming
    entry points pass their own wording (#5488).

    The raw exception is intentionally NOT included — callers must log
    it separately so internal paths / library internals stay server-side.
    This also applies to ModuleError.code, which can embed absolute paths
    or raw FFmpeg stderr; only the mapped category string is ever returned.
    """
    if isinstance(exc, ModuleError):
        code = getattr(exc, "code", "") or ""
        for prefix, message in _MODULE_ERROR_CATEGORIES:
            if code.startswith(prefix):
                return message
        return "Audio file could not be processed"
    if isinstance(exc, sf.LibsndfileError):
        return _libsndfile_message(exc)
    for exc_type, message in _ERROR_CATEGORIES:
        if isinstance(exc, exc_type):
            return message
    return default
