/**
 * REST API Error Types
 *
 * This file deliberately holds only the generic error shape and its
 * helpers — the one part of the original "REST API Types" contract real
 * code imports (useRestAPI.ts and the hooks/components built on it). Do not
 * grow request/response interfaces here ahead of consumers (#4398): the
 * services use ad-hoc inline shapes, and a types file nothing imports from
 * is dead weight.
 */

export interface ApiError {
  status: number;
  message: string;
  /**
   * Optional domain-specific error code (e.g. 'QUEUE_SET_ERROR', 'PLAY_ERROR').
   * Callers use this to disambiguate which user-facing flow failed.
   */
  code?: string;
  details?: Record<string, unknown>;
}

/** Type guard for ApiError — checks structural shape since ApiError is an interface */
export function isApiError(err: unknown): err is ApiError {
  return (
    typeof err === 'object' &&
    err !== null &&
    'status' in err &&
    'message' in err &&
    typeof (err as ApiError).status === 'number' &&
    typeof (err as ApiError).message === 'string'
  );
}

export class ApiErrorHandler {
  static parse(error: unknown): ApiError {
    if (error instanceof Error) {
      // useRestAPI attaches the real status as `.status` so the message can be
      // the backend's `detail` text instead of 'HTTP nnn: ...' (#4831).
      // `utils/apiRequest.ts`'s APIRequestError carries the identical
      // information under `.statusCode` instead (#4643) — a naming mismatch
      // between the app's two HTTP transports that meant this method quietly
      // fell through to the 500 default for every APIRequestError, regardless
      // of the real status, until this branch checked for it explicitly.
      // The message text is never parsed for a status: every HTTP thrower
      // (`utils/httpError.ts`, APIRequestError) attaches one (#6689).
      const attached = (error as { status?: unknown; statusCode?: unknown }).status
        ?? (error as { statusCode?: unknown }).statusCode;
      if (typeof attached === 'number') {
        return { status: attached, message: error.message };
      }
      return { status: 500, message: error.message };
    }

    if (isApiError(error)) {
      return error;
    }

    return {
      status: 500,
      message: 'Unknown error',
      details: { raw: String(error) },
    };
  }

  /**
   * #3594: like parse() but lets the caller stamp on a domain-specific
   * `code` so existing per-hook code-strings stay observable.
   */
  static parseWithCode(error: unknown, code: string): ApiError {
    return { ...ApiErrorHandler.parse(error), code };
  }

  static isNetworkError(error: ApiError): boolean {
    return error.status === 0 || error.status >= 500;
  }

  static isClientError(error: ApiError): boolean {
    return error.status >= 400 && error.status < 500;
  }

  static isNotFound(error: ApiError): boolean {
    return error.status === 404;
  }

  static isUnauthorized(error: ApiError): boolean {
    return error.status === 401 || error.status === 403;
  }

  static isValidationError(error: ApiError): boolean {
    return error.status === 422;
  }
}

/** `GET /api/cache/stats`: returned bare, with no success envelope (#4440). */
export interface CacheStats {
  tier1: {
    chunks: number;
    size_mb: number;
    hits: number;
    misses: number;
    hit_rate: number;
  };
  tier2: {
    chunks: number;
    size_mb: number;
    hits: number;
    misses: number;
    hit_rate: number;
  };
  overall: {
    total_chunks: number;
    total_size_mb: number;
    total_hits: number;
    total_misses: number;
    overall_hit_rate: number;
    tracks_cached: number;
  };
  tracks: Record<string, {
    track_id: number;
    completion_percent: number;
    fully_cached: boolean;
  }>;
}

/**
 * Cache health response
 */
export interface CacheHealth {
  healthy: boolean;
  tier1_size_mb: number;
  tier1_healthy: boolean;
  tier2_size_mb: number;
  tier2_healthy: boolean;
  total_size_mb: number;
  memory_healthy: boolean;
  tier1_hit_rate: number;
  overall_hit_rate: number;
  /** Optional: the /api/cache/health endpoint does not currently emit this (#4440). */
  timestamp?: string;
}
