"""Independent data-format versions.

The product version is authored in :mod:`auralis.version`.  Database schema
and fingerprint algorithm versions are independent and must only change with
their respective formats.
"""

__db_schema_version__ = 35  # user_settings.single_key_shortcuts: the switch for WCAG 2.1.4 (#6411)

# Fingerprint algorithm version — increment this whenever the 25D extraction
# algorithm changes in a way that produces different values for the same audio.
# All existing fingerprints with a lower version will be automatically
# re-fingerprinted by background workers.
# v2 (#4136): 7-band frequency analysis now applies a Hann window before the FFT
#             (was rectangular), matching the windowed STFT spectral features and
#             removing leakage bias on transient-rich audio.
# v3 (#13 Stage 3): fingerprinting routed through the in-process Rust engine,
#             producing different values than the prior Python path.
# v4 (#4595): the batch library-scan path no longer truncates to the first 90 s
#             from the start. Both the batch and on-demand paths now share one
#             windowing implementation (body window at 50 % of duration + two
#             30 s probes at 25 %/75 %, median lufs/crest_db). Rows written by
#             the old batch path are NOT comparable to rows written by the
#             unified path — similarity distances across a mixed-vintage library
#             would be subtly wrong — so this bump exists to force recomputation.
# v5: dynamic-range variation now measures per-frame crest-factor variation
#             instead of peak/minimum-sample ratios, and maps it continuously
#             without a hard saturation threshold.
# v6 (#4533): rhythm_stability and silence_ratio now come from the librosa-parity
#             implementation ported out of the deleted fingerprint-server crate
#             (originally #4113). rhythm_stability was an energy-envelope onset
#             CV — a loudness metric, not a rhythmic one — and is now the
#             inter-beat-interval CV from a tempogram + Ellis-2007 beat tracker.
#             silence_ratio counted individual samples below an ABSOLUTE -40 dB
#             and is now the fraction of RMS frames more than 40 dB below the
#             loudest frame. Two of 25 dimensions therefore change value, so
#             v5 rows are not comparable to v6 rows and must be recomputed.
# v7 (#3690): chroma_energy now measures constant-Q chroma concentration
#             (sum of squared, per-frame-normalized chroma bins) instead of
#             a normalized RMS/loudness proxy. It previously duplicated the
#             `lufs` dimension; it is now decorrelated from loudness. v6 rows
#             are not comparable to v7 rows and must be recomputed.
# v8 (#5110): FFmpeg-routed formats (.mp3/.m4a/.aac/.ogg/.wma/.opus) now decode
#             only the analysed window instead of the whole file. The old path
#             decoded everything, resampled the whole buffer, and cropped last;
#             a bounded decode necessarily crops before resampling, matching
#             what the libsndfile and pre-loaded branches already did. Measured
#             on a real MP3 that shifts values up to ~1.1% (crest_db by
#             ~0.13 dB, others under 0.7%). A 1 s decode pre-roll removes the
#             codec-warm-up component; the residual is the resampling window
#             itself and is inherent to any bounded decode.
#             Lossless formats are bit-identical — only FFmpeg-routed rows
#             change — but the version is global, so this bump recomputes
#             everything. v7 rows are not comparable to v8 rows for
#             FFmpeg-routed sources and must be recomputed.
# v9 (#5556): the backend producers (FingerprintGenerator and
#             MasteringTargetService.extract_fingerprint_from_audio) fed the Rust
#             engine stereo as [all L, all R] (flatten(order='F')) instead of
#             interleaved L/R, so every stereo row measured the wrong signal
#             (spectral bands, tempo, stereo_width, phase_correlation). Rows
#             written by them are not comparable to v9 rows and must be
#             recomputed.
# v11 (#5742): tempo_bpm. The onset-envelope autocorrelation is now normalised
#             and octave-aware: accented 120/140/180 BPM material no longer
#             reads as half tempo, and aperiodic input reports the neutral 120
#             instead of the shortest lag (~199). Every stored tempo_bpm from
#             v10 or earlier must be recomputed.
# v12 (#6322): loudness_variation_std, dynamic_range_variation and
#             peak_consistency scored a trailing partial 1 s frame like a full
#             one, so one extra sample (or the same audio at another sample
#             rate) could double dynamic_range_variation on a track under ~90 s.
#             Only whole frames are scored now. Every stored value of those
#             three dimensions from v11 or earlier must be recomputed.
# v13:      the fingerprint analyses the WHOLE track (up to 900 s) instead of one
#             90 s window from the middle plus two 30 s LUFS/crest probes. Analysis
#             is a property of the entire track; only mastering is chunked. On
#             reference records the window changed `lufs`/`crest_db` by up to 2 dB,
#             `loudness_variation_std` by 2.4x and `bass_mid_ratio` by a sign, and
#             ranked a flat master above an excellent one on `crest_db`. The
#             median-of-probes correction (#4595) is gone for tracks it no longer
#             applies to; longer tracks still use body + probes. Every stored
#             fingerprint from v12 or earlier must be recomputed (the queue's
#             outdated-fingerprint pass does it in the background).
# v14:      the seven band shares and bass_mid_ratio were read from only the FIRST 30 s
#             of whatever the analyzer was handed (frequency_analysis.rs,
#             fingerprint_compute.rs). Under v12's 90 s mid-track window that was a
#             representative 30 s; under v13's whole-track analysis it was the intro, so
#             a track with a quiet, bass-less opening (Porcupine Tree "Dignity") read
#             bass 0.000 / mid 0.894 and every EQ target built on it was wrong. They now
#             accumulate over the whole input, frame by frame. Every v13 row's band
#             shares and bass_mid_ratio must be recomputed.
# v15 (#6341): compute_frequency_distribution dropped a trailing frame shorter than half
#             an FFT frame while the bass/mid ratio kept it, so two dimensions of one
#             fingerprint described different spans. Both now read the same frames
#             (frequency_analysis::analysis_frames, tail rule included). Only a track whose
#             length leaves a short tail changes, and by that tail's share of the energy
#             (at most ~1.5 s); the ratio's accumulators are f64 now as the bands' are.
#             Every v14 row's bass_mid_ratio must be recomputed.
# v16 (#6113, #6112): the three variation dimensions skip digitally silent seconds (the
#             silence_ratio gate, -40 dB from the loudest frame); one silent second read
#             -120 LUFS and turned loudness_variation_std 0.05 into 12.7 dB. spectral_flatness
#             is per STFT frame, level-independent and mapped from dB onto 0-1 (it was one
#             whole-track FFT with an absolute per-bin floor: the same audio read 0.08 at
#             -24 dBFS, 0.96 at -64). harmonic_ratio = 1 - flatness, so it moves with it:
#             music spans ~0.4 (distorted guitars) to ~0.8 (orchestral) instead of
#             0.7-0.9. loudness_variation_std is clamped to its schema range (0-10 dB).
#             Every v15 row must be recomputed.
# v17 (#6362, #6363, #6355): whole-track sums are f64 (an f32 running sum drifted with
#             length: 900 s of pink noise read rolloff 50% low, lufs/crest 0.1-0.2 dB
#             low, phase_correlation 0.90 for 0.88). Centroid and rolloff read the band
#             shares' frame spectrum instead of one Hann-windowed whole-track FFT that
#             described the middle of the track. lufs and crest_db are measured on the
#             channels (power-mean RMS, loudest channel's peak) instead of (L+R)/2,
#             which read an out-of-phase rip as -120 LUFS; typical stereo now reads
#             ~1 dB louder, mono and in-phase material unchanged. Every v16 row must be
#             recomputed.
# v18 (#6721): air used 48 kHz bins on the downsampled audio.
# v19 (#6928): one native-rate spectrum feeds the seven shares, bass/mid ratio,
#              centroid and rolloff. Recompute older rows and sidecars.
FINGERPRINT_ALGORITHM_VERSION = 19

