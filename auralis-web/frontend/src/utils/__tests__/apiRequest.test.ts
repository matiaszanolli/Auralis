/**
 * apiRequest Utility Tests (#4452)
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * Direct coverage for the shared HTTP client used by every service. Every
 * service test mocks `@/utils/apiRequest` wholesale, so before this file the
 * real 204 short-circuit, error-body extraction, non-JSON fallback and
 * `APIRequestError` wrapping never executed under test.
 *
 * These tests drive the REAL `apiRequest()` against a mocked `global.fetch`,
 * covering the five branches: 200/JSON, 204 No Content, 4xx with a JSON error
 * body, 4xx with a non-JSON body, and a network-level reject.
 *
 * WIRING: this file intentionally does NOT `vi.mock('@/utils/apiRequest')` —
 * the module under test must be the real implementation.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { apiRequest, get, post, del, getOrNullOn404, APIRequestError } from '../apiRequest';
import { isRetryableError } from '../queryRetry';
import { isAbortError } from '../errorGuards';

// ----------------------------------------------------------------------------
// Fetch mocking helpers
// ----------------------------------------------------------------------------

/** Build a minimal Response-like object for the happy/error paths. */
function makeResponse(init: {
  ok: boolean;
  status: number;
  statusText?: string;
  json?: () => Promise<unknown>;
}): Response {
  return {
    ok: init.ok,
    status: init.status,
    statusText: init.statusText ?? '',
    json: init.json ?? (async () => ({})),
  } as unknown as Response;
}

