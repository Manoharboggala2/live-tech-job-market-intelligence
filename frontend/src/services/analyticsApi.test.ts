import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  API_CONFIG,
  ApiError,
  TIMEOUT_USER_MESSAGE,
  analyticsApi,
  clearInflightRequests,
  fetchJson,
  isAbortError,
} from './analyticsApi';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('analyticsApi resilience', () => {
  beforeEach(() => {
    clearInflightRequests();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
    clearInflightRequests();
  });

  it('uses cold-start tolerant default timeouts and retry delays', () => {
    expect(API_CONFIG.defaultTimeoutMs).toBeGreaterThanOrEqual(60000);
    expect(API_CONFIG.coldStartTimeoutMs).toBeGreaterThanOrEqual(60000);
    expect(API_CONFIG.retryDelaysMs).toEqual([2000, 5000, 10000]);
  });

  it('retries 502, 503, and 504 with exponential backoff [2000, 5000, 10000] and succeeds', async () => {
    vi.useFakeTimers();
    const retryDelays: number[] = [];

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse({ detail: 'bad gateway' }, 502))
      .mockResolvedValueOnce(jsonResponse({ detail: 'service unavailable' }, 503))
      .mockResolvedValueOnce(jsonResponse({ detail: 'gateway timeout' }, 504))
      .mockResolvedValueOnce(jsonResponse({ status: 'ok' }, 200));

    const promise = analyticsApi.checkHealth(undefined, {
      retryDelaysMs: [2000, 5000, 10000],
      onRetry: (info) => retryDelays.push(info.delayMs),
    });

    await vi.advanceTimersByTimeAsync(2000);
    await vi.advanceTimersByTimeAsync(5000);
    await vi.advanceTimersByTimeAsync(10000);

    const result = await promise;
    expect(result).toEqual({ status: 'ok' });
    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(retryDelays).toEqual([2000, 5000, 10000]);
  });

  it('enforces retry limit and surfaces user-friendly ApiError', async () => {
    vi.useFakeTimers();

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(jsonResponse({ detail: 'upstream sleeping' }, 503));

    const promise = fetchJson<{ status: string }>('/healthz', {
      retryDelaysMs: [100, 200],
      maxRetries: 2,
    });
    const assertion = expect(promise).rejects.toSatisfy((err: unknown) => {
      return (
        err instanceof ApiError &&
        err.status === 503 &&
        err.userMessage ===
          "We're temporarily unable to reach the analytics service. Please try again."
      );
    });

    await vi.advanceTimersByTimeAsync(100);
    await vi.advanceTimersByTimeAsync(200);
    await assertion;
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('aborts hung requests on timeout and retries up to maxRetries', async () => {
    vi.useFakeTimers();

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener(
          'abort',
          () => reject(new DOMException('The operation was aborted.', 'AbortError')),
          { once: true }
        );
      });
    });

    const promise = fetchJson('/api/analytics/overview', {
      timeoutMs: 500,
      retryDelaysMs: [100],
      maxRetries: 1,
    });
    const caught = promise.catch((err) => err);

    await vi.advanceTimersByTimeAsync(500);
    await vi.advanceTimersByTimeAsync(100);
    await vi.advanceTimersByTimeAsync(500);

    const error = await caught;
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(0);
    expect((error as ApiError).isTransient).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('never retries non-idempotent POST requests automatically', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(jsonResponse({ detail: 'unavailable' }, 503));

    await expect(
      fetchJson('/api/analytics/overview', {
        method: 'POST',
        retryDelaysMs: [10, 20],
        maxRetries: 2,
      })
    ).rejects.toBeInstanceOf(ApiError);

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('respects AbortController cancellation during backoff without retrying', async () => {
    vi.useFakeTimers();

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'));

    const controller = new AbortController();
    const promise = fetchJson('/healthz', {
      signal: controller.signal,
      retryDelaysMs: [5000, 10000],
    });
    const caught = promise.catch((err) => err);

    // Let first fetch fail and enter 5000ms backoff sleep
    await vi.advanceTimersByTimeAsync(10);
    controller.abort();

    const err = await caught;
    expect(isAbortError(err)).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('deduplicates concurrent GET requests without shared-abort bugs', async () => {
    let resolveFetch!: (resp: Response) => void;
    let upstreamAborted = false;

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      init?.signal?.addEventListener('abort', () => {
        upstreamAborted = true;
      });
      return new Promise<Response>((resolve) => {
        resolveFetch = resolve;
      });
    });

    const controllerA = new AbortController();
    const controllerB = new AbortController();

    const reqA = analyticsApi.getDataQuality(controllerA.signal);
    const reqB = analyticsApi.getDataQuality(controllerB.signal);

    expect(fetchMock).toHaveBeenCalledTimes(1);

    // Aborting caller A must reject A only and must NOT abort caller B's upstream fetch
    controllerA.abort();
    const errA = await reqA.catch((err) => err);
    expect(isAbortError(errA)).toBe(true);
    expect(upstreamAborted).toBe(false);

    resolveFetch(
      jsonResponse({
        total_core_jobs: 20,
        jobs_with_valid_url: 20,
        jobs_missing_location: 0,
        jobs_missing_skills: 0,
        cross_source_duplicate_candidates: 0,
        salary_coverage_count: 0,
        snapshot_dates_count: 1,
        latest_snapshot_date: '2026-11-30',
        latest_snapshot_jobs: 20,
        source_coverage: [],
        summary_notes: [],
      })
    );

    const resB = await reqB;
    expect(resB.total_core_jobs).toBe(20);
  });

  it('aborts upstream deduplicated fetch only when all subscribers abort', async () => {
    let upstreamAborted = false;

    vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      init?.signal?.addEventListener('abort', () => {
        upstreamAborted = true;
      });
      return new Promise<Response>(() => {});
    });

    const controllerA = new AbortController();
    const controllerB = new AbortController();

    const reqA = analyticsApi.getFilters(controllerA.signal);
    const reqB = analyticsApi.getFilters(controllerB.signal);

    controllerA.abort();
    expect(upstreamAborted).toBe(false);

    controllerB.abort();
    expect(upstreamAborted).toBe(true);

    await expect(reqA).rejects.toMatchObject({ name: 'AbortError' });
    await expect(reqB).rejects.toMatchObject({ name: 'AbortError' });
  });

  it('enforces total elapsed retry deadline and surfaces clear timeout message', async () => {
    vi.useFakeTimers();

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener(
          'abort',
          () => reject(new DOMException('The operation was aborted.', 'AbortError')),
          { once: true }
        );
      });
    });

    expect(API_CONFIG.totalTimeoutMs).toBe(100000);

    const promise = fetchJson('/healthz', {
      timeoutMs: 5000,
      totalTimeoutMs: 1500,
      retryDelaysMs: [2000, 5000, 10000],
    });
    const caught = promise.catch((err) => err);

    await vi.advanceTimersByTimeAsync(1500);

    const err = await caught;
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(0);
    expect((err as ApiError).userMessage).toBe(TIMEOUT_USER_MESSAGE);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('stops before backoff sleep when remaining total deadline cannot cover retry delay', async () => {
    vi.useFakeTimers();

    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse({ detail: 'bad gateway' }, 502));

    const promise = fetchJson('/healthz', {
      timeoutMs: 5000,
      totalTimeoutMs: 1500,
      retryDelaysMs: [2000, 5000, 10000],
    });
    const err = await promise.catch((e) => e);

    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).userMessage).toBe(TIMEOUT_USER_MESSAGE);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