# Version history
# 1.0.0 - Initial release with adaptive mastering, web UI, and desktop app
# Schema v2 - Added lyrics column to tracks table
# Schema v3 - Added database indexes for improved query performance (created_at, title, play_count, favorite)
# Schema v4 - Added track_fingerprints table for 25D audio fingerprint storage (2025-10-28)
# Schema v5 - Added similarity_graph table for K-nearest neighbors storage (2025-10-28)
# Schema v6 - Added fingerprint status tracking columns to tracks table (2025-11-24)
# Schema v7 - Added queue_state table for queue persistence across application restarts (2025-12-01)
# Schema v8 - Added queue_history table for undo/redo queue operations (2025-12-01)
# Schema v9 - Added queue_template table for saved queue configurations (2025-12-01)
# Schema v10 - Added artist artwork columns (artwork_url, artwork_source, artwork_fetched_at) (2025-12-27)
# Schema v11 - Added artist normalized_name for duplicate detection and merging (2025-12-29)
# Schema v12 - Added fingerprint_hash for integrity verification (2026-02-22)
# Schema v13 - Added bitrate column to tracks table (2026-02-22)
# Schema v14 - Added indexes on favorite, play_count, created_at, similarity_graph (2026-03-05)
# Schema v15 - Added is_reference flag on track_fingerprints for mastering reference cloud (2026-05-24)
# Schema v16 - track_playlist: UNIQUE(track_id, playlist_id) + position column to eliminate concurrent add_track races (2026-05-27)
# Schema v17 - Added reference_weight to track_fingerprints for listening-behavior-weighted reference selection (2026-08-03)
# Schema v18 - Added tracks.filepath_key, the value path lookups compare against (2026-08-13)
# Schema v19 - Backfill albums.artist_id for albums created without one by the rescan paths (2026-09-13)
# Schema v20 - Added processing_jobs: durable job records survive a backend restart (#5278) (2026-09-16)
# Schema v21 - Drop queue_state/queue_history: queue undo retired unwired (#5526)
# Schema v22 - (see migration_v021_to_v022.sql)
# Schema v23 - user_settings.default_preset normalized to 'adaptive' (#5824)
# Schema v24 - Drop playlists.mastering_profile / genres.preferred_profile (#6261)
# Schema v25 - Index track_artist/track_genre (both columns) and albums.artist_id (#6103)
# Schema v26 - Drop the unread tracks.fingerprint_* indexes and the library_stats table (#5755)
# Schema v27 - Drop the unread tracks.fingerprint_status/_computed_at/_error_message/_vector columns (#5755)
# Schema v28 - Drop the never-populated tracks.bit_depth/bitrate/peak_level/rms_level/lufs_level columns (#5755)
# Schema v29 - Add track_fingerprints.fingerprint_blob for databases created before the column existed (#5718)
# Schema v30 - Merge duplicate albums; unique (title, artist_id), and (title) for artist-less albums (#5595)
# Schema v31 - Make the next scan re-read every track's tags (see migration_v030_to_v031.sql)
# Schema v32 - tracks.filepath_key unique on upgraded databases; duplicate rows merged (#6335)
# Schema v33 - track_artist.position: a track's artists keep their tag order (#6714)
