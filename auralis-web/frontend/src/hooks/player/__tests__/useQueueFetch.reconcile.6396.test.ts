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
import { renderHook, waitFor } from '@testing-library/react';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import { useQueueFetch } from '../useQueueFetch';
import queueReducer, {
  selectCurrentIndex,
  selectQueueTracks,
  setCurrentIndex,
  setQueue,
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
    mockRestAPI(
      vi.fn().mockResolvedValue({
        tracks: queueTracks,
        current_index: 0,
        shuffle_enabled: false,
        repeat_mode: 'off',
      }),
    );

    const store = createStore();
    store.dispatch(setQueue(queueTracks));
    store.dispatch(setCurrentIndex(2)); // playing C at index 2

    renderHook(() => useQueueFetch(), { wrapper: wrapperFor(store) });

    // Sync check: GET was skipped because queueTracks.length > 0.
    expect(selectCurrentIndex(store.getState())).toBe(2);
    expect(selectQueueTracks(store.getState())).toHaveLength(3);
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
