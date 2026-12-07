import type {
  AnalyticsFilterParams,
  CompaniesResponse,
  DataQualityResponse,
  FiltersMetadataResponse,
  LocationsResponse,
  OverviewResponse,
  SkillDetailResponse,
  SkillsListResponse,
} from '../types/analytics';

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
).replace(/\/+$/, '');

function parsePositiveIntEnv(raw: string | undefined, fallback: number): number {
  if (!raw) return fallback;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed > 0 ? Math.floor(parsed) : fallback;
}

function parseRetryDelaysEnv(raw: string | undefined, fallback: number[]): number[] {
  if (!raw) return [...fallback];
  const parsed = raw
    .split(',')
    .map((part) => Number(part.trim()))
    .filter((n) => Number.isFinite(n) && n >= 0);
  return parsed.length > 0 ? parsed : [...fallback];
}

export const DEFAULT_RETRY_DELAYS_MS = [2000, 5000, 10000];
export const TIMEOUT_USER_MESSAGE =
  'The analytics service took too long to respond. Please try again.';

export const API_CONFIG = {
  /** Tolerates Render Free cold-start wake-up (~60-90s) without premature abort. */
  defaultTimeoutMs: parsePositiveIntEnv(import.meta.env.VITE_API_TIMEOUT_MS, 70000),
  coldStartTimeoutMs: parsePositiveIntEnv(import.meta.env.VITE_API_COLD_START_TIMEOUT_MS, 90000),
  /** Total elapsed-time budget across initial attempt and all retries. */
  totalTimeoutMs: parsePositiveIntEnv(import.meta.env.VITE_API_TOTAL_TIMEOUT_MS, 100000),
  retryDelaysMs: parseRetryDelaysEnv(
    import.meta.env.VITE_API_RETRY_DELAYS_MS,
    DEFAULT_RETRY_DELAYS_MS
  ),
};

const RETRYABLE_HTTP_STATUSES = new Set([502, 503, 504]);
const IDEMPOTENT_METHODS = new Set(['GET', 'HEAD']);

export interface HealthCheckResponse {
  status: string;
}

export interface DatabaseHealthResponse {
  status: string;
  database: string;
}

export interface RetryAttemptInfo {
  attempt: number;
  maxRetries: number;
  delayMs: number;
  reason: 'network' | 'timeout' | 'http_status';
  status?: number;
}

export interface RequestOptions {
  method?: 'GET' | 'HEAD' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  signal?: AbortSignal;
  timeoutMs?: number;
  totalTimeoutMs?: number;
  retryDelaysMs?: number[];
  maxRetries?: number;
  deduplicate?: boolean;
  onRetry?: (info: RetryAttemptInfo) => void;
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly userMessage: string;
  readonly isTransient: boolean;

  constructor(
    status: number,
    detail: string,
    options?: { userMessage?: string; isTransient?: boolean }
  ) {
    const friendly = options?.userMessage || toUserFriendlyMessage(status, detail);
    super(friendly);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.userMessage = friendly;
    this.isTransient =
      options?.isTransient ?? (status === 0 || RETRYABLE_HTTP_STATUSES.has(status));
  }
}

function toUserFriendlyMessage(status: number, detail?: string): string {
  if (status === 0 || RETRYABLE_HTTP_STATUSES.has(status)) {
    return "We're temporarily unable to reach the analytics service. Please try again.";
  }
  if (status === 404) {
    return detail || 'No matching analytics snapshot or resource was found.';
  }
  if (status === 422 || status === 400) {
    return 'Some filter parameters could not be applied. Please review your selections and try again.';
  }
  if (status >= 500) {
    return "We're temporarily unable to load analytics right now. Please try again shortly.";
  }
  return detail || 'Unable to complete the analytics request. Please try again.';
}

function createAbortError(): DOMException {
  return new DOMException('The operation was aborted.', 'AbortError');
}

export function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === 'AbortError') ||
    (err instanceof Error && err.name === 'AbortError')
  );
}

function sleepWithSignal(ms: number, signal?: AbortSignal): Promise<void> {
  if (ms <= 0) {
    return signal?.aborted ? Promise.reject(createAbortError()) : Promise.resolve();
  }
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(createAbortError());
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(createAbortError());
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

function buildQueryString(params: Record<string, string | number | undefined | null>): string {
  const searchParams = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      searchParams.set(key, String(value));
    }
  });
  const query = searchParams.toString();
  return query ? `?${query}` : '';
}

interface InflightEntry {
  promise: Promise<unknown>;
  controller: AbortController;
  subscribers: Set<symbol>;
}

const inflightGetRequests = new Map<string, InflightEntry>();

/** Exposed for testing cleanup. */
export function clearInflightRequests(): void {
  inflightGetRequests.clear();
}

