"""Id-list bodies are `track_ids`, and an id field is not called `processing` (#6485).

Queue writes require track_ids. Responses use tracks for full objects.
Fingerprint status identifies the active track separately from queue counts.
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from routers.fingerprint_queue import get_fingerprint_queue_status  # noqa: E402
from routers.fingerprint_queue_models import FingerprintQueueStatusResponse  # noqa: E402
from routers.player_models import SetQueueRequest  # noqa: E402
from routers.player_queue import _get_queue_service, set_queue  # noqa: E402
from schemas.request_bounds import MAX_TRACK_ID_LIST  # noqa: E402


@pytest.fixture
def queue_client():
    service = MagicMock()
    service.set_queue = AsyncMock(return_value={"message": "ok"})
    app = FastAPI()
    app.add_api_route("/api/player/queue", set_queue, methods=["POST"])
    app.dependency_overrides[_get_queue_service] = lambda: service
    return TestClient(app), service


class TestSetQueueRequestSpellings:
    def test_track_ids_is_accepted(self):
        request = SetQueueRequest.model_validate({"track_ids": [3, 1, 2], "start_index": 1})

        assert request.track_ids == [3, 1, 2]
        assert request.start_index == 1

    def test_tracks_does_not_supply_the_required_ids(self):
        with pytest.raises(ValidationError) as caught:
            SetQueueRequest.model_validate({"tracks": [1]})

        error = caught.value.errors()[0]
        assert error["type"] == "missing"
        assert error["loc"] == ("track_ids",)

    @pytest.mark.parametrize("bad", [[0], [-1], ["a"], list(range(1, MAX_TRACK_ID_LIST + 2))])
    def test_track_id_bounds(self, bad):
        with pytest.raises(ValidationError) as caught:
            SetQueueRequest.model_validate({"track_ids": bad})

        assert caught.value.errors()[0]["loc"][0] == "track_ids"

    def test_the_published_schema_names_only_track_ids(self):
        schema = SetQueueRequest.model_json_schema()

        assert "track_ids" in schema["properties"]
        assert "tracks" not in schema["properties"]
        assert schema["required"] == ["track_ids"]


class TestSetQueueRoute:
    def test_track_ids_reach_the_service_in_order(self, queue_client):
        client, service = queue_client

        response = client.post("/api/player/queue", json={"track_ids": [7, 8, 9], "start_index": 2})

        assert response.status_code == 200
        service.set_queue.assert_awaited_once_with([7, 8, 9], 2)

    @pytest.mark.parametrize("body", [{"start_index": 0}, {"tracks": [1]}])
    def test_missing_track_ids_is_a_422(self, queue_client, body):
        client, service = queue_client

        response = client.post("/api/player/queue", json=body)

        assert response.status_code == 422
        service.set_queue.assert_not_awaited()


class TestFingerprintQueueStatusField:
    @pytest.mark.asyncio
    async def test_the_id_is_exposed_as_processing_track_id(self):
        queue = MagicMock()
        queue.get_stats.return_value = {
            "queued": 3, "processing": 42, "completed": 10, "failed": 1, "is_running": True,
        }

        with patch("analysis.fingerprint_queue.get_fingerprint_queue", return_value=queue):
            body = await get_fingerprint_queue_status()
        response = FingerprintQueueStatusResponse(**body).model_dump()

        assert response["processing_track_id"] == 42
        assert response["queued"] == 3
        assert "processing" not in response

    @pytest.mark.asyncio
    async def test_an_idle_queue_reports_null_not_zero(self):
        queue = MagicMock()
        queue.get_stats.return_value = {"queued": 0, "processing": None, "completed": 0, "failed": 0}

        with patch("analysis.fingerprint_queue.get_fingerprint_queue", return_value=queue):
            body = await get_fingerprint_queue_status()

        assert body["processing_track_id"] is None
        assert "processing" not in body

    def test_the_response_model_has_no_field_called_processing(self):
        assert "processing_track_id" in FingerprintQueueStatusResponse.model_fields
        assert "processing" not in FingerprintQueueStatusResponse.model_fields
