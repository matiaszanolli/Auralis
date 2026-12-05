"""Player vocabularies shared by the request, state and WebSocket payload models.

``RepeatMode`` is the one spelling of the repeat-mode set (#6483). It used to be written out
in ``PlayerState``, ``RepeatModeRequest``, ``QueueInfoResponse`` and the outbound payloads, each
copy self-consistent, so adding a mode meant editing all of them and no type check caught a miss
(the request model would 422 a value the WebSocket payload emits). The playback-state set is
``player_state.PlaybackState``, which the payload models use directly.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from typing import Literal, get_args

RepeatMode = Literal["off", "all", "one"]

# For a runtime membership test (queue_enrichment); derived, so it cannot drift from the Literal.
REPEAT_MODES: tuple[str, ...] = get_args(RepeatMode)
