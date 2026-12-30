"""
Tests for Backend Schemas and Middleware
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Comprehensive tests for Phase B.1 endpoint standardization.

Test Coverage:
- Schemas: Request/response validation and serialization
- Middleware: Validation, error handling, rate limiting, logging
- Helpers: Pagination, batch operations, filtering

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web/backend"))

from schemas import (
    LibraryScanRequest,
    WebSocketErrorResponse,
    WebSocketMessageBase,
    WebSocketMessageType,
)

# schemas.PaginationParams (capped limit at 500) was deleted (#4761): it had
# zero production importers and disagreed with the class actually wired into
# routers, routers.pagination.PaginationParams (capped at 200) — see
# tests/backend/test_pagination.py for that one's coverage.

# ============================================================================
# Helper Function Tests
# ============================================================================









# ============================================================================
# Integration Tests
# ============================================================================



# ============================================================================
# LibraryScanRequest path-validation tests (#3920)
# ============================================================================

class TestLibraryScanRequest:
    """Direct construction tests for the `directories` field.

    Directory path validation (resolve + existence checks) moved out of the
    Pydantic validator into the `scan_library` route handler (#6827), so these
    tests only check structural constraints (max_length, defaults) that the
    model still enforces.
    """

    def test_valid_directories_are_stored_as_is(self, tmp_path):
        request = LibraryScanRequest(directories=[str(tmp_path)])
        assert request.directories == [str(tmp_path)]

    def test_empty_directory_list_is_accepted(self):
        """An empty list has nothing to validate — the caller (routers/library.py)
        is responsible for deciding whether zero directories is meaningful."""
        request = LibraryScanRequest(directories=[])
        assert request.directories == []

    def test_defaults(self, tmp_path):
        request = LibraryScanRequest(directories=[str(tmp_path)])
        assert request.recursive is True
        assert request.skip_existing is True

    def test_max_length_is_enforced(self):
        """directories is bounded to prevent unbounded validation work (#6827)."""
        with pytest.raises(ValidationError):
            LibraryScanRequest(directories=[f"/dir/{i}" for i in range(1001)])


# ============================================================================
# WebSocket schema construction tests (#3920 sibling)
# ============================================================================

class TestWebSocketMessageBase:
    """Direct construction tests — no test previously constructed this model."""

    def test_valid_message_type_is_accepted(self):
        message = WebSocketMessageBase(type=WebSocketMessageType.PING, data=None)
        assert message.type == WebSocketMessageType.PING
        assert message.data is None

    def test_unknown_message_type_is_rejected(self):
        with pytest.raises(ValidationError):
            WebSocketMessageBase(type="not_a_real_type", data=None)

    def test_extra_protocol_envelope_fields_are_preserved(self):
        """extra='allow' must keep correlation_id etc. so request-response
        correlation doesn't time out (fixes #2281)."""
        message = WebSocketMessageBase(
            type=WebSocketMessageType.PING,
            data={"foo": "bar"},
            correlation_id="abc-123",
        )
        assert message.model_dump()["correlation_id"] == "abc-123"


class TestWebSocketErrorResponse:
    """Direct construction tests — no test previously constructed this model."""

    def test_required_fields_and_defaults(self):
        response = WebSocketErrorResponse(error="validation_error", message="Invalid message format")
        assert response.type == "error"
        assert response.error == "validation_error"
        assert response.message == "Invalid message format"
        assert response.timestamp is not None

    def test_missing_required_field_is_rejected(self):
        with pytest.raises(ValidationError):
            WebSocketErrorResponse(message="missing the 'error' field")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
