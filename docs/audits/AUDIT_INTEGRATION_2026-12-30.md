# Integration audit · 30 December 2026

## Executive summary

One new high-severity finding. There are no additional critical, medium or low findings counted here. A delayed save can roll a second player's enhancement controls back to a value the server has already replaced.

Reviewed revision `c3bc74239`. All nine flows were sampled through source traces, 300 passing scoped Python tests, 181 passing Vitest cases in 12 files and two targeted probes. The tests covered backend contracts, frontend timing mirrors, flow control, heartbeat, thumbnails, scan progress, repeat mode, default preset, socket registry, seeks and queues. This was a single-reviewer pass within the suite's worker limit. It does not certify all error, timeout, null or case-conversion paths. No real audio device, full desktop session or multi-client database load test was used. Deduplication used 6,642 GitHub issue titles through #6922 and local issue snapshots.

## Flow coverage

| Flow | Trace | Verification and limits |
|---|---|---|
| 1. Playback | useEnhancedPlayCommand.ts 169–181 sends track_id with preset and intensity only for enhanced play. playback_commands.py forwards force to system_streams.py 56–64. useStreamChunkHandler.ts 67–113 queues early PCM and signals pressure. flowDrainWatch.ts 38–44 sends ready independently of incoming frames. Timing mirrors and gate tests passed. | No mismatch confirmed on this path. Real device underruns and sample-perfect output were not measured. |
| 2. Library browsing | useInfiniteAlbums.ts 51–62 and 104–122 sends offset, limit and server sort with a request signal. albums.py 90–118 forwards the same parameters to search or get_all. paginated returns has_more, transformed to hasMore. | Album and artist key checks passed. No live database paging under edits. |
| 3. Enhancement | useEnhancementCommands.ts 192–214 rejects nonfinite values and clamps intensity to 0–1. enhancement_controls.py 162–180 updates runtime and seek settings before persistence. The local stale-response guard does not order socket updates. | INT-01 reproduced. |
| 4. Library scan | library_scan.py 102–140 validates off-loop, registers progress, rejects a concurrent scan with 409. services/scan_events.py 96–125 supplies files_failed, failures and directory_errors to useScanProgress.ts 139–160. A cancelled manual scan emits a terminal error. | Callback, fraction and scan-persist-query tests passed. UI defaults for absent arrays checked. |
| 5. Socket lifecycle | ws_handlers/connection.py 57–107 schedules ping and stale deadlines. socketFrameParser.ts 79–108 pairs PCM with metadata and 153–161 answers ping with pong. | Heartbeat, registry and typed frame tests passed. No network fault injection or access-control probing. |
| 6. Similarity | useSimilarTracks.ts 159–223 sends limit 1–100, use_graph and include_details. similarity_query.py 23–25 and 61–109 chooses graph or live lookup. The hook maps track_id, similarity_score and nullable details. | Key and explanation contracts passed. A changed limit during a cache hit is unverified. |
| 7. Artwork | AlbumCard.tsx 74 requests 256 pixels. artworkService.ts 31–36 rounds a size and appends a revision. routers/artwork.py 76–85 and 139–175 accepts size, falls back to the original and revalidates the served file with ETag and 304. | Thumbnail tests passed. No browser cache eviction simulation. |
| 8. Seek | useEnhancedSeek.ts 117–121 sends seconds and track_id. seek_command.py 33–45 checks ID and time. chunk_boundaries.py 130–154 clamps the target. stream_seek.py 134–148 reports effective time, stream_enhanced_chunks.py 131 rounds the trim to samples and useEnhancedStreamStart.ts 87 consumes the acknowledgement. | Seek tests passed. Repeated seek settings are covered in the backend report. |
| 9. Queue and playlist | useQueueSubscription.ts 46–85 consumes queue_changed separately from player_state. useAppDragDrop.ts 151–164 sends the entire playlist as expected_track_ids. playlists_models.py 51 requires TrackIdList. playlist_ordering_mixin.py 162 compares it with the stored order. | Confirmed 50,000 IDs accepted, 50,001 rejected by the reorder model while a single additional ID is valid for add. Counted in the backend report only. |

## Findings

### INT-01 — A delayed intensity save can send an older value to every player

- **Severity** HIGH
- **Status** NEW
- **Flow** 3, audio enhancement. Also affects playback and subsequent seeks.
- **Boundary** Backend REST completion → WebSocket broadcast → frontend player
- **Location** `auralis-web/backend/routers/enhancement_controls.py:161–180` → `auralis-web/frontend/src/hooks/enhancement/useEnhancementStatusSync.ts:84–96` → `auralis-web/frontend/src/hooks/enhancement/useEnhancementControl.ts:143–152`
- **Description** The handler stores the new intensity in shared settings, awaits a database write in a worker, then broadcasts its local intensity. A second request can complete in that interval. Each message contains a valid value but delivery order can contradict the live server.
- **Evidence** In an isolated asyncio probe, the real intensity handler ran with a recording connection manager and a controllable persistence await. Starting at 0.5, pause the 0.2 save, complete 0.8, then release 0.2. The runtime dictionary ended at 0.8 and the recorded broadcasts were 0.8 then 0.2. This demonstrates the scheduling case independently of SQLite timing. The database’s final value was not tested.
- **Impact** The subscriber applies every frame to state. Even when local command suppression prevents a restart, it does not protect that write. Another enabled client can reissue enhanced playback with the old intensity. The effect lasts until a fresh update or resync.
- **Siblings** The toggle handler at lines 64–82 also emits a captured field after an await. Preset choice currently has only one valid value.
- **Related** The local response check in #4339 and external reissue handling in #5864 and echo suppression in #6572 cover different parts of this sequence.
- **Suggested fix** Order setting writes and publication through one shared coordinator. Publish a consistent snapshot with a monotonic revision and ignore older revisions in the subscriber. Add a two-request test with a blocked first save and verify runtime, persisted value and second-client state agree.

## Relationships and fix order

1. Reproduce INT-01 with a delayed first save, then make publication order match the committed setting. Include an observing client as well as the one issuing commands.
2. Test a seek after that change. The backend report covers a separate loss of seek parameters.
3. Keep the playlist size case with the backend finding. The add path in `auralis/library/repositories/playlist_membership_mixin.py:105–161` appends without a total-size check. A compact order revision would avoid transmitting every track ID.

## Verification record

- Pytest ran 288 tests from `tests/backend/test_{*contract*,frontend_stream_mirror*,flow_gate*,heartbeat*,artwork_thumbnails,scan_progress*,repeat_mode*,default_preset*,ws_type_registry*,seek_stream*,queue*}.py` and 12 from `tests/integration/test_library_scan_persist_query.py`, excluding slow tests.
- Vitest filters were `useEnhancedSeek useEnhancementControl useScanProgress useInfiniteAlbums SimilarTracksModal useSimilarTracks useQueueSubscription flowDrainWatch artworkService`. These include the single-request echo timing case. They do not establish cross-request ordering.

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| INT-01 | HIGH | Confirmed | New | [#6931](https://github.com/matiaszanolli/Auralis/issues/6931) |
