/**
 * API Request Utility — the app's HTTP transport
 *
 * Centralized fetch wrapper that handles:
 * - Consistent error handling across all services
 * - Error message extraction from response
 * - Standard request headers
 * - Timeout via AbortController, with a caller signal forwarded alongside
 * - Optional runtime shape validation at the boundary (`validate`, #4607)
 *
 * ## The single transport (#4693)
 *
 * This module is the app's only transport, so timeout, retry and error
 * normalisation each have one implementation (#4442, #4467). Cache telemetry
 * types live in `types/api.ts`, the shape guards in `api/responseGuards.ts`.
 * `hooks/api/useRestAPI.ts` holds only the React surface — loading/error
 * state, per-hook AbortControllers, stale-request filtering — as a thin
 * wrapper over the `fetchWithTimeout` / `buildUrl` exported here, with no
 * fetch logic of its own (#6216).
 *
 * Do not add a second transport. New endpoints go through this module, or
 * through `useRestAPI` when a component needs the React state surface.
 */

import { getApiUrl } from '@/config/api';
import { isAbortError } from '@/utils/errorGuards';
import { readHttpErrorBody } from '@/utils/httpError';
import { DEFAULT_TIMEOUT_MS, APIRequestError, type RequestOptions } from './apiRequestTypes';

export { DEFAULT_TIMEOUT_MS, APIRequestError, type RequestOptions } from './apiRequestTypes';

// null/undefined entries are skipped — the useRestAPI param-filtering
// contract (#5640). Values must be primitive.
export type QueryParams = Record<string, string | number | boolean | null | undefined>;

/**
 * Absolute-URL passthrough, otherwise getApiUrl (slash-normalising
 * API_BASE_URL join), with query params appended in insertion order. The one
 * URL builder for apiRequest (params go in the endpoint) and useRestAPI's
 * queryParams (#6216, #6459; replaces restApiTransport.buildUrl).
 */
export function buildUrl(endpoint: string, queryParams?: QueryParams): string {
  let url = endpoint.startsWith('http') ? endpoint : getApiUrl(endpoint);
  if (queryParams && Object.keys(queryParams).length > 0) {
    const params = new URLSearchParams();
    Object.entries(queryParams).forEach(([key, value]) => {
      if (value !== null && value !== undefined) {
        params.append(key, String(value));
      }
    });
    url += `?${params.toString()}`;
  }
  return url;
}

/** Keep the deadline and caller cancellation active until the body is consumed. */
export async function fetchWithTimeout<T>(
  url: string,
  init: RequestInit,
  timeoutMs: number,
  callerSignal: AbortSignal | undefined,
  consume: (response: Response) => Promise<T>
): Promise<T> {
  const caller = callerSignal ?? init.signal;
  const controller = new AbortController();
  const abort = () => controller.abort();
  const timer = timeoutMs > 0 ? setTimeout(() => controller.abort(
    new APIRequestError(`Request timed out after ${timeoutMs}ms`, 0)
  ), timeoutMs) : undefined;
  const { signal } = controller;
  if (caller?.aborted) abort();
  else caller?.addEventListener('abort', abort, { once: true });

  // A custom body reader may ignore the fetch signal or swallow AbortError.
  let rejectAbort: () => void;
  const cancelled = new Promise<never>((_, reject) => {
    rejectAbort = () => reject(signal.reason);
    signal.addEventListener('abort', rejectAbort, { once: true });
  });
  try {
    signal.throwIfAborted();
    const response = await Promise.race([fetch(url, { ...init, signal }), cancelled]);
    signal.throwIfAborted();
    const result = await Promise.race([consume(response), cancelled]);
    signal.throwIfAborted();
    return result;
  } catch (error) {
    signal.throwIfAborted();
    throw error;
  } finally {
    clearTimeout(timer);
    signal.removeEventListener('abort', rejectAbort!);
    caller?.removeEventListener('abort', abort);
  }
}

/**
 * Make an API request with consistent error handling
 *
 * @param endpoint API endpoint (e.g., '/playlists', '/player/queue')
 * @param options Fetch options (method, headers, body, etc.)
 * @returns Parsed JSON response
 * @throws APIRequestError on network or API errors
 *
 * @example
 * const playlists = await apiRequest('/playlists');
 * await apiRequest('/playlists/1', { method: 'DELETE' });
 */
