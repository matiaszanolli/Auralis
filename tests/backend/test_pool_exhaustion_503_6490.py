"""An exhausted connection pool is a retryable 503, not a 500 (#6490).

QueuePool raises ``sqlalchemy.exc.TimeoutError`` after ``pool_timeout``. It is a direct
SQLAlchemyError, not an OperationalError, so handle_query_error (and the similarity-family
decorator) sent it to the generic 500 with an ERROR traceback.
"""

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend"))

from routers.errors import (  # noqa: E402
    InternalServerError,
    ServiceUnavailableError,
    handle_query_error,
)
from routers.similarity_common import _with_similarity_error_handling  # noqa: E402


@pytest.fixture
def pool_timeout_error(tmp_path):
    """The exception a real QueuePool raises when every connection is checked out."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'pool.db'}", pool_size=1, max_overflow=0, pool_timeout=0.05,
    )
    try:
        with engine.connect():
            with pytest.raises(PoolTimeoutError) as caught:
                engine.connect()
        return caught.value
    finally:
        engine.dispose()


def test_the_pool_error_is_not_an_operational_error(pool_timeout_error):
    """Why the old isinstance check missed it."""
    assert isinstance(pool_timeout_error, SQLAlchemyError)
    assert not isinstance(pool_timeout_error, OperationalError)


def test_handle_query_error_maps_pool_exhaustion_to_503(pool_timeout_error):
    with pytest.raises(ServiceUnavailableError) as caught:
        raise handle_query_error("list tracks", pool_timeout_error)

    assert caught.value.status_code == 503
    assert "list tracks" in caught.value.detail
    assert "QueuePool" not in caught.value.detail


def test_handle_query_error_still_maps_a_locked_database_to_503():
    locked = OperationalError("SELECT 1", {}, Exception("database is locked"))

    with pytest.raises(ServiceUnavailableError):
        raise handle_query_error("list tracks", locked)


def test_other_database_errors_stay_a_500():
    with pytest.raises(InternalServerError) as caught:
        raise handle_query_error("list tracks", SQLAlchemyError("boom"))

    assert caught.value.status_code == 500


@pytest.mark.asyncio
async def test_the_similarity_decorator_maps_pool_exhaustion_to_503(pool_timeout_error):
    @_with_similarity_error_handling("find similar tracks")
    async def route():
        raise pool_timeout_error

    with pytest.raises(HTTPException) as caught:
        await route()

    assert caught.value.status_code == 503
    assert "find similar tracks" in str(caught.value.detail)
    assert "QueuePool" not in str(caught.value.detail)


def test_the_fixture_engine_really_works(tmp_path):
    """Guard: the helper engine is usable, so the timeout above is the pool, not a bad URL."""
    engine = create_engine(f"sqlite:///{tmp_path / 'ok.db'}", pool_size=1, max_overflow=0)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar() == 1
    finally:
        engine.dispose()
