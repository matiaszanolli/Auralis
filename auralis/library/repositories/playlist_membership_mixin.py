"""
Playlist Membership Mixin
~~~~~~~~~~~~~~~~~~~~~~~~~

Adding tracks to a playlist for ``PlaylistRepository``, extracted from
``playlist_repository.py`` (#4511) to stay under the project's 300-line
convention. Pairs with ``playlist_ordering_mixin.py`` (remove/clear/
reorder) — together they cover track membership and position management
— and with ``playlist_crud_mixin.py`` / ``playlist_query_mixin.py``
(single-playlist CRUD and listing/search). All four are always mixed into
``PlaylistRepository`` together.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from sqlalchemy import delete, insert, select, text, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...utils.logging import debug, error
from ..models import Playlist, Track
from ..models.base import track_playlist
from .base import BaseRepository


class PlaylistMembershipMixin(BaseRepository):
    """Track-add operations, sharing the repository's session factory.

    Inherits ``BaseRepository`` directly for ``get_session``/
    ``_session_scope`` (#4604) — same mixin-composes-BaseRepository layout
    the fingerprint mixins use (fingerprint_crud_mixin.py et al, #4511): a
    bare ``Callable[[], AbstractContextManager[Session]]`` annotation for
    ``_session_scope`` does not type-check across sibling mixins composed
    on the same facade (mypy flags it as an incompatible base-class
    definition, unlike the looser plain-attribute check ``get_session``'s
    bare annotation got away with), so direct inheritance is required here.
    """

    def _insert_track_at_next_position(self, session: Session, playlist_id: int, track_id: int) -> None:
        """Insert a (playlist_id, track_id) row at MAX(position)+1, atomically.

        Shared by ``add_track`` and ``add_tracks`` (fixes duplicated SQL, #4248).
        Folds the MAX(position)+1 derivation INTO the INSERT statement via
        INSERT...SELECT so SQLite serialises the read and the write as one
        atomic step — a separate SELECT-then-INSERT leaves a window where two
        concurrent appends both see the same MAX and land on the same
        position. ``INSERT OR IGNORE`` makes the call idempotent if the
        composite PK (track_id, playlist_id) already exists.

        text() form is needed because SQLAlchemy Core's insert().from_select()
        doesn't pass through OR IGNORE cleanly with bound parameters in a way
        SQLite likes. Caller is responsible for commit/rollback.
        """
        session.execute(
            text(
                "INSERT OR IGNORE INTO track_playlist "
                "(track_id, playlist_id, position) "
                "SELECT :tid, :pid, "
                "COALESCE(MAX(position), -1) + 1 "
                "FROM track_playlist WHERE playlist_id = :pid"
            ),
            {"tid": track_id, "pid": playlist_id},
        )

    @staticmethod
    def _remove_for_move(session: Session, playlist_id: int, track_id: int, old: int) -> None:
        """Remove the member and close its gap before computing the target slot."""
        rows = track_playlist.c
        session.execute(delete(track_playlist).where(
            rows.playlist_id == playlist_id, rows.track_id == track_id,
        ))
        session.execute(update(track_playlist).where(
            rows.playlist_id == playlist_id, rows.position > old,
        ).values(position=rows.position - 1))

    @staticmethod
    def _insert_at_slot(session: Session, playlist_id: int, track_id: int, position: int) -> None:
        """Clamp to the post-removal size, open one slot and fill it in this transaction."""
        rows = track_playlist.c
        count = session.scalar(select(func.count()).select_from(track_playlist).where(
            rows.playlist_id == playlist_id,
        )) or 0
        slot = max(0, min(position, count))
        session.execute(update(track_playlist).where(
            rows.playlist_id == playlist_id, rows.position >= slot,
        ).values(position=rows.position + 1))
        session.execute(insert(track_playlist).prefix_with("OR IGNORE").values(
            track_id=track_id, playlist_id=playlist_id, position=slot,
        ))

    def add_track(self, playlist_id: int, track_id: int, position: int | None = None) -> bool:
        """Append idempotently or move an existing member to an explicit zero-based slot.

        Take the write lock before checking membership so concurrent appends and
        relocations cannot select the same position. A missing row returns False.
        """
        with self._write_session_scope() as session:
            try:
                if not session.get(Playlist, playlist_id) or not session.get(Track, track_id):
                    return False
                lookup = select(track_playlist.c.position).where(
                    track_playlist.c.playlist_id == playlist_id, track_playlist.c.track_id == track_id,
                )
                old = session.scalar(lookup)
                if old is not None:
                    if position is None or old == position:
                        return True
                    self._remove_for_move(session, playlist_id, track_id, old)

                if position is None:
                    self._insert_track_at_next_position(session, playlist_id, track_id)
                else:
                    self._insert_at_slot(session, playlist_id, track_id, position)

                landed = session.scalar(lookup)
                if landed is None:
                    error(f"Insert failed for track {track_id} in playlist {playlist_id}")
                    session.rollback()
                    return False
                session.commit()
                debug(f"Added track {track_id} to playlist {playlist_id} at position {landed}")
                return True
            except IntegrityError as exc:
                session.rollback()
                error(f"Unexpected IntegrityError adding track to playlist: {exc}")
                return True

    def add_tracks(self, playlist_id: int, track_ids: list[int]) -> int:
        """Add multiple tracks to a playlist in a single transaction.

        Runs all ``INSERT OR IGNORE ... SELECT COALESCE(MAX(position),-1)+1``
        statements within one session so each insertion sees the previous
        one's position (SQLite read-your-own-writes) and commits once.
        Returns the number of tracks actually inserted (duplicates are silently
        ignored by the ``OR IGNORE`` clause).

        This is the batch equivalent of ``add_track`` used by
        ``POST /api/playlists/{id}/tracks`` to avoid N×to_thread overhead
        for album drag-and-drop and bulk import (fixes #3856).

        Args:
            playlist_id: ID of the target playlist.
            track_ids: Ordered list of track IDs to append.

        Returns:
            Number of new rows inserted (tracks already present are not
            counted). 0 means a missing playlist or nothing new to add; a
            database failure propagates instead of reading as 0 (#6436).
        """
        if not track_ids:
            return 0

        with self._session_scope() as session:
            # Verify the playlist exists once rather than per track.
            playlist = session.execute(
                select(Playlist).where(Playlist.id == playlist_id)
            ).scalars().first()
            if not playlist:
                return 0

            added = 0
            for track_id in track_ids:
                # Skip if the track row doesn't exist in the library.
                if not session.execute(
                    select(Track.id).where(Track.id == track_id)
                ).scalar_one_or_none():
                    continue

                # Skip if already in the playlist (idempotent).
                already_present = session.scalar(
                    select(track_playlist.c.position)
                    .where(track_playlist.c.playlist_id == playlist_id)
                    .where(track_playlist.c.track_id == track_id)
                )
                if already_present is not None:
                    continue

                # Append at next free position.  Because we are inside a
                # single session, MAX(position) already sees the rows we
                # inserted for previous track_ids in this loop — SQLite's
                # read-your-own-writes guarantee closes the position-race
                # that the per-call version had between sessions.
                self._insert_track_at_next_position(session, playlist_id, track_id)
                added += 1

            session.commit()
            debug(
                f"Batch-added {added}/{len(track_ids)} tracks to playlist {playlist.name}"
            )
            return added
