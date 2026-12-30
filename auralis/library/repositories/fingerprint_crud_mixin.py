"""
Fingerprint CRUD Mixin
~~~~~~~~~~~~~~~~~~~~~~

Deprecated write-path operations for ``FingerprintRepository`` — the ORM
``add``/``update``/``delete`` methods were removed in favor of the raw-SQL
``upsert()`` path in ``FingerprintUpsertMixin`` (which includes completeness
checks, the lufs sentinel guard, and the ``expected_filepath`` guard).

Kept as an empty mixin for backwards compatibility with any test fixtures
that may still reference the class name.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from .base import BaseRepository


class FingerprintCrudMixin(BaseRepository):
    """Deprecated CRUD operations for fingerprint rows.

    All production code paths now use ``FingerprintUpsertMixin.upsert()``.
    This mixin is retained only as a placeholder for any test fixtures that
    might still reference the class name.
    """
    pass