async function executeWithTimeoutAndRetry<T>(
  path: string,
  options: RequestOptions,
  upstreamSignal: AbortSignal
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const isIdempotent = IDEMPOTENT_METHODS.has(method);
  const configuredDelays = options.retryDelaysMs ?? API_CONFIG.retryDelaysMs;
  const maxRetries = isIdempotent
    ? Math.max(0, options.maxRetries ?? configuredDelays.length)
    : 0;
  const timeoutMs = options.timeoutMs ?? API_CONFIG.defaultTimeoutMs;
  const totalTimeoutMs = Math.max(1, options.totalTimeoutMs ?? API_CONFIG.totalTimeoutMs);
  const startedAt = Date.now();

  let attempt = 0;

  while (true) {
    if (upstreamSignal.aborted) {
      throw createAbortError();
    }

    const elapsedBeforeAttempt = Date.now() - startedAt;
    const remainingTotalMs = totalTimeoutMs - elapsedBeforeAttempt;
    if (remainingTotalMs <= 0) {
      throw new ApiError(0, `Total request deadline exceeded after ${totalTimeoutMs}ms`, {
        userMessage: TIMEOUT_USER_MESSAGE,
        isTransient: true,
      });
    }

    const effectiveAttemptTimeoutMs = Math.max(1, Math.min(timeoutMs, remainingTotalMs));
    const attemptController = new AbortController();
    let timedOut = false;

    const onUpstreamAbort = () => {
      attemptController.abort();
    };
    upstreamSignal.addEventListener('abort', onUpstreamAbort, { once: true });

    const timeoutHandle = setTimeout(() => {
      timedOut = true;
      attemptController.abort();
    }, effectiveAttemptTimeoutMs);

    try {
      const response = await fetch(`${API_BASE_URL}${path}`, {
        method,
        headers: { Accept: 'application/json' },
        signal: attemptController.signal,
      });

      clearTimeout(timeoutHandle);
      upstreamSignal.removeEventListener('abort', onUpstreamAbort);

      if (response.ok) {
        return (await response.json()) as T;
      }

      let detail = `Request failed with status ${response.status}`;
      try {
        const body = (await response.json()) as { detail?: string };
        if (body?.detail) {
          detail = body.detail;
        }
      } catch {
        // Ignore non-JSON error bodies (e.g., proxy HTML 502/504 pages)
      }

      if (isIdempotent && RETRYABLE_HTTP_STATUSES.has(response.status) && attempt < maxRetries) {
        const delayMs = configuredDelays[attempt] ?? configuredDelays[configuredDelays.length - 1] ?? 2000;
        const remainingAfterFailure = totalTimeoutMs - (Date.now() - startedAt);
        if (remainingAfterFailure <= 0 || delayMs >= remainingAfterFailure) {
          throw new ApiError(0, `Total request deadline exceeded after ${totalTimeoutMs}ms`, {
            userMessage: TIMEOUT_USER_MESSAGE,
            isTransient: true,
          });
        }
        attempt += 1;
        options.onRetry?.({
          attempt,
          maxRetries,
          delayMs,
          reason: 'http_status',
          status: response.status,
        });
        await sleepWithSignal(delayMs, upstreamSignal);
        continue;
      }

      throw new ApiError(response.status, detail);
    } catch (err) {
      clearTimeout(timeoutHandle);
      upstreamSignal.removeEventListener('abort', onUpstreamAbort);

      // Respect explicit caller cancellation immediately without retrying
      if (upstreamSignal.aborted) {
        throw createAbortError();
      }

      if (err instanceof ApiError) {
        throw err;
      }

      const reason: 'timeout' | 'network' = timedOut || isAbortError(err) ? 'timeout' : 'network';
      if (isIdempotent && attempt < maxRetries) {
        const delayMs = configuredDelays[attempt] ?? configuredDelays[configuredDelays.length - 1] ?? 2000;
        const remainingAfterFailure = totalTimeoutMs - (Date.now() - startedAt);
        if (remainingAfterFailure <= 0 || delayMs >= remainingAfterFailure) {
          throw new ApiError(0, `Total request deadline exceeded after ${totalTimeoutMs}ms`, {
            userMessage: TIMEOUT_USER_MESSAGE,
            isTransient: true,
          });
        }
        attempt += 1;
        options.onRetry?.({
          attempt,
          maxRetries,
          delayMs,
          reason,
        });
        await sleepWithSignal(delayMs, upstreamSignal);
        continue;
      }

      throw new ApiError(
        0,
        reason === 'timeout'
          ? `Request timed out after ${effectiveAttemptTimeoutMs}ms`
          : 'Network failure while reaching analytics service.',
        {
          userMessage:
            reason === 'timeout'
              ? TIMEOUT_USER_MESSAGE
              : "We're temporarily unable to reach the analytics service. Please try again.",
          isTransient: true,
        }
      );
    }
  }
}

/**
 * Execute an HTTP JSON request with timeout, idempotent exponential backoff retry,
 * caller-isolated AbortController cancellation, and safe GET deduplication.
 */
