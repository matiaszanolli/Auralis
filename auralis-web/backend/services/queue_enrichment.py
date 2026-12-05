"""
Queue Enrichment

The read half of the queue endpoint: turning the engine queue's filepath-only
entries into the canonical TrackInfo shape GET /api/player/queue is typed
against, and resolving the fields the engine cannot express on its own.

Extracted from queue_service.py in #4260. The split follows the real seam in
that file: the engine queue is authoritative for order and contents but stores
impoverished entries, so every read has to reconcile it against the player
state manager and the library. That reconciliation is pure derivation with no
mutation, no locking and no broadcasts, which makes it both the largest
self-contained block in the service and the easiest part to test in isolation.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from player_state import TrackInfo
from schemas import REPEAT_MODES
from websocket.outbound.player import TrackPayload

logger = logging.getLogger(__name__)


def to_track_payload(track: TrackInfo) -> TrackPayload:
    """The client-facing wire shape of a TrackInfo (#5455).

    Built field by field rather than from ``model_dump()`` so a WS payload
    typed as ``TrackPayload`` cannot be handed a raw engine queue dict — and
    ``filepath``, which #3205 keeps server-side, has no field to land in.
    """
    return TrackPayload(
        id=track.id,
        title=track.title,
        artists=list(track.artists),
        artist=track.artist,
        album=track.album,
        duration=track.duration,
        artwork_url=track.artwork_url,
        format=track.format,
    )


def rebase_index(resolved: list[Any], index: Any) -> Any:
    """Re-base a queue index over the entries that resolved to no library track (#5934).

    Those entries are dropped from the client's list, so the index counts only the
    survivors before it; a dropped current entry becomes -1. An index that is not an
    int in range is returned unchanged. The queue read and the queue_changed broadcast
    both go through here, so they point at the same row for the same queue.
    """
    if not isinstance(index, int) or not 0 <= index < len(resolved):
        return index
    if resolved[index] is None:
        return -1
    return sum(1 for ti in resolved[:index] if ti is not None)


def entry_filepath(entry: Any) -> str | None:
    """Extract a filepath from an engine queue entry (dict or TrackInfo)."""
    if isinstance(entry, TrackInfo):
        return entry.filepath
    if isinstance(entry, dict):
        fp = entry.get("filepath") or entry.get("file_path")
        return fp if isinstance(fp, str) else None
    fp = getattr(entry, "filepath", None)
    return fp if isinstance(fp, str) else None


class QueueEnricher:
    """Derives the queue read model from the engine queue plus its collaborators.

    Holds no queue state of its own — every method takes what the engine
    reported and reconciles it against the state manager and library.
    """

    def __init__(
        self,
        player_state_manager: Any,
        library_database: Any,
        create_track_info_fn: Callable[[Any], Any],
    ) -> None:
        self.player_state_manager: Any = player_state_manager
        self.library_database: Any = library_database
        self.create_track_info_fn: Callable[[Any], Any] = create_track_info_fn

    async def resolve_tracks(self, entries: list[Any]) -> list[TrackInfo | None]:
        """Resolve engine queue entries position-for-position, None where
        an entry resolves to no track.

        Uses the player state manager's TrackInfo queue as an in-memory
        filepath map (it covers the whole queue right after set_queue), and
        falls back to a single batched library lookup for any filepath it does
        not cover (e.g. a track appended via add-track since the last
        set_queue). Keeping positions lets a caller that also reports an index
        into the queue re-base it past dropped entries (#5455).
        """
        if not entries:
            return []

        # 1) Build filepath -> TrackInfo from the state manager snapshot.
        by_fp: dict[str, TrackInfo] = {}
        if self.player_state_manager is not None:
            try:
                state = self.player_state_manager.get_state()
            except Exception as e:
                logger.debug(f"player_state_manager.get_state() failed; falling back to engine-order-only queue: {e}", exc_info=True)
                state = None
            for ti in getattr(state, "queue", None) or []:
                fp = getattr(ti, "filepath", None)
                if fp:
                    by_fp[fp] = ti

        filepaths = [entry_filepath(e) for e in entries]

        # 2) Resolve filepaths missing from the state map via the library.
        missing = list(dict.fromkeys(fp for fp in filepaths if fp and fp not in by_fp))
        if missing and self.library_database is not None:
            def _lookup() -> dict[str, TrackInfo]:
                found: dict[str, TrackInfo] = {}
                tracks = self.library_database.tracks.get_by_paths(missing)
                for fp, track in tracks.items():
                    ti = self.create_track_info_fn(track) if track else None
                    if ti is not None:
                        found[fp] = ti
                return found
            by_fp.update(await asyncio.to_thread(_lookup))

        # 3) Resolved TrackInfo in engine order; None for unresolvable ones.
        resolved: list[TrackInfo | None] = []
        for entry, fp in zip(entries, filepaths):
            if isinstance(entry, TrackInfo):
                resolved.append(entry)
            else:
                resolved.append(by_fp.get(fp) if fp is not None else None)
        return resolved

    def resolve_repeat_mode(self, info: dict[str, Any]) -> str:
        """Resolve the three-valued repeat mode for the queue response (#3896).

        Mirrors the #4374 enrichment split: the engine queue is authoritative
        for order and contents, but it only tracks a boolean `repeat_enabled`
        and cannot distinguish "all" from "one". The three-valued
        `PlayerState.repeat_mode` lives on the state manager, so prefer that and
        fall back to widening the engine bool when no state manager is attached
        (the bool means "repeat the queue", i.e. "all").

        `repeat_enabled` is popped rather than left in place: QueueInfoResponse
        sets `extra='allow'`, so a stale key would otherwise still be emitted
        alongside the new one and the rename would not actually land.
        """
        engine_repeat = bool(info.pop("repeat_enabled", False))

        if self.player_state_manager is not None:
            try:
                state = self.player_state_manager.get_state()
            except Exception as e:
                logger.debug(f"player_state_manager.get_state() failed; falling back to the engine's boolean repeat flag: {e}", exc_info=True)
                state = None
            mode = getattr(state, "repeat_mode", None)
            if mode in REPEAT_MODES:
                return str(mode)

        return "all" if engine_repeat else "off"

    def resolve_current_track(
        self, tracks: list[TrackInfo], raw_current: Any, current_index: int
    ) -> TrackInfo | None:
        """Pick the current track from the enriched list.

        Matches on the engine's reported current filepath so it stays correct
        even if an unresolvable entry was dropped; falls back to current_index.
        """
        cur_fp = entry_filepath(raw_current) if raw_current is not None else None
        if cur_fp is not None:
            match = next((t for t in tracks if t.filepath == cur_fp), None)
            if match is not None:
                return match
        if 0 <= current_index < len(tracks):
            return tracks[current_index]
        return None
