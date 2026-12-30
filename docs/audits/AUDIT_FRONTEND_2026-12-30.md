# Frontend audit · 2026-12-30

## Executive summary

Reviewed commit `c3bc74239`. Eleven findings include ten new issues and one recurrence in a sibling view. The most consequential affect playback order and the lifetime of HTTP requests.

| Critical | High | Medium | Low |
|---:|---:|---:|---:|
| 0 | 3 | 6 | 2 |

A multi-track Play All command can leave the user with only one song. A delayed startup response can replace a queue already received over WebSocket. An HTTP request can stay pending after its deadline if headers arrive before the body.

## Coverage and checks

All nine dimensions were reviewed inline with selected call paths traced through components, Redux, hooks, types and HTTP transport. Paths below are relative to `auralis-web/frontend/src/` or the named component directory. This is a targeted source review with controlled probes, not a full browser interaction or live-server test.

- Compared findings with 6,642 GitHub issues through #6922 and inspected relevant local issue snapshots. The original #6396 remount fix remains present. FE-03 concerns competing writes during one mount.
- 151 tests across 15 scoped Vitest files passed, covering queue loading and mutation, HTTP helpers, similar tracks, playback, queue rows and design guards. The tracked failure baseline is empty. The weak-test checker passed.
- Design system — no new finding in sampled tokens, spacing, raw component color literals or import paths. The spacing, token derivation, unread-token and relative import checks passed.
- The largest tracked non-test TypeScript or TSX file in the size scan was CozyLibraryView.tsx at 299 lines. Checked region reset keys, virtualized list handling, queue events and selector reads. Measured response handling using in-memory responses with no outbound requests.
- Scope excludes backend behavior, security discovery, production profiling, a full screen-reader pass and exhaustive component coverage.

## Findings

## High severity

### FE-03 · A late startup GET can replace a live queue

- **Severity** HIGH
- **Dimension** Hook correctness
- **Location** `auralis-web/frontend/src/hooks/player/useQueueFetch.ts:44-67,74-95,102-108`, `App.tsx:38-44`
- **Status** NEW
- **Description** The startup effect captures the initial queue and playing ID. It checks those old values after awaiting the request. Its dependencies are stable get and dispatch, so an intervening store update never refreshes the capture.
- **Evidence** Start from an empty queue, delay the GET returning [A,B], and deliver a queue_changed frame containing [C,D]. The effect still sees the original empty array. Its active flag is true, so it dispatches [A,B] and reconciles the old index using the initial playing ID. `hooks/api/useRestAPI.ts:203-213` keeps get stable. The subscription and GET run together in the app.
- **Impact** The displayed queue and the local navigation source can diverge from playback until another queue event. The initial seed can also reset shuffle and repeat.
- **Siblings** `playerStateSnapshot.ts:118-131` reconciles against the live store. The Strict Mode cleanup protects a disposed effect only.
- **Suggested fix** Compare a store change counter before and after the GET, including transitions to empty, and read the playing ID at commit time. Test a delayed GET after a replacement and after a clear.

### FE-04 · Collection playback replaces the queue with one track

