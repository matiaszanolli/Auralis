"""
Shared local input guard for ffmpeg and ffprobe (#5733).


:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import os
import re

from ...utils.logging import Code, ModuleError

# A path libavformat would parse as a protocol (`pipe:0`, `concat:a|b`, `data:...`; #4834): two or more
# characters before the colon, so a single-letter Windows drive ("C:\\Users") never matches.
_PROTOCOL_PREFIX_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9+.\-]+:')
# libavformat's own scheme rule (any [A-Za-z0-9+.-] run, digit first): decides the "./" anchor (#6317).
_SCHEME_LIKE_RE = re.compile(r'^[A-Za-z0-9+.\-]+:')


def reject_protocol_path(file_path_str: str) -> None:
    """Raise ``ModuleError`` if *file_path_str* looks like an FFmpeg protocol specifier (#4834)."""
    if _PROTOCOL_PREFIX_RE.match(file_path_str):
        raise ModuleError(
            f"{Code.ERROR_UNSUPPORTED_FORMAT}: URL/protocol inputs are not allowed",
            path=file_path_str,
        )


def ffmpeg_input_path(file_path_str: str) -> str:
    """Anchor regular local names such as Live: Concert.mp3 with ./.

    Reject protocol inputs and protocol-shaped symlinks before anchoring,
    since libavformat only recognizes schemes at the start of an argument.
    """
    if (
        _SCHEME_LIKE_RE.match(file_path_str)
        and not os.path.isabs(file_path_str)  # a Windows "C:\\..." drive path is absolute, not a scheme
        and os.path.isfile(file_path_str)
    ):
        # Reject symlinks with protocol-shaped names to prevent path traversal.
        # os.path.isfile() follows symlinks, so we must explicitly check for them.
        if os.path.islink(file_path_str):
            reject_protocol_path(file_path_str)
        return f"./{file_path_str}"
    reject_protocol_path(file_path_str)
    return file_path_str
