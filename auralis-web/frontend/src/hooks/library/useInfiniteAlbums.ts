/**
 * useInfiniteAlbums Hook
 *
 * Modern infinite scroll implementation using TanStack Query.
 * Replaces the former useAlbumsQuery + useInfiniteScroll pattern (both removed, #6287).
 *
 * Uses transformation layer to convert backend snake_case to frontend camelCase.
 *
 * @module hooks/library/useInfiniteAlbums
 */

import { isAlbumsListShape } from '@/api/responseGuards';
import { LIBRARY_PAGE_LIMIT } from '@/config/api';
import { useInfiniteQuery } from '@tanstack/react-query';
import { transformAlbumsResponse } from '@/api/transformers';
import type { AlbumsApiResponse } from '@/api/transformers';
import { get } from '@/utils/apiRequest';

/** Server-side sort column and direction (`GET /api/albums` order_by/order, #5868). */
export type AlbumOrderBy = 'title' | 'year' | 'created_at';
export type SortDirection = 'asc' | 'desc';

interface UseInfiniteAlbumsOptions {
  limit?: number;
  search?: string;
  orderBy?: AlbumOrderBy;
  order?: SortDirection;
  enabled?: boolean;
}

/**
 * Fetch albums from the API with pagination
 * Returns RAW backend response (snake_case) - will be transformed by useInfiniteAlbums
 */
async function fetchAlbums({
  pageParam = 0,
  limit = LIBRARY_PAGE_LIMIT,
  search,
  orderBy = 'title',
  order = 'asc',
  signal,
}: {
  pageParam?: number;
  limit?: number;
  search?: string;
  orderBy?: AlbumOrderBy;
  order?: SortDirection;
  signal?: AbortSignal;
}): Promise<AlbumsApiResponse> {
  // The sort is the server's (#5868): every page continues one global order,
  // so loading page N never inserts albums above rows already rendered.
  const params = new URLSearchParams({
    offset: pageParam.toString(),
    limit: limit.toString(),
    order_by: orderBy,
    order,
  });

  if (search) {
    params.append('search', search);
  }

  // Shared transport (#5519, sibling of #5019's sweep): composes the 30s
  // default timeout with the query's AbortSignal. TanStack Query only
  // retries *rejected* promises, so the old bare fetch() left the grid's
  // loading states pending forever when the backend stalled.
  // A response of the wrong shape is a located failure here, not a TypeError inside
  // transformAlbumsResponse (#6063).
  return get<AlbumsApiResponse>(`/api/albums?${params}`, { validate: isAlbumsListShape, signal });
}

/**
 * Use infinite albums query
 *
 * Provides battle-tested infinite scroll with built-in:
 * - Request deduplication
 * - Automatic refetching
 * - Cache management
 * - Loading states
 * - Automatic snake_case → camelCase transformation
 *
 * @example
 * ```tsx
 * const { data, fetchNextPage, hasNextPage, isFetchingNextPage } = useInfiniteAlbums();
 *
 * // All albums across all pages (camelCase domain models)
 * const allAlbums = data?.pages.flatMap(page => page.albums) ?? [];
 *
 * // Access transformed data
 * allAlbums[0].trackCount // ✅ camelCase
 * allAlbums[0].artworkUrl // ✅ camelCase
 * allAlbums[0].totalDuration // ✅ camelCase
 *
 * // Load more when scrolling
 * <button onClick={() => fetchNextPage()}>Load More</button>
 * ```
 */
export function useInfiniteAlbums(options: UseInfiniteAlbumsOptions = {}) {
  const {
    limit = LIBRARY_PAGE_LIMIT, search, orderBy = 'title', order = 'asc', enabled = true,
  } = options;

  return useInfiniteQuery({
    queryKey: ['albums', { search, limit, orderBy, order }],
    queryFn: async ({ pageParam, signal }) => {
      // Fetch raw API response (snake_case)
      const apiResponse = await fetchAlbums({
        pageParam,
        limit,
        search,
        orderBy,
        order,
        signal,
      });

      // Transform to domain model (camelCase)
      return transformAlbumsResponse(apiResponse);
    },
    initialPageParam: 0,
    getNextPageParam: (lastPage) => {
      // lastPage is now transformed response with hasMore (camelCase)
      return lastPage.hasMore ? lastPage.offset + lastPage.limit : undefined;
    },
    enabled,
  });
}
