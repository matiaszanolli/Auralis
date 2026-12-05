"""
Track deletion
~~~~~~~~~~~~~~

The one place that removes ``tracks`` rows, so the single-track and the two
bulk paths cannot drift apart again (#5557).

``track_artist``, ``track_genre`` and ``track_playlist`` reference ``tracks.id``
with no ``ON DELETE`` action and SQLite runs with ``PRAGMA foreign_keys=ON``.
A Core ``DELETE FROM tracks`` therefore fails with a FOREIGN KEY error as soon
as one doomed track has an artist, genre or playlist row, and unlike
``session.delete(track)`` it does not make the ORM clear those rows first.
``cleanup_missing_files()`` and ``remove_tracks_under_folder()`` hit exactly
that, and their callers swallow the exception, so the prunes of #5458/#5467
silently did nothing for nearly every real track. Fingerprint and
similarity-graph children are removed by the database's ``ondelete='CASCADE'``.

A removed track whose file POST /api/files/upload stored in ``uploads_dir()``
takes that file with it once the transaction commits, which is what frees the
upload quota (#6453); nothing else ever deletes from that directory.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from sqlalchemy import CursorResult, delete, event, or_, update, select
from sqlalchemy.orm import Session

from ..data_dir import uploads_dir
from ..models import Track, track_artist, track_genre, track_playlist
from .orphan_pruning import prune_orphans

logger = logging.getLogger(__name__)

# The association tables that predate ON DELETE CASCADE.
_TRACK_ASSOCIATIONS = (track_playlist, track_genre, track_artist)

# session.info key: upload files to unlink when the session's transaction commits.
_PENDING_UPLOAD_UNLINKS = "auralis_pending_upload_unlinks"


def release_uploaded_files(session: Session, *criteria: Any) -> None:
    """Unlink, after the caller commits, the upload files of the tracks matching ``criteria``.

    No criteria means every track (library reset). Only files directly in
    ``uploads_dir()`` qualify; a library track elsewhere is the user's file and
    is never touched. A rollback discards the list, so a surviving row never
    loses its file.
    """
    roots = {uploads_dir(), uploads_dir().resolve()}
    under_uploads = or_(*(Track.filepath.startswith(f"{root}{os.sep}") for root in roots))
    paths = [
        path for path in session.execute(select(Track.filepath).where(under_uploads, *criteria)).scalars()
        if Path(path).parent in roots
    ]
    if paths:
        session.info.setdefault(_PENDING_UPLOAD_UNLINKS, []).extend(paths)


@event.listens_for(Session, "after_commit")
def _unlink_released_uploads(session: Session) -> None:
    for path in session.info.pop(_PENDING_UPLOAD_UNLINKS, ()):
        try:
            Path(path).unlink(missing_ok=True)
        except OSError as e:
            logger.warning(f"Could not remove released upload {path}: {e}")


@event.listens_for(Session, "after_rollback")
def _forget_released_uploads(session: Session) -> None:
    session.info.pop(_PENDING_UPLOAD_UNLINKS, None)


def delete_tracks_by_ids(session: Session, track_ids: Sequence[int]) -> int:
    """Delete tracks and their association rows in the caller's transaction.

    Also prunes the albums, artists and genres left without tracks (#5596).
    Does not commit; the caller owns the transaction. Callers batch their ids
    (the repository loops use 1000), well under SQLite's bound-variable limit.

    Returns:
        Number of ``tracks`` rows deleted.
    """
    if not track_ids:
        return 0
    release_uploaded_files(session, Track.id.in_(track_ids))

    # Capture the playlists that are about to lose rows so their positions
    # can be re-compacted after the delete (#5573): the association rows are
    # removed without shifting, which left positions like (A,0),(C,2) and
    # made reorder_track's from_index lookups miss.
    affected_playlists = session.execute(
        select(track_playlist.c.playlist_id)
        .where(track_playlist.c.track_id.in_(track_ids))
        .distinct()
    ).scalars().all()

    for association in _TRACK_ASSOCIATIONS:
        session.execute(delete(association).where(association.c.track_id.in_(track_ids)))

    # Compact track_playlist positions for every affected playlist: renumber
    # the surviving rows 0..N-1 in their current order.
    for playlist_id in affected_playlists:
        surviving = session.execute(
            select(track_playlist.c.track_id)
            .where(track_playlist.c.playlist_id == playlist_id)
            .order_by(track_playlist.c.position)
        ).scalars().all()
        for new_position, survivor_id in enumerate(surviving):
            session.execute(
                update(track_playlist)
                .where(track_playlist.c.playlist_id == playlist_id)
                .where(track_playlist.c.track_id == survivor_id)
                .values(position=new_position)
            )
    # session.execute() is typed as Result although a DML statement returns a
    # CursorResult with rowcount.
    result = cast(CursorResult[Any], session.execute(delete(Track).where(Track.id.in_(track_ids))))
    deleted = int(result.rowcount)
    if deleted:
        prune_orphans(session)  # albums/artists/genres that just lost their last track (#5596)
    return deleted
