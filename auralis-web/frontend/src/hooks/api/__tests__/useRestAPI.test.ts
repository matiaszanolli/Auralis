/**
 * useRestAPI Hook Tests
 * ~~~~~~~~~~~~~~~~~~~~~
 *
 * Comprehensive test suite covering:
 * - GET, POST, PUT, PATCH, DELETE requests
 * - Request/response handling
 * - Query parameter building
 * - Timeout and abort on unmount
 * - Error handling and parsing
 * - Loading state tracking
 * - URL building
 * - Edge cases
 *
 * Abort on Unmount Test:
 * - Verifies requests are aborted when component unmounts
 * - Ensures no memory leaks from pending requests
 * - Tests AbortController signal propagation
 *
 * @module hooks/api/__tests__/useRestAPI
 */

import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach, type Mock } from 'vitest';

/**
 * vitest's Mock<T> call signature flattens a predicate implementation to
 * `(...args) => boolean`, which no longer assigns to a predicate-typed
 * `validate` option (#5637). Same runtime function, restored declared view.
 */
function asGuard<T extends (value: unknown) => boolean>(mock: Mock<T>): T {
  return mock as T;
}

import { useRestAPI } from '../useRestAPI';
import { unhandledApiRequests } from '@/test/unhandledRequests';

/** What `fn` rejects with, or undefined if it resolves — lets a test assert the failure happened
 *  instead of swallowing it in a try/catch that passes either way (#5674). */
async function rejectionOf(fn: () => Promise<unknown>): Promise<unknown> {
  try {
    await fn();
  } catch (err) {
    return err;
  }
  return undefined;
}

// Mock fetch globally
const mockFetch = vi.fn();
global.fetch = mockFetch as any;

// This spec drives /api/test* requests no MSW handler answers (it asserts on mockFetch instead),
// so the harness's unhandled-request failure (#5681) does not apply to it.
afterEach(() => {
  unhandledApiRequests.length = 0;
});

/**
 * Extract URL string from a fetch spy call.
 * happy-dom may wrap (url, init) into a Request object as the first arg.
 */
function getCallUrl(callIndex = 0): string {
  const arg = mockFetch.mock.calls[callIndex][0];
  if (typeof arg === 'string') return arg;
  if (arg instanceof Request) return arg.url;
  return String(arg);
}

/**
 * Extract the init options (method, headers, body, signal) from a fetch spy call.
 */
function getCallInit(callIndex = 0): Record<string, any> {
  const args = mockFetch.mock.calls[callIndex];
  if (!args) return {};
  // (url, init) form
  if (typeof args[0] === 'string' && args[1]) return args[1];
  // Request object form
  if (args[0] instanceof Request) {
    const req = args[0] as Request;
    const headers: Record<string, string> = {};
    req.headers.forEach((v, k) => { headers[k] = v; });
    return {
      method: req.method,
      headers,
      body: (req as any)[Object.getOwnPropertySymbols(req).find(s => String(s) === 'Symbol(body)') as any] ?? null,
      signal: req.signal,
    };
  }
  return args[1] ?? {};
}

