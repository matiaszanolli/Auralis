# v1.5.1 Release Checklist

**Release decision for 1.5.1.** The maintainer approved publication of unsigned
packages after successful platform builds, with the incomplete checks disclosed
in the release notes. Unchecked items below remain outstanding. This exception
applies only to 1.5.1.

**Linux validation, 2026-12-30.** A local build of the application at
`153e3a1cd` started under Xvfb, including the extracted AppImage. The backend
returned HTTP 200 from `/api/ready` and served the expected frontend. The local
Flatpak backend also passed those checks in the 25.08 runtime. This evidence
covers local builds, not installation of the final CI artifacts.

## Release verification, 2026-12-31 UTC

[Tag v1.5.1](https://github.com/matiaszanolli/Auralis/tree/v1.5.1) points to
`e5a4c4057`. The [release workflow](https://github.com/matiaszanolli/Auralis/actions/runs/52870774605)
built all five packages. Each downloaded draft asset matched the unsigned
`SHA256SUMS.txt` manifest.

- The extracted AppImage and Debian payload launched under Xvfb with separate
  fresh profiles. The Flatpak backend ran in the 25.08 runtime. All three
  returned ready, reported 1.5.1 and served the packaged frontend.
- The Windows installer contains x64 app and backend executables. The DMG
  contains an ARM64 app with version 1.5.1 and minimum system version 13.0.
  These were file inspections. Windows and macOS launches remain untested.
- Installed-app, upgrade, uninstall and repeated playback checks remain incomplete.

```text
440b8beabc7b17a3c23f520357bd5bf2038d9155940f19a55be5b44549dd5d88  Auralis-1.5.1.AppImage
20851e961e0472e8574eaca550d7a47ebbdc76352ee833a06d9ef33dd60443b2  auralis-desktop_1.5.1_amd64.deb
5662ff63a3da89d35a1b550bd6f64962d3eb9e8044d520c8382138e04ed1af03  Auralis-1.5.1-x86_64.flatpak
069155f9c89fb4fdd49ed5de4f145fed7473d1c43c8cf3d8bca8aae3449e2b1c  Auralis-Setup-1.5.1.exe
9442f2e4ee7908a48962d0f176b2acc8a89623e09227fb790fb224b71338df3f  Auralis-1.5.1-arm64.dmg
```

## Preparation

- [x] Canonical version advanced to `1.5.1`.
- [x] Python package, compatibility module, backend fallback, root package,
  frontend, desktop, and packaging metadata aligned.
- [x] Canonical changelog updated.
- [x] Release notes written.
- [x] Working-state audit linked from the documentation hub.
- [x] Version consistency regression added.
- [x] Cross-platform packaging workflow requires Linux AppImage, Flatpak, and `.deb`, Windows
  x64, and macOS Apple Silicon artifacts.
- [x] Documentation path-reference audit and whitespace validation pass.
- [ ] Release commit reviewed and merged.

## Working-state blockers

The [application startup](../prd/application-startup.md) and
[library and playback recovery](../prd/library-playback-recovery.md) PRDs link the current
component evidence and define how to verify the complete workflows. Check each gate when its
release validation passes.

- [x] **REC-01, source launch:** one launcher, `launch-auralis-web.py`, owns the backend and Vite,
  installs nothing at runtime, propagates one port, and stops only its own process groups.
  *Fixed in `9315886dc` and closed issues #4805, #5373, #5447, and #6157 (Electron no longer kills
  by port). `pnpm run dev` delegates to the launcher via `dev.js`. The cases in
  `tests/integration/test_application_startup.py` cover one backend owner, a ready URL printed only
  after `/api/ready` succeeds, backend and launcher exit reaping every child, failed
  initialization, and a port collision that leaves the unrelated listener running.*
- [x] **REC-01, packaged Electron:** the packaged app owns its backend (`desktop/main.js`: launch ID
  checked against `/api/ready`, build-time backend digest #6527, backend exits with its parent
  #6720) and shuts it down without orphans from the installed artifacts using each package's
  default renderer sandbox.
  - [x] **Linux x64 `.deb` startup and shutdown** (2026-11-25, locally built from `ba74625ee`).
    Installed version 1.5.1 with APT and launched as a regular user with a fresh profile in an
    Ubuntu 24.04.4 container under Xvfb. The container allowed unprivileged user namespaces.
    Electron used its default configuration, and the renderer's own seccomp filter was active.
    The window opened after `/api/ready` returned HTTP 200 with the launch ID of Electron's sole
    backend child. A fresh library database existed and `/api/version` reported 1.5.1. Closing the
    window completed backend shutdown. In a separate run, killing the Electron parent also
    stopped its backend. Both runs left no live children or listener on port 8765.
    Package SHA-256: `c62e0b38db8a3f20c13356fb708c488cc8e36f95709cd22470baf7fca6594b27`.
  - [x] **Linux x64 AppImage startup and shutdown** (2026-11-25, locally built from `ba74625ee`).
    Launched the version 1.5.1 AppImage through its FUSE runtime as a regular user with a fresh
    profile in an offline Ubuntu 24.04.4 VM under Xvfb. Chromium's renderer seccomp filter was
    active with Electron's default configuration. The window opened after `/api/ready` returned
    HTTP 200 with the launch ID of Electron's sole backend child. A fresh library database
    existed and `/api/version` reported 1.5.1. Closing the window and killing Electron in a
    separate run each left no live children, listener on port 8765, or FUSE mount.
    Package SHA-256: `44624c1dc9009e33ec1c710aeb7252d3fe750d0ae8afe20020124be8bb1b3f9d`.
  - [x] **Linux x64 Flatpak startup and shutdown** (2026-11-25, locally built from `6f58e22f5`).
    Installed the version 1.5.1 bundle with the Freedesktop 25.08 runtime in an offline Ubuntu
    24.04.4 VM. The bundled PyInstaller backend extracted into the Flatpak app cache, which
    allowed it to load shared libraries on a system with `noexec` on its runtime directory and
    `/tmp`. The app opened under Xvfb with Zypak's nested renderer sandbox and seccomp active.
    From a fresh profile, `/api/ready` returned HTTP 200 with the launch ID of Electron's sole
    backend child, a fresh library database existed, and `/api/version` returned 1.5.1. Window
    close and abrupt Electron exit each left no live app processes, Flatpak instance, or
    listener on port 8765.
    Package SHA-256: `78915eab5a0249aef04484bb8d6bd8a886dfd86069ad36c362db21cd5ffe43f7`.
  - [x] **Windows x64 installer startup and shutdown** (2026-11-25, built from `5321465ff`).
    The [Windows build](https://github.com/matiaszanolli/Auralis/actions/runs/45664320586)
    produced the 1.5.1 NSIS installer. A standard user installed and launched it in an
    offline Windows Server 2025 Standard Evaluation VM with Desktop Experience (build 26100).
    The renderer had a restricted, lower-integrity Windows token. The window opened after
    `/api/ready` returned HTTP 200 and a launch ID from Electron's sole backend process
    tree. A fresh library database existed and `/api/version` returned 1.5.1. Window close and
    abrupt Electron exit both left no live app processes or listener on port 8765.
    Upgrading the published 1.2.0-beta.2 installer in place preserved a test profile marker.
    The upgraded app also launched and shut down. Uninstall removed the registration and
    installed executables.
    Package SHA-256: `70bab48fe91a3675f9f844f7c5012790e3662d4ee5bf0ca6dcf21de6adeb7dd0`.
  - [x] **macOS Apple Silicon DMG startup and shutdown** (2026-11-25, built from `5321465ff`).
    Mounted the [build artifact](https://github.com/matiaszanolli/Auralis/actions/runs/45664320586)
    read-only and copied the app to a temporary Applications directory on macOS 15.8.2 (24H232).
    The [native smoke](https://github.com/matiaszanolli/Auralis/actions/runs/45704364045)
    verified an arm64 app and backend and launched the app through Launch Services with
    fresh profiles. A visible window followed HTTP 200 from `/api/ready` with a launch ID,
    and the port listener belonged to Electron's sole backend process tree.
    `/api/version` reported 1.5.1, a fresh library database existed, and the renderer
    was under the macOS Seatbelt sandbox. Normal Quit completed backend shutdown.
    Quit and abrupt Electron exit each left no live app processes or listener on port 8765.
    The executable had a linker ad hoc signature. Gatekeeper rejected the bundle, which lacks
    a Developer ID signature and notarization.
    Package SHA-256: `30f28448d4ad82a564420c26cdf0e693609a4b125eee316b3a7eda98ccd96d88`.
- [x] **REC-02:** fresh and migrated databases both persist and reload fingerprints.
  *Verified 2026-11-22 (#6678). Fixed by #5530 (`fdbeba651`). Fresh schema:
  `tests/auralis/library/test_fingerprint_fresh_install_defaults_5530.py` and
  `tests/auralis/library/test_reference_cloud_v15.py`. Migrated schema: an insert and an update
  `upsert()` each reloaded through `get_by_track_id()` on a copy of a migration-built v33
  library. No committed test covers the migrated half yet.*
- [x] **REC-03:** one-dimensional and `(samples, 1)` mono fixtures play in normal and enhanced
  modes without changing sample count or producing non-finite PCM.
  *Verified 2026-11-22 (#6678). Fixed by #5550 (`e22499901`) and #6118 (`f227aeb83`).
  Arrays: `tests/auralis/dsp/test_loudness_channel_counts_5550.py`,
  `tests/auralis/core/test_hybrid_input_contract_6118.py`,
  `tests/auralis/test_audio_processing_invariants.py`. Streams: a mono file plays whole and
  finite through `play_normal` and `play_enhanced` in
  `tests/backend/test_ws_streaming_end_to_end_6001.py`.*
- [x] **REC-04 / #4426:** two rapid selections deterministically leave the second track active.
  *Verified 2026-11-22 (#6678). Fixed in `ae18b2484`.
  `auralis-web/frontend/src/hooks/player/__tests__/usePlayTrack.test.ts` resolves the older
  request last and asserts only the second track starts.*
- [x] **REC-05:** `/api/ready` reports initialized engine and database state and the launch ID
  (`tests/backend/test_health_readiness_4684.py`); the launcher and Electron wait on it.
- [x] The collected [source startup smoke](../../tests/integration/test_application_startup.py)
  exercises real backend and Vite processes with ephemeral ports and a temporary
  home/database. It verifies initialization failure, child exit, cleanup, and port collision.

Linux source smoke passed on 2026-11-19, before the supervisor landed as `9315886dc` on
2026-11-20; re-run `tests/integration/test_application_startup.py` on the release commit. An Xvfb
Electron development run loaded the Vite window and reaped the launcher's three child processes
with a test-only Chromium sandbox override. Validate the default Electron configuration and the
installed artifacts on their target systems.

## Required validation

- [x] Version consistency:

  ```bash
  python scripts/validate_release_metadata.py --expected 1.5.1
  python -m pytest tests/regression/test_release_version_consistency.py -q
  ```

- [x] Python dependency integrity in the audited environment:

  ```bash
  uv pip check
  ```

- [x] Frontend production type-check:

  ```bash
  cd auralis-web/frontend
  pnpm install --frozen-lockfile
  pnpm run type-check:prod
  ```

- [x] Frontend production build:

  ```bash
  cd auralis-web/frontend
  pnpm run build
  ```

- [x] Targeted Python library, mono, playback-selection, startup, and prior high-risk regression
  slices pass. Local runs passed 91 Python, 14 playback-selection and 76 Rust tests.
  The isolated release environment passed dependency checks with NumPy 2.4.6.
- [x] Python↔Rust boundary tests and the Rust library gate pass (`rust-audit.yml` covers advisories
  only; run `cargo test` in `vendor/auralis-dsp` and the boundary tests locally).
- [ ] The eleven-point
  [definition of “working”](../audits/AUDIT_RECOVERY_2026-07-24.md#definition-of-working)
  passes against a fresh temporary home/database.
- [ ] The fast working-state gate passes three consecutive times.
- [ ] Ten repeated end-to-end runs complete without a wrong track, orphan process, HTTP 500,
  uncaught UI exception, or PCM invariant violation.

## Artifact validation

- [ ] `git status` is clean at the release commit.
- [ ] The release commit contains no secrets, generated local databases, logs, or cache output.
- [ ] Linux x64 AppImage, Flatpak, and `.deb` install and pass the working-state smoke.
- [ ] Windows installer installs, launches, upgrades/uninstalls, and passes the smoke.
- [ ] macOS Apple Silicon DMG passes the full working-state smoke. State the Gatekeeper
  limitation until the app bundle has a Developer ID signature and notarization.
- [x] The macOS app's `Contents/Info.plist` carries `LSMinimumSystemVersion` 13.0 or higher
  (`build.mac.minimumSystemVersion`; Electron 44 dropped macOS 12), and the README, user guide,
  and release notes state the same floor.
- [x] Signing status is stated for each platform. Authenticode, Developer ID, and notarization
  are not configured (#4905), and `verifyUpdateCodeSignature`, `hardenedRuntime`, and
  `gatekeeperAssess` stay disabled in `desktop/package.json` until they are.
- [x] SHA-256 checksums are generated and verified for every published artifact. The workflow
  signs `SHA256SUMS.txt` with GPG only when `RELEASE_GPG_PRIVATE_KEY` is configured; either
  publish the key fingerprint (README, Release Verification) or state that the checksums are
  unsigned.
- [x] Version displayed by `/api/version`, Electron metadata, filenames, and release title is
  exactly `1.5.1`.
- [x] Known limitations in the final GitHub release match the tested artifacts.

## Tag and publish

For this version, apply the release decision above.

```bash
python sync_version.py 1.5.1
python scripts/validate_release_metadata.py --expected 1.5.1
python -m pytest tests/regression/test_release_version_consistency.py -q
git diff --check
git tag -a v1.5.1 -m "Release v1.5.1"
git push origin v1.5.1
```

Pushing the tag starts `.github/workflows/build-release.yml`. The workflow creates a **draft**
GitHub release only after all required platform artifacts and `SHA256SUMS.txt` are present.
Review and smoke-test the attached artifacts before publishing the draft.

## Post-release

- [x] Publish only the tested draft.
- [x] Update the README download table from v1.2.0-beta.2 to v1.5.1.
- [x] Mark the changelog entry with the actual release date.
- [x] Record checksums and platform test results.
- [x] Open the next `[Unreleased]` changelog section.
