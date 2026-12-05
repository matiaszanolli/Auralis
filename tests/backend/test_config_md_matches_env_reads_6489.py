"""CONFIG.md lists every environment variable the code reads, and where (#6489).

The doc is the one place an operator learns the per-deployment switches. It had lost ~15 of
them (rate limits, pool sizes, port, dev mode, log level, ...) and pointed two rows at modules
that no longer read the variable, because nothing tied it to the code that reads them.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "auralis-web" / "backend"
CONFIG_MD = BACKEND / "CONFIG.md"

# A quoted name is a read (os.environ / getenv / get_int_env / a process.env key). Bare
# identifiers that merely look like one (``AURALIS_VERSION = __version__``) are not.
_QUOTED_NAME = re.compile(r"""["'](AURALIS_[A-Z0-9_]+)["']""")
_JS_ENV_NAME = re.compile(r"process\.env\.(AURALIS_[A-Z0-9_]+)")
_SKIP_PARTS = {"tests", "node_modules", "__pycache__", "dist", "release", "resources", ".venv"}


def _env_names_read_by_code() -> dict[str, set[str]]:
    sources = [
        *BACKEND.rglob("*.py"), *(ROOT / "auralis").rglob("*.py"),
        *(ROOT / "desktop").glob("*.js"), ROOT / "launch-auralis-web.py",
    ]
    found: dict[str, set[str]] = {}
    for path in sources:
        if _SKIP_PARTS & set(path.relative_to(ROOT).parts) or ".test." in path.name:
            continue
        text = path.read_text()
        for name in (*_QUOTED_NAME.findall(text), *_JS_ENV_NAME.findall(text)):
            found.setdefault(name, set()).add(path.relative_to(ROOT).as_posix())
    return found


def _documented() -> tuple[set[str], list[tuple[str, list[str]]]]:
    """(names the doc covers, [(name, files cited in its 'Read in' column)])."""
    text = CONFIG_MD.read_text()
    names = {n for n in re.findall(r"AURALIS_[A-Z0-9_]+", text) if not n.endswith("_")}
    # The rate-limit table documents `AURALIS_RATE_LIMIT_<NAME>_{MAX,WINDOW}` once per <NAME> row.
    section = text.split("## HTTP rate limits", 1)[1].split("\n## ", 1)[0]
    for suffix in re.findall(r"^\| `([A-Z_]+)` \|", section, flags=re.MULTILINE):
        names |= {f"AURALIS_RATE_LIMIT_{suffix}_MAX", f"AURALIS_RATE_LIMIT_{suffix}_WINDOW"}
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"`[A-Z][A-Z0-9_]+`", cells[0]):
            rows.append((cells[0].strip("`"), re.findall(r"`([\w/.-]+\.(?:py|js))", cells[2])))
    return names, rows


def test_every_env_name_the_code_reads_is_documented():
    documented, _ = _documented()
    missing = {n: sorted(f) for n, f in _env_names_read_by_code().items() if n not in documented}
    assert missing == {}, f"CONFIG.md lacks these variables read by code: {missing}"


def test_every_documented_env_name_is_still_read():
    read = set(_env_names_read_by_code())
    documented, _ = _documented()
    # ELECTRON_MODE and the two CLI keys are read outside the scanned quoted-name pattern.
    stale = sorted(n for n in documented - read if n not in {"AURALIS_DISCOGS_TOKEN", "AURALIS_LASTFM_KEY"})
    assert stale == [], f"CONFIG.md documents variables nothing reads: {stale}"


def test_each_read_in_column_cites_a_file_that_mentions_the_variable():
    _, rows = _documented()
    cited_rows = [(name, files) for name, files in rows if files]
    assert len(cited_rows) >= 12  # the parse found the tables, not nothing

    wrong = {}
    for name, files in cited_rows:
        paths = []
        for f in files:
            candidate = next((p for p in (BACKEND / f, ROOT / f) if p.is_file()), None)
            assert candidate is not None, f"{name}: cited file {f} does not exist"
            paths.append(candidate)
        if not any(name in p.read_text() for p in paths):
            wrong[name] = files
    assert wrong == {}, f"'Read in' cites files that never mention the variable: {wrong}"
