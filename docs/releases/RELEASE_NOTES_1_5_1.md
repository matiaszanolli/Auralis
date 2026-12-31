# Auralis v1.5.1

Auralis is a desktop music player with optional real-time mastering. Drop a folder
onto the empty library, play a song, then toggle Auto-Mastering to compare it
with the original at the same playback position.

## Highlights

- **Playback and seeking.** Rapid selections keep the most recent track active.
  Mono audio plays in both original and enhanced modes. Seeking keeps the selected
  enhancement settings, and switching tracks discards stale stream updates.
- **Mastering.** Auralis derives one plan per track and renders it in chunks.
  The adaptive preset adjusts level, EQ and limiting. Set the intensity in
  **Settings → Enhancement**.
- **Analysis.** The Rust engine measures spectral bands at the source sample rate.
  It analyzes tracks up to 15 minutes in full and samples longer tracks in three
  windows. Fingerprints are stored locally and power **Find Similar Tracks**.
- **Library and queue.** Play a complete album or playlist while the view loads
  incrementally. Queue edits preserve duplicates and check the current order
  before applying moves. Albums use the ALBUMARTIST tag.
- **Desktop startup.** The app waits for an initialized library and audio engine.
  The packaged launcher checks the backend launch ID before connecting.

## Upgrading

Back up your library before upgrading. Database migrations keep a pre-migration
backup. This release uses database schema 35 and fingerprint algorithm 19.
Older fingerprints are recomputed in the background. The next scan can take
longer and use more CPU, particularly for a large collection.

The queue replacement API now requires `track_ids`. Requests containing only
`tracks` return HTTP 422. Queue responses still use `tracks` for full objects.

## Downloads and limitations

[Release assets](https://github.com/matiaszanolli/Auralis/releases/tag/v1.5.1)
include Linux x86-64 AppImage, Debian and Flatpak packages, a Windows x64
installer and a macOS Apple Silicon disk image. macOS 13 Ventura or later is
required. Install FFmpeg for compressed formats such as MP3 and AAC.

**These packages are unsigned.** Windows Authenticode and macOS Developer ID
signing and notarization are unavailable. Windows may warn about an unknown
publisher and Gatekeeper may block launch. The checksum file can detect a
damaged download but cannot independently establish publisher identity.
`SHA256SUMS.txt` is unsigned. All five downloads matched their SHA-256 entries.

The extracted Linux AppImage and Debian app launched under Xvfb. All three
Linux packages, including the Flatpak backend in its runtime, reported version
1.5.1, passed readiness checks and served the bundled frontend.

Testing of installed apps, upgrades, uninstalls and repeated playback remains
incomplete. The Windows and macOS packages have not been run on their target
platforms for this release. Use the release page for
manual downloads. Automatic update manifests are not included.

See the [README](../../README.md), [changelog](CHANGELOG.md),
[validation record](RELEASE_CHECKLIST_1_5_1.md) and
[setup guide](../../FIRST_TIME_SETUP.md).
