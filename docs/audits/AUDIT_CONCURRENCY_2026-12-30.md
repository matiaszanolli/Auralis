# Concurrency and state integrity · 30 December 2026

## Executive summary

**Three new findings** at `c3bc74239`. Two high severity and one medium severity. No critical or low severity findings were confirmed. Reproductions established that a queued close can be cancelled, a nested track change can publish events in reverse order, and a delayed rejection can restart a newer play.

## Concurrency matrix

| Component | Mechanism | Result in reviewed paths |
|---|---|---|
| Player | Reentrant track-change and audio locks, deferred callbacks | Re-entry can supersede an unfinished load |
| Processing | Per-instance RLock, owned Rust buffers, profiling RLock | No additional race confirmed |
| Streaming | Async permits, cancellation events, processor leases, executor | Queued close can be lost on cancellation |
| Library | SQLite transactions, thread and file locks, condition variables | No additional race confirmed |
| Frontend | Redux snapshots, sequence refs, retry timer | Rejection is matched only by command name |

## Findings

## High severity

### CON-3-01 — Cancellation during enhanced-stream teardown can skip processor close

- **Severity** HIGH
- **Dimension** Backend streaming
- **Status** NEW
- **Location** `auralis-web/backend/core/stream_enhanced_lifecycle.py:139-164`, `auralis-web/backend/core/chunked_processor.py:234-237`, `auralis-web/backend/core/seekable_source.py:95-106`
- **Trigger conditions** The stream body returns while the default executor is busy. A seek, stop or disconnect cancels the stream task after it queues `close` but before a worker starts it.
- **Evidence** Ran the actual lifecycle with the controller and processor doubles from `tests/backend/test_follower_exits_when_stream_ends_6491.py`. Occupied the sole default executor worker, let the body return, verified one queued operation and the suspended coroutine at line 151, then cancelled the task. After releasing the worker and draining the executor, the processor’s close count was **zero**. The direct lifecycle harness retained one cancellation registration. A disconnect can independently pop that registration, but does not close the processor.
- **Impact** The permit is returned before the await, but a cancelled queued close cannot release the processor lease or converted WAV reference. Converted files still counted as in use cannot enter the bounded idle cache. Repetition on different converted sources can accumulate disk use. The probe verified skipped cleanup, not disk exhaustion.
- **Siblings** Both enhanced playback and seek use this lifecycle. The proactive buffer shields its close at `auralis-web/backend/core/proactive_buffer.py:116`. The separate eviction path retains close tasks in `auralis-web/backend/core/processor_close.py:30-44`.
- **Related** #6430 covers cancelled construction and #6539 covers a render already running during close. This gap occurs at submission of the close itself.
- **Suggested fix** Retain and shield a close task, with unconditional ownership-checked registry cleanup in a nested finally block. Arrange for the remaining drain and cache cleanup to finish if the parent is cancelled. Test cancellation with all default workers occupied.

### CON-1-01 — A stop callback can replace the track while the first load is still publishing its changes

- **Severity** HIGH
- **Dimension** Player thread safety
- **Status** NEW
- **Location** `auralis/player/track_change.py:35-41`, `auralis/player/player_file_loading_mixin.py:52-87`, `auralis/player/playback_notifier.py:65-78`, `auralis/player/integration_manager.py:189-218`
- **Trigger conditions** While playing C, start loading A. An integration callback handling the resulting stop event synchronously loads B.
- **Evidence** The decorator holds the player’s reentrant track-change lock across the method. The notification scope exits after the audio swap but before the fingerprint request. The callback can acquire the same lock on the same thread. With three generated silent WAV files, a real player and a recording spy in place of fingerprint scheduling, the stop callback and both load callbacks observed the track-change lock held. The player ended on B, but emitted `file_loaded(B)` followed by `file_loaded(A)`. The scheduled fingerprint order was C, B, A.
- **Impact** Subscribers see a stale final file. When auto-mastering is active, the stale request also gets the newest fingerprint generation. A callback waiting on another thread that needs this lock could block indefinitely. The reproduction verified event and request ordering, not a deadlock or an audible render. No built-in backend callback was established to issue a nested load.
- **Siblings** The library load wraps only the decode in a notification scope, then schedules the captured file at `auralis/player/player_file_loading_mixin.py:155-166`. Gapless navigation similarly flushes its pending seek at `auralis/player/player_queue_navigation_mixin.py:120-144` before scheduling.
- **Related** #6531 serializes different threads. #3781 keeps these callbacks outside the audio lock. Both protections still operate, but neither prevents re-entry through the outer lock.
- **Suggested fix** Collect notifications for the outermost track transaction, finish state and fingerprint publication, then dispatch outside the track lock. Preserve event order when callbacks enqueue new loads and discard stale generation-specific messages. Test nested loading with the three-file sequence.

