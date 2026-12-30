/**
 * Queue slice state shape.
 *
 * Split out of queueSlice.ts (#5841); the slice re-exports every name here.
 */

import type { QueueTrack as Track } from '@/types/domain';

import type { RepeatMode } from '@/types/domain';

export type { RepeatMode };

export interface QueueState {
  tracks: Track[];
  currentIndex: number;
  isShuffled: boolean;
  repeatMode: RepeatMode;
  /** Monotonic order/selection generation, independent of wall clock and server revision. */
  orderVersion?: number;
  lastUpdated: number;
}