- **Severity** HIGH
- **Dimension** Component quality
- **Location** `auralis-web/frontend/src/components/library/Details/ArtistDetailView.tsx:42-53`, `AlbumDetailView.tsx:72-76`, `PlaylistDetailView.tsx:61-65`, `hooks/player/usePlayTrack.ts:54-67`
- **Status** NEW
- **Description** Artist Play All, Play Album and playlist Play each call a single-track command. Artist Shuffle selects one random track.
- **Evidence** With tracks A, B and C, Play All calls `playTrack(artist.tracks[0])`. The POST contains `track_ids: [track.id]`. The navigation hook at `contexts/usePlaybackNavigation.ts:48-70` reads the resulting queue, so it cannot advance to B. Shuffle has the same one-item payload.
- **Impact** A collection action discards the prior queue and leaves no second song. This is distinct from the former empty artist list (#6009) and Redux-only edit (#5612).
- **Siblings** The sidebar path at `components/playlist/usePlaylistContextActions.ts:45-64` already calls `setQueue(tracks, 0)` before starting the first track.
- **Suggested fix** Share a collection command that queues the complete intended order and starts the first item once. Test Play All, Shuffle and Next with three distinct tracks.

### FE-08 · Response bodies outlive the request timeout and caller cancellation

- **Severity** HIGH
- **Dimension** API client
- **Location** `auralis-web/frontend/src/utils/apiRequest.ts:64-103,133-154,187-205`, `hooks/api/useRestAPI.ts:141-180`
- **Status** NEW
- **Description** With a positive timeout, fetchWithTimeout disconnects the caller signal and clears its timer as soon as headers arrive. Body consumption follows later. The outer abort check runs only on an exception.
- **Evidence** Loaded apiRequest through Vite and stubbed fetch with a native Response backed by a controllable ReadableStream. With timeoutMs set to 10, both a timeout-only request and a request aborted by its caller after headers were still pending after 45 ms. The transport signal was live in both cases. Supplying valid JSON then fulfilled both promises.
- **Impact** A stalled body can hold a loading state indefinitely. A cancelled read can return usable stale data. The failure normalization addressed by #6450 does not run when parsing succeeds.
- **Siblings** Both HTTP entry points share this helper. Their success and error body reads occur after its cleanup.
- **Suggested fix** Keep timeout and cancellation connected until body consumption completes. Recheck cancellation before returning data. Cover delayed success and error bodies separately.

## Medium severity

### FE-01 · Cancelling a drag still moves a queue item

- **Severity** MEDIUM
- **Dimension** Component quality
- **Location** `auralis-web/frontend/src/components/player/QueuePanel/QueuePanelExpanded.tsx:106-118,165-167,204-205`, `components/player/QueuePanel/QueueTrackItem.tsx:100-104`
- **Status** NEW
- **Description** Hovering a different row sets the destination. Native dragend fires on both drop and cancellation. The handler has no drop result and commits the last hovered destination in either case.
- **Evidence** Drag row 0 over row 2 and press Escape. The ref still contains 2. The end handler calls `handleReorderTrack(0, 2)`. Only the auto-scroll cleanup runs on drop or leave. The reorder path in `hooks/player/useQueueEditMutations.ts:94-105` updates Redux and sends the move if the revision check succeeds.
- **Impact** Cancelling or releasing outside the panel can persist an unintended queue order.
- **Siblings** The library drag context uses a separate drag controller. The queue keyboard path does not use the hover ref.
- **Suggested fix** Commit on a valid row drop only. Use dragend for cleanup. Cover Escape, outside release and one successful move.

### FE-02 · An edit failure can undo a newer queue broadcast

- **Severity** MEDIUM
- **Dimension** Redux state
- **Location** `auralis-web/frontend/src/hooks/player/useQueueEditMutations.ts:28-42,69-80`, `hooks/player/queueMutationRunner.ts:38-50`, `hooks/player/queueMutationGuards.ts:76-89`
- **Status** NEW
- **Description** An edit captures the entire tracks array and index. Only another mutation on the same hook instance advances the generation that invalidates this capture.
- **Evidence** Start removing A from [A,B]. While the revision GET is pending, a queue_changed frame dispatches [A,B,C] through `useQueueSubscription.ts:50-75`. The GET returns [A,B,C] and fails the expected-length check. No DELETE is sent. The newest-generation check still passes, so restore writes [A,B] back over the broadcast.
- **Impact** C disappears locally. This path makes no server edit that would cause another correction. A later player_state contains no tracks.
- **Siblings** The same captured rollback is shared by move and permutation edits. Other instances, including `components/playlist/usePlaylistContextActions.ts:30`, have separate refs.
- **Suggested fix** Track the authoritative queue version in Redux. Restore only if the failed optimistic write is still current. On revision mismatch, reconcile the current server snapshot. Test a broadcast between the optimistic dispatch and failed preflight.

### FE-05 · Album Pause starts playback again

- **Severity** MEDIUM
- **Dimension** Component quality
- **Location** `auralis-web/frontend/src/components/library/Details/AlbumHeaderActions.tsx:89-94`, `AlbumActionButtons.tsx:41-49`, `AlbumDetailView.tsx:72-76,176-181`
- **Status** NEW
- **Description** When the first album track plays, the control displays Pause but keeps the same start handler.
- **Evidence** `isPlaying && currentTrackId === album.tracks?.[0]?.id` selects the pause icon and label. The click still invokes handlePlayAlbum, which posts a queue and starts the first song. It never invokes the pause command.
- **Impact** Pressing Pause can replace a longer queue and restart the track instead of pausing.
- **Siblings** The session has a dedicated toggle at `contexts/PlaybackSessionContext.tsx:117-132`.
- **Suggested fix** Derive both the action and label from one playback condition. Verify a Pause click sends no queue mutation.

### FE-06 · Similar results outside a playlist close without playing

- **Severity** MEDIUM
- **Dimension** Component quality
- **Location** `auralis-web/frontend/src/components/library/Details/PlaylistDetailView.tsx:197-208`, `components/shared/SimilarTracksModal/SimilarTracksModal.tsx:96-101`
- **Status** Regression of #5888 in a sibling view
- **Description** The playlist callback resolves library-wide result IDs only against playlist members.
- **Evidence** `hooks/fingerprint/useSimilarTracks.ts:200-213` searches by track ID without playlist membership. Select an ID absent from the playlist. The local find returns undefined, the conditional play is skipped and the modal closes.
- **Impact** A discovery result often fails silently precisely when the song is new to that playlist.
- **Siblings** The original fixes remain in `AlbumDetailView.tsx:200` and `components/library/useSimilarTracksModal.ts:44-51`.
- **Suggested fix** Pass the ID directly to playTrack. Test a result outside the host playlist.

### FE-09 · Playlist virtualization initially mounts every track

- **Severity** MEDIUM
- **Dimension** Performance
- **Location** `auralis-web/frontend/src/components/library/Items/utilities/useGridVirtualizer.ts:109-115`, `components/library/Items/tables/AlbumTrackTable.tsx:115-129,144-170`
- **Status** NEW
- **Description** The scroll element begins null and is populated in a layout effect. The first render therefore uses the full list as its fallback.
- **Evidence** With 5,000 tracks, windowed is null, firstIndex is 0 and lastIndex is 4,999. The slice maps all 5,000 rows before the layout effect can switch to a window. The effect prevents a flash but still requires that first React commit.
- **Impact** Opening a long playlist does work proportional to the entire playlist before the first paint. The settled table is correctly windowed (#6405).
- **Siblings** `components/library/Views/TracksTab.tsx:77-88` has the same fallback. TrackGridView, VirtualizedAlbumGrid and EraSection also map all items when their scroll element or width is unavailable. The test at `components/library/Details/__tests__/PlaylistDetailView.test.tsx:170-205` counts rows only after settling.
- **Suggested fix** Render a bounded initial window while measuring. Record peak mounted rows across commits, including the first render, in the large-list test.

### FE-10 · A loading playlist takes focus back from other controls

- **Severity** MEDIUM
- **Dimension** Accessibility
- **Location** `auralis-web/frontend/src/components/library/Details/PlaylistDetailView.tsx:73-94,112,166`
- **Status** NEW
- **Description** Finishing a load always focuses the playlist heading, even when the user deliberately moved elsewhere.
- **Evidence** Open a slow playlist and tab to a persistent player control. On the transition from loading to ready, justSettled is true, so the condition `document.activeElement === document.body || justSettled` passes regardless of the active control.
- **Impact** Keyboard and screen reader users lose their position in another region. The error branch also mounts a heading.
- **Siblings** The focus test at `components/library/Details/__tests__/PlaylistDetailView.test.tsx:155-164` checks only initial focus.
- **Suggested fix** Transfer focus on resolution only when the outgoing loading heading owned it or focus has fallen to the body. Verify both success and error after moving focus.

## Low severity

### FE-07 · The queue response guard disagrees with the type it claims to prove

- **Severity** LOW
- **Dimension** Type safety
- **Location** `auralis-web/frontend/src/api/responseGuards.ts:121-132`, `services/queueService.ts:22-39`
- **Status** NEW
- **Description** QueueResponse requires current_index and track_count, with nullable track_count and shuffle_enabled. The guard permits both required fields to be absent and rejects either nullable field when null.
- **Evidence** A direct call returned true for `{tracks: []}` and false for `{tracks: [], current_index: 0, track_count: null, shuffle_enabled: null}`.
- **Impact** Callers can rely on missing fields. Conversely, a response allowed by the declared interface can fail startup validation and leave the queue unseeded. No claim that a live server emitted these variants.
- **Siblings** Indexed edit preflight in `hooks/player/useQueueEditMutations.ts:69-80` defines a parallel queue shape with a revision and no runtime guard.
- **Suggested fix** Establish required and nullable fields once, then validate the revision extension for indexed edits. Exercise absent, null, valid and incorrect types separately.

### FE-11 · The startup queue guard test asserts before the response settles

- **Severity** LOW
- **Dimension** Test coverage
- **Location** `auralis-web/frontend/src/hooks/player/__tests__/useQueueFetch.reconcile.6396.test.ts:54-73`
- **Status** NEW
- **Description** The test named “skips GET when WS already populated queue” preloads Redux before mount and asserts synchronously.
- **Evidence** Its mock resolves a promise. The hook calls get before checking queue length after the await. The test checks neither the call count nor post-resolution state. The two initial values it asserts were set explicitly before mount.
- **Impact** The test passes without establishing that a late GET preserves live state. It cannot detect FE-03.
- **Siblings** The cold-start test below waits for an actual asynchronous state transition.
- **Suggested fix** Decide whether the contract skips a request or ignores its answer. Assert that exact behavior and add a deferred request that resolves after a distinct queue is dispatched.

## Relationships

FE-02 and FE-03 allow older asynchronous work to replace a newer queue. FE-11 explains how a green test misses that ordering. FE-04 and FE-05 share a single-track playback command that cannot express their intended actions. FE-08 increases the time in which late work can arrive. FE-09 and FE-10 both occur during view transitions, before tests typically inspect the settled view.

## Prioritized fix order

1. Reproduce FE-03 with the deferred test in FE-11. Protect both seed and rollback writes against newer queue updates, including an explicit clear (FE-02). Align the queue guard with the wire contract (FE-07).
2. Fix collection playback and the album pause command together (FE-04 and FE-05). Check the actual queue and next track after each action.
3. Bound response consumption (FE-08) and retain cancellation through parsing. Verify success, timeout and caller abort independently.
4. Cover cancelled drag and off-playlist similarity choices (FE-01 and FE-06).
5. Bound the first render and preserve focus across playlist loading (FE-09 and FE-10).

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| FE-03 | HIGH | Confirmed | New | [#6932](https://github.com/matiaszanolli/Auralis/issues/6932) |
| FE-04 | HIGH | Confirmed | New | [#6933](https://github.com/matiaszanolli/Auralis/issues/6933) |
| FE-08 | HIGH | Confirmed | New | [#6934](https://github.com/matiaszanolli/Auralis/issues/6934) |
| FE-01 | MEDIUM | Confirmed | New | [#6940](https://github.com/matiaszanolli/Auralis/issues/6940) |
| FE-02 | MEDIUM | Confirmed | New | [#6941](https://github.com/matiaszanolli/Auralis/issues/6941) |
| FE-05 | MEDIUM | Confirmed | New | [#6942](https://github.com/matiaszanolli/Auralis/issues/6942) |
| FE-06 | MEDIUM | Confirmed | Regression of [#5888](https://github.com/matiaszanolli/Auralis/issues/5888) | [#6943](https://github.com/matiaszanolli/Auralis/issues/6943) |
| FE-09 | MEDIUM | Confirmed | New | [#6944](https://github.com/matiaszanolli/Auralis/issues/6944) |
| FE-10 | MEDIUM | Confirmed | New | [#6945](https://github.com/matiaszanolli/Auralis/issues/6945) |
| FE-07 | LOW | Confirmed | New | [#6948](https://github.com/matiaszanolli/Auralis/issues/6948) |
| FE-11 | LOW | Confirmed | New | [#6949](https://github.com/matiaszanolli/Auralis/issues/6949) |
