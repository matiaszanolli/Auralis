"""Hand-rolled session rollbacks stay in BaseRepository only (#6403)."""

from pathlib import Path

REPOSITORIES = Path(__file__).resolve().parent.parent / "auralis" / "library" / "repositories"


def test_no_repository_outside_base_calls_session_rollback():
    offenders = []
    for path in sorted(REPOSITORIES.glob("*.py")):
        if path.name == "base.py":
            continue
        if "session.rollback()" in path.read_text():
            offenders.append(path.name)

    assert offenders == []