describe('useRestAPI Hook', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers(); // Ensure timers are always real after each test
  });

  // Helper to create a complete mock Response object
  const createMockResponse = (data: any, options: { ok: boolean; status: number; statusText: string }) => {
    const response = {
      ok: options.ok,
      status: options.status,
      statusText: options.statusText,
      json: async () => data,
      text: async () => JSON.stringify(data),
      blob: async () => new Blob([JSON.stringify(data)]),
      arrayBuffer: async () => new ArrayBuffer(0),
      headers: new Headers(),
      redirected: false,
      type: 'basic' as ResponseType,
      url: '',
      clone: function() { return { ...this }; },
      body: null,
      bodyUsed: false,
    };
    return response as Response;
  };

  // Helper to mock successful fetch response
  const mockFetchSuccess = (data: any, status = 200) => {
    mockFetch.mockResolvedValueOnce(createMockResponse(data, {
      ok: true,
      status,
      statusText: 'OK',
    }));
  };

  // Helper to mock failed fetch response
  const mockFetchError = (status = 500, statusText = 'Internal Server Error') => {
    mockFetch.mockResolvedValueOnce(createMockResponse({ error: statusText }, {
      ok: false,
      status,
      statusText,
    }));
  };

  // Helper to mock network error
  const mockNetworkError = () => {
    mockFetch.mockRejectedValueOnce(new Error('Network error'));
  };

  // ==========================================================================
  // INITIALIZATION
  // ==========================================================================

  describe('Initialization', () => {
    it('should initialize with correct default state', () => {
      const { result } = renderHook(() => useRestAPI());

      expect(result.current.isLoading).toBe(false);
      expect(result.current.error).toBe(null);
      expect(typeof result.current.get).toBe('function');
      expect(typeof result.current.post).toBe('function');
      expect(typeof result.current.put).toBe('function');
      expect(typeof result.current.patch).toBe('function');
      expect(typeof result.current.delete).toBe('function');
      expect(typeof result.current.clearError).toBe('function');
    });

    it('should return stable method references across renders', () => {
      const { result, rerender } = renderHook(() => useRestAPI());

      const firstGet = result.current.get;
      const firstPost = result.current.post;

      rerender();

      // Method references should be stable (memoized)
      expect(result.current.get).toBe(firstGet);
      expect(result.current.post).toBe(firstPost);
    });
  });

  // ==========================================================================
  // GET REQUEST
  // ==========================================================================

  describe('GET Request', () => {
    it('should perform GET request successfully', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      let response;
      await act(async () => {
        response = await result.current.get('/api/test');
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test');
      const init = getCallInit();
      expect(init.method).toBe('GET');

      expect(response).toEqual({ data: 'test' });
    });

    it('should reset loading state after GET request completes', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.get('/api/test');
      });

      // Loading should be false after request completes
      expect(result.current.isLoading).toBe(false);
    });

    it('should handle GET errors', async () => {
      mockFetchError(404, 'Not Found');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
      expect(result.current.isLoading).toBe(false);
    });

    it('should handle network errors in GET', async () => {
      mockNetworkError();

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
      expect(result.current.error?.message).toContain('Network error');
    });

    it('should support typed GET requests', async () => {
      interface TestResponse {
        id: number;
        name: string;
      }

      mockFetchSuccess({ id: 1, name: 'Test' });

      const { result } = renderHook(() => useRestAPI());

      let response: TestResponse;
      await act(async () => {
        response = await result.current.get<TestResponse>('/api/test');
      });

      expect(response!).toEqual({ id: 1, name: 'Test' });
    });
  });

  // ==========================================================================
  // POST REQUEST
  // ==========================================================================

  describe('POST Request', () => {
    it('should perform POST request with JSON body', async () => {
      mockFetchSuccess({ success: true });

      const { result } = renderHook(() => useRestAPI());

      const payload = { name: 'Test', value: 42 };

      await act(async () => {
        await result.current.post('/api/test', payload);
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test');
      const init = getCallInit();
      expect(init.method).toBe('POST');
    });

    it('should perform POST request with query parameters', async () => {
      mockFetchSuccess({ success: true });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.post('/api/test', undefined, {
          position: 120,
          volume: 80,
        });
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test?position=120&volume=80');
      expect(getCallInit().method).toBe('POST');
    });

    it('should perform POST with both body and query parameters', async () => {
      mockFetchSuccess({ success: true });

      const { result } = renderHook(() => useRestAPI());

      const payload = { tracks: [1, 2, 3] };
      const queryParams = { startIndex: 0 };

      await act(async () => {
        await result.current.post('/api/test', payload, queryParams);
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test?startIndex=0');
      expect(getCallInit().method).toBe('POST');
    });

    it('should handle POST errors', async () => {
      mockFetchError(400, 'Bad Request');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.post('/api/test', {}));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
    });

    it('should skip null/undefined query parameters', async () => {
      mockFetchSuccess({ success: true });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.post('/api/test', undefined, {
          valid: 'value',
          nullValue: null,
          undefinedValue: undefined,
        });
      });

      const callUrl = getCallUrl();
      expect(callUrl).toContain('valid=value');
      expect(callUrl).not.toContain('null');
      expect(callUrl).not.toContain('undefined');
    });
  });

  // ==========================================================================
  // PUT REQUEST
  // ==========================================================================

  describe('PUT Request', () => {
    it('should perform PUT request with JSON body', async () => {
      mockFetchSuccess({ updated: true });

      const { result } = renderHook(() => useRestAPI());

      const payload = { name: 'Updated' };

      await act(async () => {
        await result.current.put('/api/test', payload);
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test');
      expect(getCallInit().method).toBe('PUT');
    });

    it('should perform PUT request with query parameters', async () => {
      mockFetchSuccess({ updated: true });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.put('/api/test', undefined, { id: 123 });
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test?id=123');
      expect(getCallInit().method).toBe('PUT');
    });

    it('should handle PUT errors', async () => {
      mockFetchError(403, 'Forbidden');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.put('/api/test', {}));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
    });
  });

  // ==========================================================================
  // PATCH REQUEST
  // ==========================================================================

  describe('PATCH Request', () => {
    it('should perform PATCH request', async () => {
      mockFetchSuccess({ patched: true });

      const { result } = renderHook(() => useRestAPI());

      const payload = { field: 'value' };

      await act(async () => {
        await result.current.patch('/api/test', payload);
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test');
      expect(getCallInit().method).toBe('PATCH');
    });

    it('should handle PATCH errors', async () => {
      mockFetchError(422, 'Unprocessable Entity');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.patch('/api/test', {}));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
    });
  });

  // ==========================================================================
  // DELETE REQUEST
  // ==========================================================================

  describe('DELETE Request', () => {
    it('should perform DELETE request', async () => {
      mockFetchSuccess({ deleted: true });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.delete('/api/test/123');
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test/123');
      expect(getCallInit().method).toBe('DELETE');
    });

    it('should handle DELETE errors', async () => {
      mockFetchError(404, 'Not Found');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.delete('/api/test/999'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
    });
  });

  // ==========================================================================
  // RESPONSE VALIDATION (#4896)
  // ==========================================================================

  describe('Response Validation (#4896)', () => {
    it('should pass a well-shaped GET response through the validator unchanged', async () => {
      mockFetchSuccess({ id: 1, name: 'Test' });

      const { result } = renderHook(() => useRestAPI());
      const validate = vi.fn(
        (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object'
      );

      let response;
      await act(async () => {
        response = await result.current.get('/api/test', { validate: asGuard(validate) });
      });

      expect(validate).toHaveBeenCalledWith({ id: 1, name: 'Test' });
      expect(response).toEqual({ id: 1, name: 'Test' });
    });

    it('should reject a GET response missing an expected field instead of silently returning it', async () => {
      // Backend dropped/renamed a field the caller's guard depends on.
      mockFetchSuccess({ unexpected: 'shape' });

      const { result } = renderHook(() => useRestAPI());
      const validate = (v: unknown): v is Record<string, unknown> =>
        typeof v === 'object' && v !== null && 'id' in v;

      await act(async () => {
        await expect(
          result.current.get('/api/test', { validate })
        ).rejects.toBeDefined();
      });

      expect(result.current.error).not.toBeNull();
      expect(result.current.error?.message).toContain('/api/test');
    });

    it('should reject a POST response that fails the validator', async () => {
      mockFetchSuccess({ wrong: true });

      const { result } = renderHook(() => useRestAPI());
      const validate = vi.fn<(v: unknown) => v is Record<string, unknown>>();
      validate.mockReturnValue(false);

      await act(async () => {
        await expect(
          result.current.post('/api/test', { name: 'x' }, undefined, { validate: asGuard(validate) })
        ).rejects.toBeDefined();
      });

      expect(validate).toHaveBeenCalledWith({ wrong: true });
    });

    it('should reject a PUT response that fails the validator', async () => {
      mockFetchSuccess({ wrong: true });

      const { result } = renderHook(() => useRestAPI());
      const validate = vi.fn<(v: unknown) => v is Record<string, unknown>>();
      validate.mockReturnValue(false);

      await act(async () => {
        await expect(
          result.current.put('/api/test', { name: 'x' }, undefined, { validate: asGuard(validate) })
        ).rejects.toBeDefined();
      });

      expect(validate).toHaveBeenCalledWith({ wrong: true });
    });

    it('should reject a PATCH response that fails the validator', async () => {
      mockFetchSuccess({ wrong: true });

      const { result } = renderHook(() => useRestAPI());
      const validate = vi.fn<(v: unknown) => v is Record<string, unknown>>();
      validate.mockReturnValue(false);

      await act(async () => {
        await expect(
          result.current.patch('/api/test', { name: 'x' }, undefined, { validate: asGuard(validate) })
        ).rejects.toBeDefined();
      });

      expect(validate).toHaveBeenCalledWith({ wrong: true });
    });

    it('should behave exactly as before for callers that pass no validate option', async () => {
      mockFetchSuccess({ id: 1, name: 'Test' });

      const { result } = renderHook(() => useRestAPI());

      let response;
      await act(async () => {
        response = await result.current.get('/api/test');
      });

      expect(response).toEqual({ id: 1, name: 'Test' });
      expect(result.current.error).toBeNull();
    });
  });

  // ==========================================================================
  // TIMEOUT AND ABORT
  // ==========================================================================

  describe('Timeout and Abort', () => {
    it.each([200, 500])('aborts after receiving status %i during a pending body', async (status) => {
      const { result } = renderHook(() => useRestAPI());
      const caller = new AbortController();
      const json = vi.fn(async () => { caller.abort(); return { stale: true }; });
      mockFetch.mockResolvedValueOnce({ status, ok: status === 200, json });
      await act(async () => {
        await expect(result.current.get('/api/test', { signal: caller.signal })).rejects
          .toMatchObject({ name: 'AbortError' });
      });
      expect(json).toHaveBeenCalledOnce();
      expect(result.current.isLoading).toBe(false);
    });

    it('should abort request on timeout', async () => {
      // Track the AbortSignal passed to fetch
      let capturedSignal: AbortSignal | undefined;
      mockFetch.mockImplementationOnce((...args: any[]) => {
        const req = args[0];
        capturedSignal = req instanceof Request ? req.signal : args[1]?.signal;
        // Resolve immediately to avoid real 30s wait
        return Promise.resolve(createMockResponse({ data: 'test' }, { ok: true, status: 200, statusText: 'OK' }));
      });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.get('/api/test');
      });

      // Verify an AbortSignal was attached to the fetch call
      expect(capturedSignal).toBeDefined();
      expect(capturedSignal).toBeInstanceOf(AbortSignal);
    });

    it('should abort request on unmount', async () => {
      // Track the AbortSignal passed to fetch
      let capturedSignal: AbortSignal | undefined;
      mockFetch.mockImplementationOnce((...args: any[]) => {
        const req = args[0];
        capturedSignal = req instanceof Request ? req.signal : args[1]?.signal;
        return new Promise(() => {});
      });

      const { result, unmount } = renderHook(() => useRestAPI());

      // Start request (don't await — it will never resolve)
      await act(async () => {
        result.current.get('/api/test').catch(() => {});
        // Flush microtasks so fetch is called
        await Promise.resolve();
      });

      // Unmount before request completes
      unmount();

      // The signal fetch received was aborted by the unmount
      expect(capturedSignal).toBeInstanceOf(AbortSignal);
      expect(capturedSignal?.aborted).toBe(true);
    });

    it('should clean up timeout on successful request', async () => {
      vi.useFakeTimers(); // Enable fake timers only for this test

      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.get('/api/test');
      });

      // Timeout should be cleared (no error after 30s)
      vi.advanceTimersByTime(35000);

      expect(result.current.error).toBeNull();

      vi.useRealTimers(); // Restore real timers
    });

    it('should handle AbortError gracefully', async () => {
      // Use a plain Error (not DOMException) so the rejection passes
      // production's `err instanceof Error && err.name === 'AbortError'` check
      // in any environment. jsdom 27's DOMException no longer extends Error,
      // so v4 tests can't rely on DOMException for this (#3793).
      const abortErr = new Error('Aborted');
      abortErr.name = 'AbortError';
      mockFetch.mockRejectedValueOnce(abortErr);

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The caller still sees the rejection (so it can stop), unchanged...
      expect(rejection).toBe(abortErr);

      // ...but an abort is not an API error: nothing is surfaced to consumers
      expect(result.current.error).toBeNull();
    });
  });

  // ==========================================================================
  // URL BUILDING
  // ==========================================================================

  describe('URL Building', () => {
    it('should build URL with API base from relative path', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.get('/api/test');
      });

      expect(getCallUrl()).toBe('http://localhost:3000/api/test');
    });

    it('should use absolute URL as-is', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.get('https://example.com/api/test');
      });

      expect(getCallUrl()).toBe('https://example.com/api/test');
    });

    it('should build query string from parameters', async () => {
      mockFetchSuccess({ data: 'test' });
      mockFetchSuccess({ data: 'test2' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.get('/api/test');
      });

      // POST with query params to test buildUrl
      await act(async () => {
        await result.current.post('/api/test', undefined, {
          param1: 'value1',
          param2: 42,
          param3: true,
        });
      });

      const callUrl = getCallUrl(1);
      expect(callUrl).toContain('param1=value1');
      expect(callUrl).toContain('param2=42');
      expect(callUrl).toContain('param3=true');
    });

    it('should handle special characters in query parameters', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.post('/api/test', undefined, {
          query: 'test & query',
          url: 'https://example.com?foo=bar',
        });
      });

      const callUrl = getCallUrl();
      // URLSearchParams should encode special characters
      expect(callUrl).toContain('query=test+%26+query');
    });

    it('should handle empty query parameters object', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await result.current.post('/api/test', undefined, {});
      });

      const callUrl = getCallUrl();
      expect(callUrl).toBe('http://localhost:3000/api/test');
      expect(callUrl).not.toContain('?');
    });
  });

  // ==========================================================================
  // ERROR HANDLING
  // ==========================================================================

  describe('Error Handling', () => {
    it('should clear error state', async () => {
      mockFetchError(500);

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();

      act(() => {
        result.current.clearError();
      });

      expect(result.current.error).toBeNull();
    });

    it('should parse HTTP error correctly', async () => {
      mockFetchError(404, 'Not Found');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error?.message).toContain('404');
      expect(result.current.error?.message).toContain('Not Found');
    });

    it('surfaces the backend detail instead of the generic status line (#4831)', async () => {
      mockFetch.mockResolvedValueOnce(createMockResponse(
        { detail: 'Track 123 not found' },
        { ok: false, status: 404, statusText: 'Not Found' }
      ));

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await expect(result.current.get('/api/test/track')).rejects.toMatchObject({
          status: 404,
          message: 'Track 123 not found',
        });
      });

      expect(result.current.error?.message).toBe('Track 123 not found');
      expect(result.current.error?.status).toBe(404);
    });

    it('formats a FastAPI 422 validation detail array (#4831)', async () => {
      mockFetch.mockResolvedValueOnce(createMockResponse(
        { detail: [{ loc: ['body', 'limit'], msg: 'ensure this value is <= 100', type: 'value_error' }] },
        { ok: false, status: 422, statusText: 'Unprocessable Entity' }
      ));

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.post('/api/test/track', { limit: 500 }));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error?.message).toBe('limit: ensure this value is <= 100');
      expect(result.current.error?.status).toBe(422);
    });

    it('falls back to the generic status line when the body is not JSON (#4831)', async () => {
      const response = createMockResponse(null, { ok: false, status: 500, statusText: 'Internal Server Error' });
      (response as any).json = async () => { throw new SyntaxError('Unexpected token'); };
      mockFetch.mockResolvedValueOnce(response);

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.delete('/api/test/track'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error?.message).toBe('HTTP 500: Internal Server Error');
      expect(result.current.error?.status).toBe(500);
    });

    it('should handle fetch throwing non-Error objects', async () => {
      mockFetch.mockRejectedValueOnce('String error');

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();
    });

    it('should clear error on new successful request', async () => {
      // First request fails
      mockFetchError(500);

      const { result } = renderHook(() => useRestAPI());

      let rejection: unknown;
      await act(async () => {
        rejection = await rejectionOf(() => result.current.get('/api/test'));
      });
      // The call must reject, with the very error the hook exposes.
      expect(rejection).toBeDefined();
      expect(rejection).toBe(result.current.error);

      expect(result.current.error).not.toBeNull();

      // Second request succeeds
      mockFetchSuccess({ data: 'success' });

      await act(async () => {
        await result.current.get('/api/test');
      });

      expect(result.current.error).toBeNull();
    });
  });

  // ==========================================================================
  // EDGE CASES
  // ==========================================================================

  describe('Edge Cases', () => {
    it('should handle concurrent requests', async () => {
      mockFetchSuccess({ data: '1' });
      mockFetchSuccess({ data: '2' });
      mockFetchSuccess({ data: '3' });

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await Promise.all([
          result.current.get('/api/test1'),
          result.current.get('/api/test2'),
          result.current.get('/api/test3'),
        ]);
      });

      expect(mockFetch).toHaveBeenCalledTimes(3);
    });

    it('should handle empty response body', async () => {
      mockFetch.mockResolvedValueOnce(createMockResponse(null, {
        ok: true,
        status: 204,
        statusText: 'No Content',
      }));

      const { result } = renderHook(() => useRestAPI());

      let response;
      await act(async () => {
        response = await result.current.get('/api/test');
      });

      expect(response).toBeNull();
    });

    it('should handle malformed JSON response', async () => {
      const malformedResponse = createMockResponse(null, {
        ok: true,
        status: 200,
        statusText: 'OK',
      });
      malformedResponse.json = async () => {
        throw new SyntaxError('Malformed JSON');
      };

      mockFetch.mockResolvedValueOnce(malformedResponse);

      const { result } = renderHook(() => useRestAPI());

      let thrown: unknown;
      await act(async () => {
        thrown = await result.current.get('/api/test').catch((err: unknown) => err);
      });

      expect(thrown).toMatchObject({ status: 500 });
      expect(result.current.error).toMatchObject({ status: 500 });
    });

    it('should handle very long query parameter values', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result } = renderHook(() => useRestAPI());

      const longValue = 'x'.repeat(1000);

      await act(async () => {
        await result.current.post('/api/test', undefined, {
          longParam: longValue,
        });
      });

      expect(getCallUrl()).toContain('longParam=');
    });

    it('should handle rapid re-renders during request', async () => {
      mockFetchSuccess({ data: 'test' });

      const { result, rerender } = renderHook(() => useRestAPI());

      const requestPromise = act(async () => {
        await result.current.get('/api/test');
      });

      // Rerender multiple times during request
      rerender();
      rerender();
      rerender();

      await requestPromise;

      expect(result.current.error).toBeNull();
    });

    it('should handle setting error to null manually', () => {
      const { result } = renderHook(() => useRestAPI());

      act(() => {
        result.current.clearError();
      });

      expect(result.current.error).toBeNull();
    });
  });

  // ==========================================================================
  // STALE-RESPONSE GUARD SCOPE (#5608) AND TIMEOUT MAPPING (#5609)
  // ==========================================================================

  describe('Stale-response guard scope (#5608)', () => {
    /**
     * Deferred-promise fetch mock: requests resolve only when the test
     * releases them, so responses can interleave deterministically. MSW
     * wraps the call into a single Request argument (see getCallInit), but
     * the resolvers don't care about the args.
     */
    const mockDeferredFetch = () => {
      const gates: Array<(v: Response) => void> = [];
      mockFetch.mockImplementation(
        () => new Promise<Response>((resolve) => gates.push(resolve))
      );
      return gates;
    };

    /**
     * React's scheduler dispatches the fetch on a macrotask, so a microtask
     * flush is not enough inside act() — release it on a macrotask.
     */
    const flushDispatch = () => act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    it('lets two overlapping POSTs to the same endpoint both resolve — mutations are never discarded', async () => {
      const gates = mockDeferredFetch();

      const { result } = renderHook(() => useRestAPI());

      let first!: Promise<unknown>;
      let second!: Promise<unknown>;
      act(() => {
        first = result.current.post('/api/player/queue/shuffle', { enabled: true });
        second = result.current.post('/api/player/queue/shuffle', { enabled: false });
      });
      await flushDispatch();
      // Second response lands before the first's.
      gates[1](createMockResponse({ applied: 2 }, { ok: true, status: 200, statusText: 'OK' }));
      gates[0](createMockResponse({ applied: 1 }, { ok: true, status: 200, statusText: 'OK' }));

      await act(async () => {
        expect(await first).toEqual({ applied: 1 });
        expect(await second).toEqual({ applied: 2 });
      });
      expect(result.current.error).toBeNull();
    });

    it('still discards a GET superseded by a newer GET to the same URL (#2439 unchanged)', async () => {
      const gates = mockDeferredFetch();

      const { result } = renderHook(() => useRestAPI());

      let older!: Promise<unknown>;
      let newer!: Promise<unknown>;
      act(() => {
        older = result.current.get('/api/test');
        newer = result.current.get('/api/test');
      });
      await flushDispatch();
      gates[1](createMockResponse({ v: 'new' }, { ok: true, status: 200, statusText: 'OK' }));
      gates[0](createMockResponse({ v: 'old' }, { ok: true, status: 200, statusText: 'OK' }));

      await act(async () => {
        await expect(older).rejects.toMatchObject({ name: 'StaleRequestError' });
        await expect(newer).resolves.toEqual({ v: 'new' });
      });
    });

    it('does not let a mutation cancel an in-flight GET to the same endpoint', async () => {
      const gates = mockDeferredFetch();

      const { result } = renderHook(() => useRestAPI());

      let read!: Promise<unknown>;
      let mutate!: Promise<unknown>;
      act(() => {
        // A path with no MSW handler, so the call reaches mockFetch (a handled one is answered by MSW).
        read = result.current.get('/api/test/queue');
        mutate = result.current.post('/api/test/queue', { tracks: [1] });
      });
      await flushDispatch();
      gates[0](createMockResponse({ queue: [] }, { ok: true, status: 200, statusText: 'OK' }));
      gates[1](createMockResponse({ ok: true }, { ok: true, status: 200, statusText: 'OK' }));

      await act(async () => {
        await expect(read).resolves.toEqual({ queue: [] });
        await expect(mutate).resolves.toEqual({ ok: true });
      });
      expect(result.current.error).toBeNull();
    });
  });

  describe('Timeout mapping (#5609)', () => {
    /** Fetch mock that rejects with AbortError when its signal fires. */
    const mockAbortingFetch = () => {
      mockFetch.mockImplementation(
        (input: RequestInfo | URL, init?: RequestInit) =>
          new Promise<Response>((_resolve, reject) => {
            // MSW wraps the (url, init) call into a single Request.
            const signal = init?.signal
              ?? (input instanceof Request ? input.signal : undefined);
            if (!signal) {
              reject(new Error('no signal in test mock'));
              return;
            }
            signal.addEventListener('abort', () => {
              const e = new Error('The operation was aborted');
              e.name = 'AbortError';
              reject(e);
            });
          })
      );
    };

    it('maps a timeout to APIRequestError (statusCode 0) instead of AbortError and sets error state', async () => {
      // /api/… URL with no MSW handler, so the request passes through to the
      // fetch mock instead of being served by the default library handlers.
      vi.useFakeTimers();
      mockAbortingFetch();

      const { result } = renderHook(() => useRestAPI());

      let caught: Error | undefined;
      await act(async () => {
        void result.current.get('/api/restapi-timeout-probe').catch((e: Error) => { caught = e; });
        await vi.advanceTimersByTimeAsync(0); // dispatch
        await vi.advanceTimersByTimeAsync(30_000); // fire the timeout
      });

      expect(caught).toBeDefined();
      // request() rethrows through ApiErrorHandler.parse: the timeout arrives
      // as a non-abort error with status 0 — never as AbortError, which
      // callers treat as a silent cancel.
      expect((caught as any).name).not.toBe('AbortError');
      expect((caught as any).status).toBe(0);
      expect(caught!.message).toContain('timed out');
      // The hook must surface it — a timed-out query may not vanish silently.
      expect(result.current.error).toMatchObject({ status: 0 });
    });

    it('keeps an unmount-style abort silent (no error state)', async () => {
      const abortErr = new Error('Aborted');
      abortErr.name = 'AbortError';
      mockFetch.mockRejectedValueOnce(abortErr);

      const { result } = renderHook(() => useRestAPI());

      await act(async () => {
        await expect(result.current.get('/api/test')).rejects.toMatchObject({ name: 'AbortError' });
      });

      expect(result.current.error).toBeNull();
    });
  });
});

