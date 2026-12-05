"""enqueue-all re-fingerprints outdated rows, as the status route counts them pending (#6451).

#5891 made the status route count an older-algorithm row as pending, but enqueue-all read the
repository's other pending (total minus current and outdated) and an id query that returned only
tracks with no row. After a FINGERPRINT_ALGORITHM_VERSION bump, "Analyse remaining" showed N
pending and answered "All tracks already have fingerprints!" with nothing enqueued.
"""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from auralis.__version__ import FINGERPRINT_ALGORITHM_VERSION  # noqa: E402
from auralis.library.migration_manager import MigrationManager  # noqa: E402
from auralis.library.models import Track  # noqa: E402
from auralis.library.repositories.fingerprint_repository import FingerprintRepository  # noqa: E402
from auralis.library.repositories.fingerprint_shared import PLACEHOLDER_LUFS_SENTINEL  # noqa: E402
from auralis.library.repositories.fingerprint_stats_repository import FingerprintStatsRepository  # noqa: E402
from tests.auralis.library.test_reference_cloud_v15 import _seed_track_and_fp  # noqa: E402

OLD = FINGERPRINT_ALGORITHM_VERSION - 1


@pytest.fixture
def library():
    """Yield a seeder and repos over a migrated temporary database."""
    db_path = Path(tempfile.mkdtemp()) / "library.db"
    manager = MigrationManager(str(db_path))
    assert manager.migrate_to_latest()
    engine = create_engine(f"sqlite:///{db_path}")
    factory = sessionmaker(bind=engine)

    def seed(*, current=(), outdated=(), missing=(), placeholder=(), claimed=()):
        with factory() as session:
            for track_id in current:
                _seed_track_and_fp(session, track_id)
            for track_id in outdated:
                _seed_track_and_fp(session, track_id, fingerprint_version=OLD)
            for track_id in placeholder:
                _seed_track_and_fp(session, track_id, lufs=PLACEHOLDER_LUFS_SENTINEL)
            for track_id in claimed:  # the outdated-row worker's in-progress claim
                _seed_track_and_fp(session, track_id, fingerprint_version=0)
            for track_id in missing:
                session.add(Track(id=track_id, filepath=f"/m/{track_id}.flac", title=str(track_id),
                                  duration=1.0, sample_rate=44100, channels=2, format="FLAC"))
            session.commit()

    repos = SimpleNamespace(fingerprints=FingerprintRepository(factory),
                            fingerprint_stats=FingerprintStatsRepository(factory))
    try:
        yield seed, repos
    finally:
        engine.dispose()
        manager.close()


def _queue():
    queue = MagicMock(MAX_QUEUE_SIZE=5000)
    queue.enqueue_many.side_effect = lambda ids: (len(ids), 0, 0)
    return queue


async def _enqueue_all(repos, queue):
    from routers.fingerprint_queue import enqueue_all_missing_fingerprints

    with patch("analysis.fingerprint_queue.get_fingerprint_queue", return_value=queue):
        return await enqueue_all_missing_fingerprints(limit=None, repos=repos)


def test_missing_ids_cover_outdated_rows_but_not_in_progress_ones(library):
    seed, repos = library
    seed(current=[1], outdated=[2], missing=[3], placeholder=[4], claimed=[5])

    assert repos.fingerprints.get_missing_fingerprint_ids() == [2, 3]

    stats = repos.fingerprint_stats.get_fingerprint_stats()
    assert (stats["total"], stats["current"], stats["outdated"]) == (5, 1, 1)
    assert stats["fingerprinted"] == 2
    assert stats["pending"] == 4  # every track without a current fingerprint


@pytest.mark.asyncio
async def test_enqueue_all_enqueues_outdated_rows_when_nothing_is_missing(library):
    seed, repos = library
    seed(current=[1], outdated=[2, 3])
    queue = _queue()

    result = await _enqueue_all(repos, queue)

    queue.enqueue_many.assert_called_once_with([2, 3])
    assert result["enqueued"] == 2
    assert result["already_fingerprinted"] == 1
    assert result["pending_after"] == 0
    assert "All tracks" not in result["message"]


@pytest.mark.asyncio
async def test_status_route_and_enqueue_all_agree_on_pending(library):
    from routers.fingerprint_status import get_fingerprinting_status

    seed, repos = library
    seed(current=[1], outdated=[2], missing=[3])

    status = await get_fingerprinting_status(repos=repos)
    result = await _enqueue_all(repos, _queue())

    assert status["pending_tracks"] == 2
    assert result["enqueued"] + result["pending_after"] == status["pending_tracks"]
    assert result["already_fingerprinted"] == status["fingerprinted_tracks"] == 1
