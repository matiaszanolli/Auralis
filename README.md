# Auralis

**Play your local music library with optional, per-track mastering.**

Auralis analyzes each song on your computer and uses its loudness, dynamics,
frequency balance, and stereo image to guide playback. Switch **Auto-Mastering**
on or off while listening to compare the two versions from the same position.
Your original audio stays on disk unchanged.

[![Release](https://img.shields.io/badge/release-v1.5.1-blue.svg)](https://github.com/matiaszanolli/Auralis/releases/tag/v1.5.1)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey.svg)](#download)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)

[Download](#download) · [User guide](docs/getting-started/USER_GUIDE.md) · [Run from source](#run-from-source) · [Release notes](docs/releases/RELEASE_NOTES_1_5_1.md)

![Auralis album grid with cover art and playback controls](docs/images/screenshots/albums-grid.png)

## Download

Choose your package from the [Auralis v1.5.1 release](https://github.com/matiaszanolli/Auralis/releases/tag/v1.5.1).
The desktop packages include the renderer, Python backend, and Rust fingerprint engine.
Install FFmpeg for formats such as MP3 and AAC.

| Platform | Package | Getting started |
|---|---|---|
| Linux x86-64 | [AppImage](https://github.com/matiaszanolli/Auralis/releases/download/v1.5.1/Auralis-1.5.1.AppImage) | Run `chmod +x Auralis-1.5.1.AppImage`, then `./Auralis-1.5.1.AppImage`. |
| Linux x86-64 | [Debian package](https://github.com/matiaszanolli/Auralis/releases/download/v1.5.1/auralis-desktop_1.5.1_amd64.deb) | Run `sudo apt install ./auralis-desktop_1.5.1_amd64.deb`. |
| Linux x86-64 | [Flatpak](https://github.com/matiaszanolli/Auralis/releases/download/v1.5.1/Auralis-1.5.1-x86_64.flatpak) | Run `flatpak install --user ./Auralis-1.5.1-x86_64.flatpak`. |
| Windows x64 | [EXE](https://github.com/matiaszanolli/Auralis/releases/download/v1.5.1/Auralis-Setup-1.5.1.exe) | Open the installer. Windows may warn about an unknown publisher. |
| macOS 13+ on Apple Silicon | [DMG](https://github.com/matiaszanolli/Auralis/releases/download/v1.5.1/Auralis-1.5.1-arm64.dmg) | Drag Auralis to Applications. Gatekeeper may block launch. |

> **Unsigned release.** Windows builds lack Authenticode signing. The macOS app
> lacks Developer ID signing and notarization. The installers have not completed
> the full installed-platform test matrix or repeated playback checks.
> See the [validation record](docs/releases/RELEASE_CHECKLIST_1_5_1.md) for details.

### Verify a download

Download [`SHA256SUMS.txt`](https://github.com/matiaszanolli/Auralis/releases/download/v1.5.1/SHA256SUMS.txt) from the same release and compare the entry for your file.
On Linux, run `sha256sum -c SHA256SUMS.txt --ignore-missing` in your download folder.
On macOS, use `shasum -a 256` with the DMG filename. On Windows, use
`Get-FileHash -Algorithm SHA256` with the installer filename in PowerShell.
A matching checksum detects a damaged download. It cannot independently prove
who published the file. The checksum manifest for v1.5.1 is unsigned.

## First listen

1. Drop a music folder onto the empty library or add it in **Settings → Library**.
2. Play a track and switch on **Auto-Mastering**. Adjust the intensity in **Settings → Enhancement**.
3. Open the track menu and choose **Find Similar Tracks** to explore your own collection.

## What's new in 1.5.1

- **Playback** handles mono tracks and rapid track changes more reliably. Seeking retains
  enhancement settings, and changing tracks discards stale playback updates.
- **Queue and playlists** preserve duplicate entries and reject edits made against an
  outdated order. Play an entire collection even when only part of it is visible.
- **Analysis** measures frequency bands at the source sample rate. Tracks up to 15 minutes
  are analyzed in full. Longer tracks use a central window and two additional samples.
- **Startup** waits for the local library and engine to be ready before opening the player.

**Upgrading an existing library?** Auralis keeps a backup before a database migration.
This version uses schema 35 and fingerprint algorithm 19. Older fingerprints are
recomputed in the background, so the first scan can take longer and use more CPU.
See the [changelog](docs/releases/CHANGELOG.md) for details.

## Library and playback

- Browse songs, albums, artists, favorites, and playlists. Search, queue, shuffle,
  repeat, and schedule library rescans.
- Inspect a track's waveform and sonic character. A 25-dimensional fingerprint
  drives similarity search and a consistent mastering plan across playback chunks.
- Play WAV, FLAC, AIFF, and AU through libsndfile. MP3, M4A, AAC, OGG, WMA, and
  Opus use FFmpeg. See the [format registry](auralis/io/formats.py).
- Edit tags from the track menu. **Tag edits write to the file** even though
  playback enhancement leaves it untouched.
- Listen without an account. Playback and analysis run locally. Update checks
  and album-art downloads can use the network.

## Run from source

You need Python 3.14+, Node 24+ with pnpm, a Rust toolchain, and FFmpeg. The
[setup guide](FIRST_TIME_SETUP.md) has every step. The short version:

```bash
uv venv --python-preference only-managed && source .venv/bin/activate
uv pip install -r requirements.txt && uv pip install -e '.[dev]' maturin
(cd vendor/auralis-dsp && maturin develop --uv --release)   # the Rust fingerprint engine
pnpm --dir auralis-web/frontend install --frozen-lockfile
pnpm --dir desktop install --frozen-lockfile

pnpm run dev                               # Electron, backend on :8765, Vite on :3000
python launch-auralis-web.py --dev         # or the renderer in a browser, for development
```

The Rust module is required: without it the backend never reports ready and the launcher
stops. Electron is the supported product; the browser preview is a development tool, not a
web edition. To build installers, see the [build reference](docs/development/BUILD_QUICK_REFERENCE.md).

To master the audio track of a video file offline, run
`bash scripts/master-video-audio.sh input.mp4` (needs FFmpeg and the virtual environment above).

---

## How it works

```
Electron shell ── React renderer ──REST + WebSocket── FastAPI backend (127.0.0.1:8765)
                     │                                   │
                     │  float32 PCM over WebSocket       ├── library: SQLite via repositories
                     └── Web Audio (AudioWorklet)        ├── fingerprinting: Rust 25D engine
                                                         └── mastering: HybridProcessor,
                                                             15 s chunks rendered from a
                                                             whole-track plan
```

| Layer | Where | Read |
|-------|-------|------|
| Audio engine (DSP, analysis, library, player) | `auralis/` | [DSP engine](docs/subsystems/dsp-engine.md) · [fingerprinting](docs/subsystems/fingerprinting.md) · [library](docs/subsystems/library.md) · [player](docs/subsystems/player.md) |
| Backend (REST, WebSocket streaming, chunk cache) | `auralis-web/backend/` | [backend API](docs/subsystems/backend-api.md) · [WebSocket protocol](auralis-web/backend/WEBSOCKET_API.md) |
| Renderer (React, Redux, design system) | `auralis-web/frontend/` | [frontend](docs/subsystems/frontend.md) |
| Desktop shell | `desktop/` | [architecture overview](docs/architecture/overview.md) |
| Rust fingerprint engine (PyO3) | `vendor/auralis-dsp/` | [Rust DSP status](docs/features/RUST_DSP_STATUS.md) |

Start with the [architecture overview](docs/architecture/overview.md) and the
[data-flow traces](docs/architecture/data-flow.md). The [documentation hub](docs/README.md)
lists everything else.

---

## Contributing

Read [CONTRIBUTING.md](docs/CONTRIBUTING.md) first. In short:

- Branch from `master` with a `feature/`, `fix/`, `refactor/` or `docs/` prefix, and write commit
  messages as `type: description`.
- Follow the principles in [CLAUDE.md](CLAUDE.md): improve existing code rather than duplicating
  it, keep modules under 300 lines, go through the repositories for all database access, and
  preserve the audio invariants (sample count, dtype, copy before modify).
- Run the scoped tests for what you touched, plus the type checks:

```bash
python -m pytest -q -m "not slow" tests/auralis/dsp       # scope to a domain or a file
pnpm --dir auralis-web/frontend run test:memory           # frontend (needs the 2 GB heap)
mypy auralis/ auralis-web/backend/ --ignore-missing-imports
pnpm --dir auralis-web/frontend run type-check
```

CI judges every run against checked-in failure baselines. All three (backend, nightly slow suite,
frontend) are empty, so any failure is new. The
[test execution guide](docs/development/TEST_EXECUTION_GUIDE.md) explains the gates, and
[TESTING_GUIDELINES.md](docs/development/TESTING_GUIDELINES.md) explains how to write tests that
earn their place.

---

## Roadmap

The [roadmap](docs/MASTER_ROADMAP.md) tracks platform signing, installed-app
validation, enhanced audio export, similarity search, and album-level mastering.

---

## FAQ

**Is Auralis free?**
Yes. It is open source under AGPL-3.0 for personal, research and open-source use. Proprietary or
closed-source commercial use needs a commercial license; see
[COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md).

**Does it work offline?**
Yes. Playback, analysis and mastering run entirely on your computer. The network is used only for
update checks on installed builds and album-art downloads you request.

**Does it change my files?**
Enhancement never does; it is applied during playback only. Editing a track's metadata does write
the new tags to the file.

**Can I export the enhanced version?**
The desktop player applies enhancement during playback. File export from the player is on the [roadmap](docs/MASTER_ROADMAP.md).

**How is this different from an EQ?**
An EQ applies the curve you set. Auralis measures each track (loudness, dynamics, spectral balance,
stereo image and more) and derives a mastering plan for that specific track, covering level,
EQ correction and limiting.

**Why "Auralis"?**
"Aura" plus "audio".

---

## License

Auralis is dual-licensed:

- **Open source:** [AGPL-3.0](LICENSE). You may use, modify and distribute it. If you distribute
  a modified version, or run one as a network service, you must offer its source under the same
  license.
- **Commercial:** proprietary, embedded or closed-source commercial use needs a commercial
  license. See [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md) or contact
  contacto@matiaszanolli.com.

## Acknowledgments

- **Matchering 2.0**, where Auralis's audio processing began
- **FastAPI**, **React**, **Material UI** and **Electron**
- Everyone who has filed an issue or sent a patch

## Community

- [GitHub Issues](https://github.com/matiaszanolli/Auralis/issues): bugs and feature requests
- [GitHub Discussions](https://github.com/matiaszanolli/Auralis/discussions): questions and ideas
- Maintainer: [contacto@matiaszanolli.com](mailto:contacto@matiaszanolli.com)
