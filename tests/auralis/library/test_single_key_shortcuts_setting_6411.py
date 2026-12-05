"""
The single-key shortcuts switch persists in user_settings (#6411)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

WCAG 2.1.4 needs the unmodified ``m`` / ``1`` / ``2`` / ``3`` / ``/`` / ``?`` shortcuts to be
switchable off. ``user_settings.single_key_shortcuts`` stores the choice (default on); migration
v034 -> v035 adds it to an existing database without touching the saved row.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from auralis.library.migration_manager import MigrationManager
from auralis.library.models import UserSettings


def _settings_columns(engine) -> set[str]:
    with engine.connect() as conn:
        return {row[1] for row in conn.execute(text("PRAGMA table_info(user_settings)"))}


def test_model_defaults_on_and_serialises():
    settings = UserSettings(volume=0.5)

    assert UserSettings.__table__.c.single_key_shortcuts.default.arg is True
    assert UserSettings(volume=0.5, single_key_shortcuts=False).to_dict()['single_key_shortcuts'] is False
    assert 'single_key_shortcuts' in settings.to_dict()


def test_fresh_database_has_the_column_and_stores_the_choice(tmp_path):
    with MigrationManager(str(tmp_path / "fresh.db")) as manager:
        assert manager.initialize_fresh_database()
        assert 'single_key_shortcuts' in _settings_columns(manager.engine)
        with Session(manager.engine) as session:
            session.add(UserSettings(id=1, single_key_shortcuts=False))
            session.commit()
        with manager.engine.connect() as conn:
            assert conn.execute(text("SELECT single_key_shortcuts FROM user_settings")).scalar() == 0


def test_v034_database_gains_the_column_on_and_keeps_its_row(tmp_path):
    db_path = str(tmp_path / "v34.db")
    with MigrationManager(db_path) as manager:
        assert manager.initialize_fresh_database()
        with Session(manager.engine) as session:
            session.add(UserSettings(id=1, volume=0.42))
            session.commit()
        with manager.engine.begin() as conn:
            conn.execute(text("ALTER TABLE user_settings DROP COLUMN single_key_shortcuts"))
            conn.execute(text("UPDATE schema_version SET version = 34"))
        assert 'single_key_shortcuts' not in _settings_columns(manager.engine)

    with MigrationManager(db_path) as manager:
        assert manager.get_current_version() == 34
        assert manager.migrate_to_latest()
        assert 'single_key_shortcuts' in _settings_columns(manager.engine)
        with manager.engine.connect() as conn:
            row = conn.execute(text("SELECT volume, single_key_shortcuts FROM user_settings WHERE id = 1")).one()
        assert tuple(row) == (0.42, 1)
