# Comprehensive audit · 30 December 2026

The engineering reviews identified **33 findings**, including **8 high severity**. No critical engineering defect was confirmed in the paths reviewed. The security pass verified existing defensive controls only. It did not evaluate OWASP vulnerabilities.

Revision `c3bc74239` on `fix/ci-6923-contracts`. Two batches of four reviews ran with one reviewer per area and dimensions checked sequentially within each review. The suite used current source and 6,642 issue titles through #6922. Test selections overlap across reports, so their totals should not be added.

| Report | Scope | Critical | High | Medium | Low |
|---|---|---:|---:|---:|---:|
| [Engine](AUDIT_ENGINE_2026-12-30.md) | Reviewed | 0 | 2 | 2 | 0 |
| [Backend](AUDIT_BACKEND_2026-12-30.md) | Reviewed | 0 | 0 | 2 | 1 |
| [Frontend](AUDIT_FRONTEND_2026-12-30.md) | Reviewed | 0 | 3 | 6 | 2 |
| [Integration](AUDIT_INTEGRATION_2026-12-30.md) | Reviewed | 0 | 1 | 0 | 0 |
| [Security](AUDIT_SECURITY_2026-12-30.md) | Limited to defensive checks | — | — | — | — |
| [Concurrency](AUDIT_CONCURRENCY_2026-12-30.md) | Reviewed | 0 | 2 | 1 | 0 |
| [Deprecation](AUDIT_DEPRECATION_2026-12-30.md) | Reviewed | 0 | 0 | 0 | 1 |
| [Tech debt](AUDIT_TECH_DEBT_2026-12-30.md) | Reviewed | 0 | 0 | 0 | 10 |
| **Total** | **Engineering** | **0** | **8** | **11** | **14** |

## Recommended release priorities

1. **Verify the audio source and frequency scale.** ENG-4-01 can decode a different audio track. ENG-6-01 can count the same energy twice. Reproduce both with the generated inputs described in the engine report before changing decoder mappings or fingerprint caching.
2. **Protect playback state across operations.** Test collection playback through Next, a delayed startup queue response, a second load during a stop callback and two intensity writes completed in reverse order. See FE-04, FE-03, CON-1-01 and INT-01.
3. **Finish cleanup when work is interrupted.** Keep cancellation active through HTTP response consumption and ensure a queued processor close survives cancellation of the owning stream. See FE-08 and CON-3-01.

## Counting decisions

The playlist-size limit appears in two traces and is counted once under BE-01. The second spectrum calculation belongs with ENG-6-01. The frontend report labels a recurrence of #5888 separately from new issues.

## Triage ledger (added 2026-12-30)

