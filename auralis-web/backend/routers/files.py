"""
Files Router
~~~~~~~~~~~~

Handles file operations: file uploads and supported format queries.

Endpoints:
- POST /api/files/upload - Upload audio files

Note: POST /api/library/scan is handled exclusively by routers/library.py
which supports multiple directories, recursive scanning, and progress callbacks
via WebSocket (fixes #2123).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
from typing import Any
from collections.abc import Callable

from fastapi import APIRouter, Depends




# Upload limits — single source of truth in config.limits (#4033). MAX_UPLOAD_FILES
# bounds how many files one multipart request may carry so a single request can't
# monopolise the backend / bloat the DB (#4349); MAX_UPLOAD_BYTES is the per-file
# byte cap enforced at the read site below.
from .files_models import UploadResultResponse
from .files_deps import _repo_deps
from .files_upload import (
    upload_files,
)


logger = logging.getLogger(__name__)


# ============================================================================
# DEPENDENCY WIRING (#4670)
#
# create_files_router() used to be a closure: both handlers below were nested
# inside it purely to reach get_repository_factory via closure capture, which
# made a handler impossible to import or call without first building the whole
# router. Handlers are now module level; they reach the same callables through
# FastAPI Depends() instead.
#
# Factory calls can coexist in one process (the live app plus throwaway test
# apps), so each router publishes its own deps through a request ContextVar.
# The module-level holder is only the fallback for direct handler calls where
# no router-level dependency ran (#5262).
#
# A handler's Depends() default is only consulted when FastAPI itself invokes
# it for a real request; a direct unit-test call passes the dependency
# explicitly as a keyword argument and never touches _repo_deps at all --
# that's the seam #4670 asked for.
# ============================================================================


def create_files_router(
    get_repository_factory: Callable[[], Any] | None = None
) -> APIRouter:
    """
    Factory function to create files router with dependencies.

    Args:
        get_repository_factory: Callable that returns RepositoryFactory instance

    Returns:
        APIRouter: Configured router instance

    Note:
        Directory scanning is handled by routers/library.py (fixes #2123).
    """
    router = APIRouter(
        tags=["files"],
        dependencies=[Depends(_repo_deps.bind(get_repository_factory))],
    )

    router.add_api_route("/api/files/upload", upload_files, methods=["POST"], response_model=UploadResultResponse)

    return router
