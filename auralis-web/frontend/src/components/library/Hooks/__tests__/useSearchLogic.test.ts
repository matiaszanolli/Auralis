/**
 * useSearchLogic hook tests (#6412)
 *
 * Verifies:
 * 1. Clearing the query aborts the in-flight search; late response keeps
 *    showResults false.
 * 2. A failed search exposes an error state.
 * 3. Aborted requests don't set an error or clear loading prematurely.
 * 4. Error is cleared when a new search starts.
 */

import { vi, describe, it, expect, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useSearchLogic } from '../useSearchLogic';

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

const mockGet = vi.fn();
vi.mock('@/utils/apiRequest', () => ({
  get: (...args: any[]) => mockGet(...args),
}));

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function mockSearchResponse(data: unknown, delayMs = 0) {
  mockGet.mockImplementation(() => {
    if (delayMs > 0) {
      return new Promise((resolve) => {
        setTimeout(() => resolve(data), delayMs);
      });
    }
    return Promise.resolve(data);
  });
}

function mockSearchReject(err: unknown, delayMs = 0) {
  mockGet.mockImplementation(() => {
    if (delayMs > 0) {
      return new Promise((_, reject) => {
        setTimeout(() => reject(err), delayMs);
      });
    }
    return Promise.reject(err);
  });
}

describe('useSearchLogic (#6412)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGet.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('aborts in-flight search on handleClear; late response keeps showResults false', async () => {
    vi.useFakeTimers();

    mockSearchResponse({
      tracks: [{ id: 1, title: 'Queen', artists: ['Queen'], album: 'A', album_id: 1 }],
      albums: [],
      artists: [],
    });

    const { result } = renderHook(() => useSearchLogic());

    // Type a query — debounce schedules the search.
    act(() => {
      result.current.setQuery('queen');
    });

    // Advance past the debounce — search starts, loading = true.
    act(() => {
      vi.advanceTimersByTime(350);
    });
    expect(result.current.loading).toBe(true);

    // Clear before the request resolves.
    act(() => {
      result.current.handleClear();
    });
    expect(result.current.query).toBe('');
    expect(result.current.showResults).toBe(false);
    expect(result.current.loading).toBe(false);

    // Resolve the (now-aborted) request late.
    await act(async () => {
      vi.advanceTimersByTime(1000);
    });

    // The aborted response must not resurrect the dropdown.
    expect(result.current.showResults).toBe(false);
    expect(result.current.results).toEqual([]);
    expect(result.current.error).toBeNull();

    vi.useRealTimers();
  });

  it('exposes an error state when the search fails', async () => {
    vi.useFakeTimers();

    mockSearchReject(new Error('Backend unavailable'), 50);

    const { result } = renderHook(() => useSearchLogic());

    act(() => {
      result.current.setQuery('queen');
    });
    act(() => {
      vi.advanceTimersByTime(350);
    });
    expect(result.current.loading).toBe(true);

    // Let the rejected request settle.
    await act(async () => {
      vi.advanceTimersByTime(200);
    });

    expect(result.current.loading).toBe(false);
    expect(result.current.error).toContain('Search failed');
    expect(result.current.error).toContain('Backend unavailable');
    expect(result.current.showResults).toBe(false);

    vi.useRealTimers();
  });

  it('does not set an error or clear loading for an aborted request', async () => {
    vi.useFakeTimers();

    // Start a search that resolves slowly.
    mockSearchResponse({
      tracks: [],
      albums: [],
      artists: [],
    }, 500);

    const { result } = renderHook(() => useSearchLogic());

    act(() => {
      result.current.setQuery('queen');
    });
    act(() => {
      vi.advanceTimersByTime(350);
    });
    expect(result.current.loading).toBe(true);

    // Supersede with a new search — the first request is aborted.
    act(() => {
      result.current.setQuery('beatles');
    });

    // The first (aborted) request must not clear loading — the new one owns it.
    expect(result.current.loading).toBe(true);
    expect(result.current.error).toBeNull();

    await act(async () => {
      vi.advanceTimersByTime(1000);
    });

    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBeNull();

    vi.useRealTimers();
  });

  it('clears error when a new search starts', async () => {
    vi.useFakeTimers();

    mockSearchReject(new Error('First failure'), 50);

    const { result } = renderHook(() => useSearchLogic());

    act(() => {
      result.current.setQuery('queen');
    });
    act(() => {
      vi.advanceTimersByTime(350);
    });

    // Let the first (failing) search settle.
    await act(async () => {
      vi.advanceTimersByTime(200);
    });
    expect(result.current.error).toContain('Search failed');

    // Start a fresh search — error cleared, loading true.
    mockSearchResponse({ tracks: [], albums: [], artists: [] });
    act(() => {
      result.current.setQuery('beatles');
    });
    act(() => {
      vi.advanceTimersByTime(350);
    });
    expect(result.current.error).toBeNull();
    expect(result.current.loading).toBe(true);

    vi.useRealTimers();
  });
});
