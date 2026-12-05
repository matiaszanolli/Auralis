"""Every missing-fingerprint 404 is enqueued and worded by one helper (#6458).

get_track_fingerprint carried its own copy of enqueue_for_fingerprinting() with differently worded
404 texts (and five INFO lines per request on a polled route). Both it and
require_fingerprinted_tracks now call missing_fingerprint_detail(), so the queue's real answer
produces the same detail on every route.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from routers.fingerprint_status import get_track_fingerprint  # noqa: E402
from routers.similarity_common import require_fingerprinted_tracks  # noqa: E402

pytestmark = pytest.mark.asyncio


def _repos():
    repos = MagicMock()
    repos.tracks.get_by_id.return_value = MagicMock(id=7, title="T")
    repos.fingerprints.get_by_track_id.return_value = None
    repos.fingerprints.exists.return_value = False
    return repos


def _queue(behaviour):
    queue = MagicMock()
    if isinstance(behaviour, Exception):
        queue.enqueue.side_effect = behaviour
    else:
        queue.enqueue.return_value = behaviour
    return queue


async def _detail(call, queue):
    with patch("analysis.fingerprint_queue.get_fingerprint_queue", return_value=queue), \
            pytest.raises(HTTPException) as caught:
        await call()
    assert caught.value.status_code == 404
    return caught.value.detail


@pytest.mark.parametrize("behaviour, wording", [
    (True, "Queued for background processing."),
    (False, "Not queued — the background queue is busy; try again shortly."),
    (RuntimeError("queue gone"), "Not queued — the background queue is busy; try again shortly."),
])
async def test_both_routes_word_the_queue_result_identically(behaviour, wording):
    repos = _repos()

    track_route = await _detail(lambda: get_track_fingerprint(track_id=7, repos=repos), _queue(behaviour))
    similarity_route = await _detail(lambda: require_fingerprinted_tracks(repos, 7), _queue(behaviour))

    assert track_route == similarity_route == f"Track 7 does not have a fingerprint. {wording}"


async def test_no_queue_at_all_is_reported_as_not_queued():
    detail = await _detail(lambda: get_track_fingerprint(track_id=7, repos=_repos()), None)

    assert "Not queued" in detail
