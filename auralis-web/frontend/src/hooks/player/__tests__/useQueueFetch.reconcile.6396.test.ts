/**
 * useQueueFetch index reconciliation regression tests (#6396)
 *
 * The engine's `current_index` can lag client navigation (the pointer only
 * moves on the next play command). On cold start it must be reconciled
 * against the playing track before being written to Redux. If the WS
 * subscription already populated the queue, the GET must be skipped entirely.
 */

import { ReactNode, createElement } from 'react';
import { describe, it, expect, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import { useQueueFetch } from '../useQueueFetch';
import queueReducer, {
  selectCurrentIndex,
  selectQueueTracks,
  setCurrentIndex,
  setQueue,
  clearQueue,
} from '@/store/slices/queueSlice';
import playerReducer, { setCurrentTrack } from '@/store/slices/playerSlice';
import * as useRestAPIModule from '@/hooks/api/useRestAPI';

const createStore = () =>
  configureStore({ reducer: { queue: queueReducer, player: playerReducer } });
const wrapperFor = (store: ReturnType<typeof createStore>) =>
  ({ children }: { children: ReactNode }) => createElement(Provider, { store, children });

const mockRestAPI = (get: ReturnType<typeof vi.fn>) => {
  vi.spyOn(useRestAPIModule, 'useRestAPI').mockReturnValue({
    get,
    post: vi.fn().mockResolvedValue({}),
    put: vi.fn().mockResolvedValue({}),
    delete: vi.fn().mockResolvedValue({}),
    patch: vi.fn().mockResolvedValue({}),
    clearError: vi.fn(),
    isLoading: false,
    error: null,
  } as any);
};

describe('useQueueFetch index reconciliation (#6396)', () => {
  const queueTracks = [
    { id: 1, title: 'A', artist: 'X', album: 'Al', duration: 180 },
    { id: 2, title: 'B', artist: 'Y', album: 'Al', duration: 180 },
    { id: 3, title: 'C', artist: 'Z', album: 'Al', duration: 180 },
  ];

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('skips GET when WS already populated queue; index stays', () => {
    const get = vi.fn();
    mockRestAPI(get);
    const store = createStore();
    store.dispatch(setQueue(queueTracks));
    store.dispatch(setCurrentIndex(2)); // playing C at index 2

    renderHook(() => useQueueFetch(), { wrapper: wrapperFor(store) });

    expect(get).not.toHaveBeenCalled();
    expect(selectCurrentIndex(store.getState())).toBe(2);
    expect(selectQueueTracks(store.getState())).toHaveLength(3);
  });

  it.each(['replace', 'clear', 'playing'])('checks live state after a delayed response during %s', async change => {
    let resolve!: (value: unknown) => void;
    const pending = new Promise(done => { resolve = done; });
    const get = vi.fn(() => pending);
    mockRestAPI(get);
    const store = createStore();
    renderHook(() => useQueueFetch(), { wrapper: wrapperFor(store) });
    await act(async () => {
      if (change === 'replace') {
        store.dispatch(setQueue(queueTracks.slice(1)));
        store.dispatch(setCurrentIndex(1));
      } else if (change === 'clear') {
        store.dispatch(clearQueue());
      } else {
        store.dispatch(setCurrentTrack({ ...queueTracks[2], artworkUrl: '' }));
      }
      resolve({ tracks: queueTracks, current_index: 0, track_count: 3, shuffle_enabled: true });
      await pending;
    });
    expect(get).toHaveBeenCalledOnce();
    const state = store.getState().queue;
    expect(state.tracks.map(track => track.id)).toEqual(
      change === 'replace' ? [2, 3] : change === 'clear' ? [] : [1, 2, 3]
    );
    expect(state.currentIndex).toBe(change === 'replace' ? 1 : change === 'clear' ? 0 : 2);
    expect(state.isShuffled).toBe(change === 'playing');
  });

  it('reconciles engine index on cold start against playing track', async () => {
    mockRestAPI(
      vi.fn().mockResolvedValue({
        tracks: queueTracks,
        current_index: 0,
        shuffle_enabled: false,
        repeat_mode: 'off',
      }),
    );

    const store = createStore();
    // Simulate session playing track B (id 2).
    store.dispatch(setCurrentTrack({ ...queueTracks[1], artworkUrl: '' }));

    renderHook(() => useQueueFetch(), { wrapper: wrapperFor(store) });

    // Wait for the async fetch + reconciliation to complete.
    await waitFor(() => {
      expect(selectQueueTracks(store.getState())).toHaveLength(3);
    });
    // Engine index 0 reconciled to B's slot (index 1).
    expect(selectCurrentIndex(store.getState())).toBe(1);
  });
});