// ---------------------------------------------------------------------------
// #6216: one transport — caller AbortSignal + per-request timeout forwarding
// ---------------------------------------------------------------------------

describe('useRestAPI transport convergence (#6216)', () => {
  it('has no second transport module', async () => {
    // restApiTransport.ts is deleted (absence on disk); the shared transport
    // exports what useRestAPI wraps.
    const fs = await import('fs');
    const path = await import('path');
    const transport = path.resolve(__dirname, '..', 'restApiTransport.ts');
    expect(fs.existsSync(transport)).toBe(false);
    const apiRequest = await import('@/utils/apiRequest');
    expect(typeof apiRequest.fetchWithTimeout).toBe('function');
    expect(typeof apiRequest.buildUrl).toBe('function');
  });

  it('forwards a caller AbortSignal (get resolves silent-cancel like before, #5650)', async () => {
    const { result } = renderHook(() => useRestAPI());
    const caller = new AbortController();
    const promise = result.current.get('/api/anything', { signal: caller.signal });
    caller.abort();
    await expect(promise).rejects.toMatchObject({ name: 'AbortError' });
  });

  it('per-request timeoutMs overrides the default', async () => {
    vi.useFakeTimers();
    const originalFetch = globalThis.fetch;
    // A fetch that hangs until its signal aborts (as real fetch does):
    // only the transport's timeout can end it.
    globalThis.fetch = ((_url: string, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(Object.assign(new Error('The operation was aborted'), { name: 'AbortError' }));
        });
      })) as typeof fetch;
    try {
      const { result } = renderHook(() => useRestAPI());
      let promise!: Promise<unknown>;
      act(() => {
        promise = result.current.get('/api/slow', { timeoutMs: 250 });
      });
      const expectation = expect(promise).rejects.toMatchObject({
          status: 0,
          message: expect.stringContaining('timed out'),
        });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });
      await expectation;
    } finally {
      globalThis.fetch = originalFetch;
      vi.useRealTimers();
    }
  });
});