export async function fetchJson<T>(
  path: string,
  signalOrOptions?: AbortSignal | RequestOptions
): Promise<T> {
  const options: RequestOptions =
    signalOrOptions instanceof AbortSignal
      ? { signal: signalOrOptions }
      : signalOrOptions || {};

  const method = (options.method || 'GET').toUpperCase();
  const callerSignal = options.signal;

  if (callerSignal?.aborted) {
    throw createAbortError();
  }

  const shouldDeduplicate = method === 'GET' && options.deduplicate !== false;
  const dedupKey = `${method}:${API_BASE_URL}${path}`;

  if (!shouldDeduplicate) {
    const localController = new AbortController();
    const onAbort = () => localController.abort();
    callerSignal?.addEventListener('abort', onAbort, { once: true });
    try {
      return await executeWithTimeoutAndRetry<T>(path, options, localController.signal);
    } finally {
      callerSignal?.removeEventListener('abort', onAbort);
    }
  }

  let entry = inflightGetRequests.get(dedupKey);
  if (!entry) {
    const controller = new AbortController();
    const subscribers = new Set<symbol>();
    const promise = executeWithTimeoutAndRetry<T>(path, options, controller.signal).finally(() => {
      if (inflightGetRequests.get(dedupKey) === entry) {
        inflightGetRequests.delete(dedupKey);
      }
    });
    entry = { promise, controller, subscribers };
    inflightGetRequests.set(dedupKey, entry);
  }

  const subscriberId = Symbol('subscriber');
  entry.subscribers.add(subscriberId);

  return new Promise<T>((resolve, reject) => {
    const onCallerAbort = () => {
      if (entry && entry.subscribers.delete(subscriberId) && entry.subscribers.size === 0) {
        entry.controller.abort();
        if (inflightGetRequests.get(dedupKey) === entry) {
          inflightGetRequests.delete(dedupKey);
        }
      }
      reject(createAbortError());
    };

    callerSignal?.addEventListener('abort', onCallerAbort, { once: true });

    (entry.promise as Promise<T>).then(
      (value) => {
        callerSignal?.removeEventListener('abort', onCallerAbort);
        entry?.subscribers.delete(subscriberId);
        if (!callerSignal?.aborted) {
          resolve(value);
        }
      },
      (err) => {
        callerSignal?.removeEventListener('abort', onCallerAbort);
        entry?.subscribers.delete(subscriberId);
        if (!callerSignal?.aborted) {
          reject(err);
        }
      }
    );
  });
}

export const analyticsApi = {
  checkHealth(
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<HealthCheckResponse> {
    return fetchJson<HealthCheckResponse>('/healthz', {
      ...options,
      method: 'GET',
      signal,
      timeoutMs: options?.timeoutMs ?? API_CONFIG.coldStartTimeoutMs,
    });
  },

  checkDatabaseHealth(
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<DatabaseHealthResponse> {
    return fetchJson<DatabaseHealthResponse>('/healthz/db', {
      ...options,
      method: 'GET',
      signal,
      timeoutMs: options?.timeoutMs ?? API_CONFIG.coldStartTimeoutMs,
    });
  },

  getFilters(
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<FiltersMetadataResponse> {
    return fetchJson<FiltersMetadataResponse>('/api/analytics/filters', {
      ...options,
      method: 'GET',
      signal,
    });
  },

  getOverview(
    snapshotDate?: string,
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<OverviewResponse> {
    const query = buildQueryString({ snapshot_date: snapshotDate });
    return fetchJson<OverviewResponse>(`/api/analytics/overview${query}`, {
      ...options,
      method: 'GET',
      signal,
    });
  },

  getSkills(
    params: AnalyticsFilterParams & { page?: number; page_size?: number },
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<SkillsListResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      country: params.country,
      work_mode: params.work_mode,
      source: params.source,
      employment_type: params.employment_type,
      page: params.page,
      page_size: params.page_size,
    });
    return fetchJson<SkillsListResponse>(`/api/analytics/skills${query}`, {
      ...options,
      method: 'GET',
      signal,
    });
  },

  getSkillDetail(
    skillId: number,
    params: AnalyticsFilterParams & { limit?: number },
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<SkillDetailResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      country: params.country,
      work_mode: params.work_mode,
      source: params.source,
      employment_type: params.employment_type,
      limit: params.limit,
    });
    return fetchJson<SkillDetailResponse>(`/api/analytics/skills/${skillId}${query}`, {
      ...options,
      method: 'GET',
      signal,
    });
  },

  getLocations(
    params: { snapshot_date?: string; limit?: number },
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<LocationsResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      limit: params.limit,
    });
    return fetchJson<LocationsResponse>(`/api/analytics/locations${query}`, {
      ...options,
      method: 'GET',
      signal,
    });
  },

  getCompanies(
    params: { snapshot_date?: string; limit?: number },
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<CompaniesResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      limit: params.limit,
    });
    return fetchJson<CompaniesResponse>(`/api/analytics/companies${query}`, {
      ...options,
      method: 'GET',
      signal,
    });
  },

  getDataQuality(
    signal?: AbortSignal,
    options?: Omit<RequestOptions, 'method' | 'signal'>
  ): Promise<DataQualityResponse> {
    return fetchJson<DataQualityResponse>('/api/analytics/data-quality', {
      ...options,
      method: 'GET',
      signal,
    });
  },
};