export async function apiRequest<T = unknown>(
  endpoint: string,
  options: RequestOptions<T> = {}
): Promise<T> {
  const url = buildUrl(endpoint);
  const { body, headers = {}, signal, timeoutMs = DEFAULT_TIMEOUT_MS, validate, ...fetchOptions } = options;

  // Prepare request headers
  const requestHeaders: HeadersInit = {
    'Content-Type': 'application/json',
    ...headers,
  };

  // Prepare request body
  const fetchBody = body ? JSON.stringify(body) : undefined;

  try {
    return await fetchWithTimeout<T>(
      url,
      {
        ...fetchOptions,
        headers: requestHeaders,
        body: fetchBody,
      },
      timeoutMs,
      signal,
      async (response) => {
    // Handle successful responses
        if (response.ok) {
          // Some endpoints return 204 No Content
          if (response.status === 204) {
            // No body to check — the guard must not run here (#4607).
            return undefined as T;
          }

          let parsed: unknown;
          try {
            parsed = await response.json();
          } catch (parseError) {
            // A caller abort while the body streams is still an abort/transport case.
            if (isAbortError(parseError)) {
              throw parseError;
            }
            // The server DID answer: an empty or non-JSON 2xx body is not a transport
            // failure. Reporting it as status 0 ("Network error") made queryRetry
            // retry it and the UI say "Failed to connect" (#6065). It carries the
            // real status, so the "anything but 0/408/429/5xx is not retryable"
            // rule applies.
            throw new APIRequestError(
              `Invalid response body from ${endpoint}`,
              response.status,
              'The server answered with a body that is not valid JSON.'
            );
          }

          // Runtime shape check at the boundary, when the caller supplied one.
          // Turns silent field drift into a loud, located failure (#4607).
          if (validate) {
            if (!validate(parsed)) {
              throw new APIRequestError(
                `Unexpected response shape from ${endpoint}`,
                response.status,
                'The server response did not match the expected shape. This usually ' +
                  'means the backend contract changed and the frontend types are stale.'
              );
            }
            // The guard's predicate narrows the body to the call's `T` — no cast
            // needed (#5637).
            return parsed;
          }

          // No guard: the compile-time-only contract pre-dating #4607. The `as T`
          // here is exactly what a `validate` guard is the antidote for.
          return parsed as T;
        }

        // Handle error responses
        const { detail: errorDetail, parsed } = await readHttpErrorBody(response);
        const errorMessage = errorDetail
          ?? (parsed ? `Request failed with status ${response.status}` : `${response.status} ${response.statusText}`);

        throw new APIRequestError(errorMessage, response.status, errorDetail);
      }
    );
  } catch (error) {
    // A caller abort (unmount, supersession) is not a failure: reject with an AbortError callers never toast
    // (#5653). fetchWithTimeout stops following the caller once headers arrive, so a request cancelled
    // mid-body still finishes and would throw a status-bearing error; the signal decides (#6450).
    if (signal?.aborted || isAbortError(error)) {
      throw isAbortError(error) ? error : new DOMException('The request was aborted.', 'AbortError');
    }
    if (error instanceof APIRequestError) {
      throw error;
    }

    const message = error instanceof Error ? error.message : 'Unknown error';
    throw new APIRequestError(`Network error: ${message}`, 0, message);
  }
}

/**
 * Make a GET request
 * @example const data = await get('/playlists');
 */
export async function get<T = unknown>(endpoint: string, options?: RequestOptions<T>): Promise<T> {
  return apiRequest<T>(endpoint, { ...options, method: 'GET' });
}

/**
 * GET that resolves `null` when the endpoint answers 404, rejects otherwise.
 *
 * The "404 means not-ready/absent, everything else is an error" pattern was
 * copy-pasted per hook (#4847 fixed the track copy, #5122 the album copy a
 * month later — the copies had diverged). One expected-non-error status is a
 * transport concern, so the mapping lives here (#6221): a fetcher is now a
 * one-liner and cannot drift back to swallowing 5xx/network errors into
 * `null`.
 *
 * @example const fp = await getOrNullOn404<TrackFingerprintResponse>(`/api/tracks/${id}/fingerprint`);
 */
export async function getOrNullOn404<T>(
  endpoint: string,
  options?: RequestOptions<T>
): Promise<T | null> {
  try {
    return await get<T>(endpoint, options);
  } catch (err) {
    if (err instanceof APIRequestError && err.statusCode === 404) {
      return null;
    }
    throw err;
  }
}

/**
 * Make a POST request
 * @example await post('/playlists', { name: 'My Playlist' });
 */
export async function post<T = unknown>(
  endpoint: string,
  body?: Record<string, unknown>,
  options?: RequestOptions<T>
): Promise<T> {
  return apiRequest<T>(endpoint, { ...options, method: 'POST', body });
}

/**
 * Make a PUT request
 * @example await put('/playlists/1', { name: 'Updated' });
 */
export async function put<T = unknown>(
  endpoint: string,
  body?: Record<string, unknown>,
  options?: RequestOptions<T>
): Promise<T> {
  return apiRequest<T>(endpoint, { ...options, method: 'PUT', body });
}

/**
 * Make a PATCH request
 * @example await patch('/playlists/1', { name: 'Updated' });
 */
export async function patch<T = unknown>(
  endpoint: string,
  body?: Record<string, unknown>,
  options?: RequestOptions<T>
): Promise<T> {
  return apiRequest<T>(endpoint, { ...options, method: 'PATCH', body });
}

/**
 * Make a DELETE request
 * @example await del('/playlists/1');
 */
export async function del<T = unknown>(endpoint: string, options?: RequestOptions<T>): Promise<T> {
  return apiRequest<T>(endpoint, { ...options, method: 'DELETE' });
}