Published **33 confirmed findings** as 32 new issues and one regression of [#5888](https://github.com/matiaszanolli/Auralis/issues/5888). No findings were skipped as duplicates, stale or unverifiable. The 23 bug reports and 10 maintenance issues include focused verification steps. The limited defensive review produced no findings to publish.

At publication, the reviewed tree matched master at `4bf2c229f`. The duplicate check covered 6,642 GitHub issues through #6922, 82 prior audit documents and local issue snapshots. Each new issue was read back from GitHub and checked against its expected title, body and labels. The local mirror includes the source report and finding ID. Related work is linked in 35 comments covering 38 relationships.

| # | Finding | Severity | Validation | Deduplication | Issue |
|---:|---|---|---|---|---|
| 1 | ENG-4-01 · The decoder can select another audio track than the one probed | HIGH | Confirmed | New | [#6927](https://github.com/matiaszanolli/Auralis/issues/6927) |
| 2 | ENG-6-01 · Air-band measurement assigns midrange energy to the wrong frequency bins | HIGH | Confirmed | New | [#6928](https://github.com/matiaszanolli/Auralis/issues/6928) |
| 3 | CON-3-01 · Cancellation during enhanced-stream teardown can skip processor close | HIGH | Confirmed | New | [#6929](https://github.com/matiaszanolli/Auralis/issues/6929) |
| 4 | CON-1-01 · A stop callback can replace the track while the first load is still publishing its changes | HIGH | Confirmed | New | [#6930](https://github.com/matiaszanolli/Auralis/issues/6930) |
| 5 | INT-01 · A delayed intensity save can send an older value to every player | HIGH | Confirmed | New | [#6931](https://github.com/matiaszanolli/Auralis/issues/6931) |
| 6 | FE-03 · A late startup GET can replace a live queue | HIGH | Confirmed | New | [#6932](https://github.com/matiaszanolli/Auralis/issues/6932) |
| 7 | FE-04 · Collection playback replaces the queue with one track | HIGH | Confirmed | New | [#6933](https://github.com/matiaszanolli/Auralis/issues/6933) |
| 8 | FE-08 · Response bodies outlive the request timeout and caller cancellation | HIGH | Confirmed | New | [#6934](https://github.com/matiaszanolli/Auralis/issues/6934) |
| 9 | ENG-2-01 · Cached mastering silently reuses the previous guard setting | MEDIUM | Confirmed | New | [#6935](https://github.com/matiaszanolli/Auralis/issues/6935) |
| 10 | ENG-3-01 · Finishing a track can undo a newer pause or seek | MEDIUM | Confirmed | New | [#6936](https://github.com/matiaszanolli/Auralis/issues/6936) |
| 11 | BE-02 · A second seek loses the intensity accepted on the first | MEDIUM | Confirmed | New | [#6937](https://github.com/matiaszanolli/Auralis/issues/6937) |
| 12 | BE-01 · Large playlists can grow beyond the reorder contract | MEDIUM | Confirmed | New | [#6938](https://github.com/matiaszanolli/Auralis/issues/6938) |
| 13 | CON-5-01 · A delayed play rejection can restart the next track | MEDIUM | Confirmed | New | [#6939](https://github.com/matiaszanolli/Auralis/issues/6939) |
| 14 | FE-01 · Cancelling a drag still moves a queue item | MEDIUM | Confirmed | New | [#6940](https://github.com/matiaszanolli/Auralis/issues/6940) |
| 15 | FE-02 · An edit failure can undo a newer queue broadcast | MEDIUM | Confirmed | New | [#6941](https://github.com/matiaszanolli/Auralis/issues/6941) |
| 16 | FE-05 · Album Pause starts playback again | MEDIUM | Confirmed | New | [#6942](https://github.com/matiaszanolli/Auralis/issues/6942) |
| 17 | FE-06 · Similar results outside a playlist close without playing | MEDIUM | Confirmed | Regression of [#5888](https://github.com/matiaszanolli/Auralis/issues/5888) | [#6943](https://github.com/matiaszanolli/Auralis/issues/6943) |
| 18 | FE-09 · Playlist virtualization initially mounts every track | MEDIUM | Confirmed | New | [#6944](https://github.com/matiaszanolli/Auralis/issues/6944) |
| 19 | FE-10 · A loading playlist takes focus back from other controls | MEDIUM | Confirmed | New | [#6945](https://github.com/matiaszanolli/Auralis/issues/6945) |
| 20 | BE-03 · A failed second stream can clear the first stream’s prefetch target | LOW | Confirmed | New | [#6946](https://github.com/matiaszanolli/Auralis/issues/6946) |
| 21 | DEP-01 · Artwork regression tests still read pixels through Pillow’s deprecated getdata | LOW | Confirmed | New | [#6947](https://github.com/matiaszanolli/Auralis/issues/6947) |
| 22 | FE-07 · The queue response guard disagrees with the type it claims to prove | LOW | Confirmed | New | [#6948](https://github.com/matiaszanolli/Auralis/issues/6948) |
| 23 | FE-11 · The startup queue guard test asserts before the response settles | LOW | Confirmed | New | [#6949](https://github.com/matiaszanolli/Auralis/issues/6949) |
| 24 | TD-01 · The flat shelf deferral cites a closed issue | LOW | Confirmed | New | [#6950](https://github.com/matiaszanolli/Auralis/issues/6950) |
| 25 | TD-02 · Dynamic range has a second, unused result builder | LOW | Confirmed | New | [#6951](https://github.com/matiaszanolli/Auralis/issues/6951) |
| 26 | TD-03 · MediaCard exposes two unused types | LOW | Confirmed | New | [#6952](https://github.com/matiaszanolli/Auralis/issues/6952) |
| 27 | TD-04 · Queue action signatures give conflicting reorder instructions | LOW | Confirmed | New | [#6953](https://github.com/matiaszanolli/Auralis/issues/6953) |
| 28 | TD-05 · Two virtualized track tables repeat the same calculations | LOW | Confirmed | New | [#6954](https://github.com/matiaszanolli/Auralis/issues/6954) |
| 29 | TD-06 · The WebSocket example still includes the entire queue | LOW | Confirmed | New | [#6955](https://github.com/matiaszanolli/Auralis/issues/6955) |
| 30 | TD-07 · Normal streaming unpacks the same plan across three interfaces | LOW | Confirmed | New | [#6956](https://github.com/matiaszanolli/Auralis/issues/6956) |
| 31 | TD-08 · Playlist insertion combines repositioning and insertion policy | LOW | Confirmed | New | [#6957](https://github.com/matiaszanolli/Auralis/issues/6957) |
| 32 | TD-09 · One startup function wires twenty routers | LOW | Confirmed | New | [#6958](https://github.com/matiaszanolli/Auralis/issues/6958) |
| 33 | TD-10 · The generated audit skill and repository inventory disagree with the live tree | LOW | Confirmed | New | [#6959](https://github.com/matiaszanolli/Auralis/issues/6959) |