describe('apiRequest (#4452)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  const mockedFetch = () => vi.mocked(globalThis.fetch);

  // --------------------------------------------------------------------------
  // 1. 200 / JSON — parsed body is returned
  // --------------------------------------------------------------------------

  it('returns the parsed JSON body on a 200 response', async () => {
    const payload = { id: 1, name: 'Track' };
    mockedFetch().mockResolvedValue(
      makeResponse({ ok: true, status: 200, json: async () => payload })
    );

    const result = await apiRequest<typeof payload>('/library/tracks/1');

    expect(result).toEqual(payload);
    // Default headers + JSON content type are applied.
    const [, options] = mockedFetch().mock.calls[0];
    expect(options?.headers).toMatchObject({ 'Content-Type': 'application/json' });
  });

  it('serialises a body object and sets the method via post()', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({ ok: true, status: 200, json: async () => ({ ok: true }) })
    );

    await post('/playlists', { name: 'My Playlist' });

    const [, options] = mockedFetch().mock.calls[0];
    expect(options?.method).toBe('POST');
    expect(options?.body).toBe(JSON.stringify({ name: 'My Playlist' }));
  });

  // --------------------------------------------------------------------------
  // 2. 204 No Content — short-circuits before json()
  // --------------------------------------------------------------------------

  it('returns undefined on a 204 without calling response.json()', async () => {
    const json = vi.fn(async () => ({ shouldNotBeRead: true }));
    mockedFetch().mockResolvedValue(makeResponse({ ok: true, status: 204, json }));

    const result = await del('/playlists/1');

    expect(result).toBeUndefined();
    expect(json).not.toHaveBeenCalled();
  });

  // --------------------------------------------------------------------------
  // 3. 4xx with a JSON error body — detail/message extraction
  // --------------------------------------------------------------------------

  it('throws APIRequestError with the extracted detail on a 4xx JSON body', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: false,
        status: 404,
        statusText: 'Not Found',
        json: async () => ({ detail: 'Playlist not found' }),
      })
    );

    await expect(get('/playlists/999')).rejects.toMatchObject({
      name: 'APIRequestError',
      message: 'Playlist not found',
      statusCode: 404,
      detail: 'Playlist not found',
    });
  });

  it('falls back to the `message` field when `detail` is absent', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: false,
        status: 422,
        json: async () => ({ message: 'Validation failed' }),
      })
    );

    await expect(apiRequest('/x')).rejects.toMatchObject({
      message: 'Validation failed',
      statusCode: 422,
    });
  });

  // --------------------------------------------------------------------------
  // 4. 4xx with a non-JSON body — status/statusText fallback
  // --------------------------------------------------------------------------

  it('falls back to "<status> <statusText>" when the error body is not JSON', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: false,
        status: 500,
        statusText: 'Internal Server Error',
        json: async () => {
          throw new SyntaxError('Unexpected token < in JSON');
        },
      })
    );

    await expect(apiRequest('/boom')).rejects.toMatchObject({
      name: 'APIRequestError',
      message: '500 Internal Server Error',
      statusCode: 500,
      detail: undefined,
    });
  });

  // --------------------------------------------------------------------------
  // 5. Network-level reject — wrapped as APIRequestError(status 0)
  // --------------------------------------------------------------------------

  it('wraps a network-level fetch reject as an APIRequestError with status 0', async () => {
    mockedFetch().mockRejectedValue(new TypeError('Failed to fetch'));

    const error = (await apiRequest('/offline').catch((e) => e)) as APIRequestError;

    expect(error).toBeInstanceOf(APIRequestError);
    expect(error.message).toBe('Network error: Failed to fetch');
    expect(error.statusCode).toBe(0);
    expect(error.detail).toBe('Failed to fetch');
  });

  // A 2xx whose body is not JSON is a response, not a transport failure (#6065).
  it('reports a malformed 2xx body with the real status, not as a status-0 network error', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: true,
        status: 200,
        json: async () => {
          throw new SyntaxError('Unexpected token < in JSON at position 0');
        },
      })
    );

    const error = (await apiRequest('/html-error-page').catch((e) => e)) as APIRequestError;

    expect(error).toBeInstanceOf(APIRequestError);
    expect(error.statusCode).toBe(200);
    expect(error.message).toBe('Invalid response body from /html-error-page');
    expect(error.message).not.toMatch(/network/i);
  });

  it('does not retry a malformed 2xx body (it is not a transport failure)', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: true,
        status: 200,
        json: async () => {
          throw new SyntaxError('Unexpected end of JSON input');
        },
      })
    );

    const error = (await apiRequest('/empty').catch((e) => e)) as Error;

    expect(isRetryableError(error)).toBe(false);
  });

  it('rethrows a body read aborted by the caller as the AbortError (#5653)', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: true,
        status: 200,
        json: async () => {
          throw new DOMException('aborted', 'AbortError');
        },
      })
    );

    const error = await apiRequest('/aborted').catch((e) => e);

    expect(isAbortError(error)).toBe(true);
    expect(error).not.toBeInstanceOf(APIRequestError);
  });

  it('never treats a cancelled request as retryable (#5653)', () => {
    expect(isRetryableError(new DOMException('The operation was aborted.', 'AbortError'))).toBe(false);
  });

  it('does not double-wrap an APIRequestError raised in the try block', async () => {
    // A 4xx path throws APIRequestError inside the try; the outer catch must
    // re-throw it unchanged rather than re-wrapping it as a network error.
    mockedFetch().mockResolvedValue(
      makeResponse({
        ok: false,
        status: 403,
        json: async () => ({ detail: 'Forbidden' }),
      })
    );

    const error = (await apiRequest('/secret').catch((e) => e)) as APIRequestError;

    expect(error).toBeInstanceOf(APIRequestError);
    expect(error.statusCode).toBe(403);
    expect(error.message).toBe('Forbidden');
  });
});

// ----------------------------------------------------------------------------
// Request timeout (#4442)
// ----------------------------------------------------------------------------