## Medium severity

### CON-5-01 — A delayed play rejection can restart the next track

- **Severity** MEDIUM
- **Dimension** Frontend state
- **Status** NEW
- **Location** `auralis-web/frontend/src/hooks/enhancement/usePlayRejectionRetry.ts:58-94`, `auralis-web/frontend/src/hooks/enhancement/useEnhancedPlayCommand.ts:125-183`, `auralis-web/backend/routers/system.py:127-138`
- **Trigger conditions** A play for track 1 is rejected near the end of a rate-limit window. The user requests track 2 using the same command before the first rejection arrives. The second play succeeds and reaches streaming before the retry deadline.
- **Evidence** The error identifies only the command, and the hook replaces the pending request on each play. It attributes the error to track 2 and schedules a retry with that track’s ID. The timer skips only idle sessions or different track IDs. In a Node harness running the hook body with stubbed React refs, subscriptions and timers, a rejection delivered before the second play yielded requests [1, 2]. Delivering the same error after the second request and advancing the timer with state set to `streaming` yielded **[1, 2, 2]**.
- **Impact** A successful replacement play can lose its buffered audio and restart. A non-retryable error for a previous request can also be assigned to the newer one. The probe exercised the client decision, without real network traffic.
- **Siblings** The same pending slot handles normal and enhanced play. Different command types are already distinguished. The backend error serializer at `auralis-web/backend/websocket/message_validation.py:152-177` has no per-request identity.
- **Related** #6582 added recovery for rejected play commands. Its pending retry is cancelled correctly when the rejection precedes the new request.
- **Suggested fix** Echo a play request ID in errors and acknowledgements. Clear the matching pending retry on successful stream start, and test both arrival orders with a fake clock.

## Relationships

The two playback findings share a timing problem. Work started for an earlier request can publish after a new request has taken over. The stream cleanup issue is independent. Repeated stream replacement creates more opportunities for cancellation during cleanup.

## Prioritized fix order

1. Guarantee processor cleanup during cancellation to prevent accumulated conversion holds.
2. Complete track transitions before dispatching callbacks to prevent stale track events.
3. Correlate play rejections and acknowledgements with individual requests to avoid restarts.

## Coverage and limitations

All five dimensions were examined inline. These were targeted traces and controlled interleavings, without production traffic, extended load testing or a full browser session.

1. **Player** — Reviewed command serialization, audio swaps, playback notification scopes, queue advancement, prebuffer and fingerprint generation. Open #6375 and the engine audit’s end-of-queue race were excluded.
2. **Audio processing** — Verified per-processor RLock protection of full offline renders and the adaptive processing call. The backend copies fixed targets on lease preparation. A direct library caller can pass a mutable dictionary and get that same object from the processing-info API, but no active concurrent mutator was established. Profiling samples and lifetime counters share a lock, and Rust copies samples into a Vec before detaching from Python. Sequential chunks use separate decoded arrays and copied overlap tails.
3. **Backend** — Traced shared enhanced and seek lifecycle, processor acquisition, source lifetime, buffer drain, job cancellation, queue generations and executor scheduling. The suite’s separate prefetch ownership finding is excluded.
4. **Library and database** — Inspected SQLite connections, scanner slot and path reservation, process and thread migration locks, playlist transactions, claim/retry handling, resource callbacks and analysis admission. All three engine configurations use the shared SQLite wait settings. Resource monitor callbacks run after lock release. The analysis gate removes cancelled waiters and releases its budget on exit. Shared scan progress already has issue #5878.
5. **Frontend** — Reviewed per-family sequence watermarks, instance resets, queue subscriptions, snapshot ownership and play retries. Startup queue ordering, rollback and enhancement broadcasts are covered separately in the suite.

Deduplication used all 6,642 GitHub issue titles and states, with maximum #6922 verified against the latest issue query, plus relevant local issue snapshots. The initial audit excluded prior reports.

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| CON-3-01 | HIGH | Confirmed | New | [#6929](https://github.com/matiaszanolli/Auralis/issues/6929) |
| CON-1-01 | HIGH | Confirmed | New | [#6930](https://github.com/matiaszanolli/Auralis/issues/6930) |
| CON-5-01 | MEDIUM | Confirmed | New | [#6939](https://github.com/matiaszanolli/Auralis/issues/6939) |
