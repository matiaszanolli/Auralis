/**
 * useBatchOperations Hook Tests
 *
 * Tests for batch operations on selected tracks:
 * - Bulk add to queue
 * - Bulk add to playlist
 * - Bulk remove operations (favourites only — #4240)
 * - Bulk toggle favorite
 *
 * Note: Uses MSW for API mocking - handlers defined in src/test/mocks/handlers.ts
 */

import { vi } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useBatchOperations } from '../useBatchOperations';
import { server } from '@/test/mocks/server';
import { http, HttpResponse } from 'msw';

// Mock dependencies
vi.mock('@/components/shared/Toast', () => ({
  useToast: vi.fn(() => ({
    showToast: vi.fn(),
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
    warning: vi.fn(),
  })),
}));

import { useToast } from '@/components/shared/Toast';

describe('useBatchOperations', () => {
  const mockOnFetchTracks = vi.fn().mockResolvedValue(undefined);
  const mockOnClearSelection = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    server.resetHandlers();
    // Mock confirm globally
    (globalThis.confirm as any) = vi.fn(() => true);
  });

  describe('Hook Initialization', () => {
    it('should expose all four batch operation handlers', () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2, 3]),
          selectedCount: 3,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      expect(result.current.handleBulkAddToQueue).toBeTypeOf('function');
      expect(result.current.handleBulkAddToPlaylist).toBeTypeOf('function');
      expect(result.current.handleBulkRemove).toBeTypeOf('function');
      expect(result.current.handleBulkToggleFavorite).toBeTypeOf('function');
    });
  });

  describe('handleBulkAddToQueue', () => {
    it('sends one batch request carrying the selection in order (#5651)', async () => {
      const bodies: Array<{ track_ids: number[] }> = [];
      server.use(
        http.post('/api/player/queue/add-tracks', async ({ request }) => {
          bodies.push(await request.json() as { track_ids: number[] });
          return HttpResponse.json({
            added_count: 3,
            requested_count: 3,
            queue_size: 8,
          });
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([7, 2, 9]),
          selectedCount: 3,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      // Exactly one request — not one per track — and its payload preserves
      // the selection order the backend must append in.
      expect(bodies).toEqual([{ track_ids: [7, 2, 9] }]);
      expect(mockOnClearSelection).toHaveBeenCalledTimes(1);
    });

    it('should show success toast', async () => {
      const mockToastSuccess = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: mockToastSuccess,
        error: vi.fn(),
        info: vi.fn(),
        warning: vi.fn(),
      });

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      expect(mockToastSuccess).toHaveBeenCalledWith('Added 2 tracks to queue');
    });

    it('should report skipped tracks when the backend adds fewer than requested', async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });

      server.use(
        http.post('/api/player/queue/add-tracks', () => {
          return HttpResponse.json({
            added_count: 1,
            requested_count: 2,
            queue_size: 6,
          });
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      expect(mockToastError).toHaveBeenCalledWith('Added 1 track to queue — 1 not found');
    });

    it('should clear selection after adding', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2, 3]),
          selectedCount: 3,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      expect(mockOnClearSelection).toHaveBeenCalled();
    });

    it('should handle API errors', async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });

      // Override handler to simulate error
      server.use(
        http.post('/api/player/queue/add-tracks', () => {
          return HttpResponse.error();
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1]),
          selectedCount: 1,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      expect(mockToastError).toHaveBeenCalledWith(
        expect.stringMatching(/^Failed to add tracks to queue: Network error: (?:Failed to fetch|fetch failed)$/)
      );
    });

    it("names the backend's reason, e.g. a 503 'library unavailable' (#6452)", async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });
      server.use(
        http.post('/api/player/queue/add-tracks', () =>
          HttpResponse.json({ detail: 'library unavailable' }, { status: 503 })
        )
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1]),
          selectedCount: 1,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );
      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      expect(mockToastError).toHaveBeenCalledWith('Failed to add tracks to queue: library unavailable');
    });

    it('is a no-op when re-entered while a batch is already in flight (#4443)', async () => {
      // Count how many batch requests actually reach the server, and hold
      // them open until we release, so both handler calls overlap in flight.
      let batchCalls = 0;
      let release!: () => void;
      const gate = new Promise<void>((resolve) => { release = resolve; });
      server.use(
        http.post('/api/player/queue/add-tracks', async () => {
          batchCalls += 1;
          await gate;
          return HttpResponse.json({ added_count: 3, requested_count: 3, queue_size: 8 });
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2, 3]),
          selectedCount: 3,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      const handler = result.current.handleBulkAddToQueue;

      await act(async () => {
        const first = handler();   // starts the batch, sets the in-flight guard
        const second = handler();  // re-entrant → must short-circuit to a no-op
        release();                 // let the in-flight request complete
        await Promise.all([first, second]);
      });

      // Exactly one batch request fired — not two — and the selection was
      // cleared once, not twice.
      expect(batchCalls).toBe(1);
      expect(mockOnClearSelection).toHaveBeenCalledTimes(1);
    });
  });

  describe('handleBulkAddToPlaylist', () => {
    it('should call the batch add-tracks API and show a success toast (fixes #4240)', async () => {
      const mockToastSuccess = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: mockToastSuccess,
        error: vi.fn(),
        info: vi.fn(),
        warning: vi.fn(),
      });

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToPlaylist(42, 'Road Trip');
      });

      expect(mockToastSuccess).toHaveBeenCalledWith('Added 2 tracks to "Road Trip"');
      expect(mockOnClearSelection).toHaveBeenCalled();
    });

    it('should report a partial failure when only some tracks are added', async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });

      server.use(
        http.post('/api/playlists/:id/tracks', () => {
          return HttpResponse.json({ success: true, added_count: 1 });
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToPlaylist(42, 'Road Trip');
      });

      expect(mockToastError).toHaveBeenCalledWith('Added 1 of 2 tracks to "Road Trip"');
    });

    it('should show an error toast on API failure', async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });

      server.use(
        http.post('/api/playlists/:id/tracks', () => {
          return HttpResponse.error();
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1]),
          selectedCount: 1,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToPlaylist(42, 'Road Trip');
      });

      expect(mockToastError).toHaveBeenCalledWith(
        expect.stringMatching(/^Failed to add tracks to "Road Trip": Network error: (?:Failed to fetch|fetch failed)$/)
      );
    });
  });

  describe('handleBulkRemove (favourites only)', () => {
    it('should prompt for confirmation', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkRemove();
      });

      expect(globalThis.confirm).toHaveBeenCalledWith('Remove 2 tracks?');
    });

    it('should cancel if not confirmed', async () => {
      (globalThis.confirm as any).mockReturnValue(false);

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkRemove();
      });

      // Should not proceed with deletion
      expect(mockOnFetchTracks).not.toHaveBeenCalled();
    });

    it('should remove tracks from favorites', async () => {
      const mockToastSuccess = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: mockToastSuccess,
        error: vi.fn(),
        info: vi.fn(),
        warning: vi.fn(),
      });

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkRemove();
      });

      expect(mockToastSuccess).toHaveBeenCalledWith('Removed 2 tracks from favorites');
      expect(mockOnFetchTracks).toHaveBeenCalled();
    });

    it('should call onFetchTracks after success', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1]),
          selectedCount: 1,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkRemove();
      });

      expect(mockOnFetchTracks).toHaveBeenCalled();
    });

    it('should handle API errors', async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });

      // Override handler to simulate error
      server.use(
        http.delete('/api/library/tracks/:id/favorite', () => {
          return HttpResponse.error();
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1]),
          selectedCount: 1,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkRemove();
      });

      expect(mockToastError).toHaveBeenCalledWith(
        expect.stringMatching(/^Failed to remove tracks from favorites: Network error: (?:Failed to fetch|fetch failed)$/)
      );
    });
  });

  describe('handleBulkToggleFavorite', () => {
    it('should toggle favorite for all tracks', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2, 3]),
          selectedCount: 3,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      // Verify handlers were called
      expect(mockOnClearSelection).toHaveBeenCalled();
      expect(mockOnFetchTracks).toHaveBeenCalled();
    });

    it('should show success toast with count', async () => {
      const mockToastSuccess = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: mockToastSuccess,
        error: vi.fn(),
        info: vi.fn(),
        warning: vi.fn(),
      });

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2, 3, 4]),
          selectedCount: 4,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      expect(mockToastSuccess).toHaveBeenCalledWith('Toggled favorite for 4 tracks');
    });

    it('should call onFetchTracks after success', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      expect(mockOnFetchTracks).toHaveBeenCalled();
    });

    it('should clear selection after toggle', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      expect(mockOnClearSelection).toHaveBeenCalled();
    });

    it('should handle API errors', async () => {
      const mockToastError = vi.fn();
      vi.mocked(useToast).mockReturnValue({
        showToast: vi.fn(),
        success: vi.fn(),
        error: mockToastError,
        info: vi.fn(),
        warning: vi.fn(),
      });

      // Override handler to simulate error
      server.use(
        http.post('/api/library/tracks/:id/favorite', () => {
          return HttpResponse.error();
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1]),
          selectedCount: 1,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      expect(mockToastError).toHaveBeenCalledWith(
        expect.stringMatching(/^Failed to toggle favorites: Network error: (?:Failed to fetch|fetch failed)$/)
      );
    });

    // #5118: the backend has no toggle endpoint — POST sets favorite=true and
    // DELETE sets it false, neither reading prior state. This hook used to POST
    // unconditionally, so un-favoriting silently no-opped server-side while the
    // toast still reported success. These tests assert the METHOD, which none
    // of the tests above ever did — which is why the bug went unnoticed.
    it('DELETEs already-favorited tracks and POSTs the rest (#5118)', async () => {
      const posted: string[] = [];
      const deleted: string[] = [];
      server.use(
        http.post('/api/library/tracks/:id/favorite', ({ params }) => {
          posted.push(String(params.id));
          return HttpResponse.json({ favorite: true });
        }),
        http.delete('/api/library/tracks/:id/favorite', ({ params }) => {
          deleted.push(String(params.id));
          return HttpResponse.json({ favorite: false });
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2, 3]),
          selectedCount: 3,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
          tracks: [
            { id: 1, favorite: true },
            { id: 2, favorite: false },
            { id: 3 }, // favorite absent → treated as not favorited
          ],
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      expect(deleted).toEqual(['1']);
      expect(posted.sort()).toEqual(['2', '3']);
    });

    it('falls back to POST-only when no track states are supplied (#5118)', async () => {
      const posted: string[] = [];
      const deleted: string[] = [];
      server.use(
        http.post('/api/library/tracks/:id/favorite', ({ params }) => {
          posted.push(String(params.id));
          return HttpResponse.json({ favorite: true });
        }),
        http.delete('/api/library/tracks/:id/favorite', ({ params }) => {
          deleted.push(String(params.id));
          return HttpResponse.json({ favorite: false });
        })
      );

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set([1, 2]),
          selectedCount: 2,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkToggleFavorite();
      });

      expect(posted.sort()).toEqual(['1', '2']);
      expect(deleted).toEqual([]);
    });
  });

  describe('Empty Selection', () => {
    it('should handle empty selectedTracks', async () => {
      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: new Set(),
          selectedCount: 0,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      // Should not call handlers when no tracks selected
      expect(mockOnClearSelection).toHaveBeenCalled();
    });
  });

  describe('Large Selection', () => {
    it('should handle large number of selected tracks', async () => {
      const largeSet = new Set(Array.from({ length: 100 }, (_, i) => i + 1));

      const { result } = renderHook(() =>
        useBatchOperations({
          selectedTracks: largeSet,
          selectedCount: 100,
          onFetchTracks: mockOnFetchTracks,
          onClearSelection: mockOnClearSelection,
        })
      );

      await act(async () => {
        await result.current.handleBulkAddToQueue();
      });

      expect(mockOnClearSelection).toHaveBeenCalled();
    });
  });
});