describe('apiRequest timeout (#4442)', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it.each([200, 503])('times out reading the body after status %i', async (status) => {
    const json = vi.fn(() => new Promise<never>(() => {}));
    vi.mocked(fetch).mockResolvedValue(makeResponse({ ok: status === 200, status, json }));
    const controller = new AbortController();
    const removed = vi.spyOn(controller.signal, 'removeEventListener');
    const result = apiRequest('/slow', { timeoutMs: 200, signal: controller.signal }).catch(e => e);
    await vi.advanceTimersByTimeAsync(200);
    expect(json).toHaveBeenCalledOnce();
    expect(await result).toMatchObject({ statusCode: 0, message: 'Request timed out after 200ms' });
    expect(removed).toHaveBeenCalledWith('abort', expect.any(Function));
    expect(vi.getTimerCount()).toBe(0);
  });

  it('does not publish a success body after caller cancellation', async () => {
    const controller = new AbortController();
    const json = vi.fn(async () => { controller.abort(); return { stale: true }; });
    vi.mocked(fetch).mockResolvedValue(makeResponse({ ok: true, status: 200, json }));
    await expect(apiRequest('/slow', { signal: controller.signal })).rejects.toMatchObject({ name: 'AbortError' });
    expect(json).toHaveBeenCalledOnce();
    expect(vi.getTimerCount()).toBe(0);
  });

  /** A fetch that hangs until its AbortSignal fires, then rejects like the platform does. */
  function hangingFetch() {
    return vi
      .mocked(globalThis.fetch)
      .mockImplementation(
        (_url, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () =>
              reject(new DOMException('The operation was aborted.', 'AbortError'))
            );
          }) as Promise<Response>
      );
  }

  it('aborts and rejects after the internal timeout when fetch never resolves', async () => {
    hangingFetch();

    const promise = apiRequest('/slow', { timeoutMs: 5000 });
    // Attach a catch synchronously so the rejection is never unhandled.
    const settled = promise.catch((e) => e as APIRequestError);

    await vi.advanceTimersByTimeAsync(5000);

    const error = (await settled) as APIRequestError;
    expect(error).toBeInstanceOf(APIRequestError);
    expect(error.statusCode).toBe(0);
    expect(error.message).toMatch(/timed out/i);
  });

  it('does not reject before the timeout elapses', async () => {
    hangingFetch();

    let settled = false;
    const promise = apiRequest('/slow', { timeoutMs: 5000 });
    promise.then(
      () => { settled = true; },
      () => { settled = true; }
    );

    await vi.advanceTimersByTimeAsync(4999);
    expect(settled).toBe(false);

    // Drain the pending request so it doesn't leak into the next test.
    await vi.advanceTimersByTimeAsync(1);
    await promise.catch(() => undefined);
  });

  it('composes a caller-supplied signal: an early caller abort wins over the timeout', async () => {
    hangingFetch();
    const controller = new AbortController();

    const settled = apiRequest('/slow', {
      timeoutMs: 30000,
      signal: controller.signal,
    }).catch((e) => e);

    controller.abort();
    await vi.advanceTimersByTimeAsync(0);

    const error = await settled;
    // A caller abort is rethrown untouched (#5653): recognised by isAbortError, never a
    // 'Network error' toast and never the timeout message.
    expect(isAbortError(error)).toBe(true);
    expect(error).not.toBeInstanceOf(APIRequestError);
  });
});

// ----------------------------------------------------------------------------
// getOrNullOn404 (#6221) — the one shared "404 means null" mapping
// ----------------------------------------------------------------------------

describe('getOrNullOn404 (#6221)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  const mockedFetch = () => vi.mocked(globalThis.fetch);

  it('resolves null on a 404', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({ ok: false, status: 404, statusText: 'Not Found' })
    );
    await expect(getOrNullOn404('/api/tracks/1/fingerprint')).resolves.toBeNull();
  });

  it('returns the parsed body on a 200', async () => {
    const payload = { id: 1 };
    mockedFetch().mockResolvedValue(
      makeResponse({ ok: true, status: 200, json: async () => payload })
    );
    await expect(getOrNullOn404('/api/tracks/1/fingerprint')).resolves.toEqual(payload);
  });

  it('rejects on a 500 instead of swallowing it to null', async () => {
    mockedFetch().mockResolvedValue(
      makeResponse({ ok: false, status: 500, statusText: 'Internal Server Error' })
    );
    // The #4847/#5122 failure mode was every non-2xx becoming null; only 404 maps.
    await expect(getOrNullOn404('/api/tracks/1/fingerprint')).rejects.toBeInstanceOf(APIRequestError);
  });

  it('rejects on a network-level failure', async () => {
    mockedFetch().mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(getOrNullOn404('/api/tracks/1/fingerprint')).rejects.toBeInstanceOf(APIRequestError);
  });
});
