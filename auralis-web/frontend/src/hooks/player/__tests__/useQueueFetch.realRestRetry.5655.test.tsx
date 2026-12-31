/**
 * The initial queue read retries a real useRestAPI failure (#6402, #5655).
 */

import { describe, it, expect } from 'vitest';
import { createElement, type ReactNode } from 'react';
import { Provider } from 'react-redux';
import { renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { useQueueFetch } from '../useQueueFetch';
import { createTestStore } from '@/test/test-utils';
import { server } from '@/test/mocks/server';

const wrapperFor = (store: ReturnType<typeof createTestStore>) =>
  ({ children }: { children: ReactNode }) => createElement(Provider, { store, children });

describe('useQueueFetch retry through real useRestAPI (#6402)', () => {
  it('retries a network failure from useRestAPI and seeds the queue', async () => {
    let attempts = 0;
    server.use(
      http.get('*/api/player/queue', () => {
        attempts += 1;
        if (attempts === 1) return HttpResponse.error();
        return HttpResponse.json({
          tracks: [{ id: 1, title: 'A', artist: 'X', album: 'Al', duration: 180 }],
          current_index: 0,
          track_count: 1,
          shuffle_enabled: false,
          repeat_mode: 'off',
        });
      }),
    );
    const store = createTestStore();

    renderHook(() => useQueueFetch(), { wrapper: wrapperFor(store) });

    await waitFor(
      () => expect(store.getState().queue.tracks).toHaveLength(1),
      { timeout: 3000 },
    );
    expect(attempts).toBe(2);
  });
});
