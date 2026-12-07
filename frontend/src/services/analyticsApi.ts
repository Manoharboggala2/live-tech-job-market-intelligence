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

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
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

async function fetchJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw new ApiError(0, 'Unable to reach the Analytics API. Please verify the backend server is running.');
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body?.detail) {
        detail = body.detail;
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export const analyticsApi = {
  getFilters(signal?: AbortSignal): Promise<FiltersMetadataResponse> {
    return fetchJson<FiltersMetadataResponse>('/api/analytics/filters', signal);
  },

  getOverview(snapshotDate?: string, signal?: AbortSignal): Promise<OverviewResponse> {
    const query = buildQueryString({ snapshot_date: snapshotDate });
    return fetchJson<OverviewResponse>(`/api/analytics/overview${query}`, signal);
  },

  getSkills(
    params: AnalyticsFilterParams & { page?: number; page_size?: number },
    signal?: AbortSignal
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
    return fetchJson<SkillsListResponse>(`/api/analytics/skills${query}`, signal);
  },

  getSkillDetail(
    skillId: number,
    params: AnalyticsFilterParams & { limit?: number },
    signal?: AbortSignal
  ): Promise<SkillDetailResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      country: params.country,
      work_mode: params.work_mode,
      source: params.source,
      employment_type: params.employment_type,
      limit: params.limit,
    });
    return fetchJson<SkillDetailResponse>(`/api/analytics/skills/${skillId}${query}`, signal);
  },

  getLocations(
    params: { snapshot_date?: string; limit?: number },
    signal?: AbortSignal
  ): Promise<LocationsResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      limit: params.limit,
    });
    return fetchJson<LocationsResponse>(`/api/analytics/locations${query}`, signal);
  },

  getCompanies(
    params: { snapshot_date?: string; limit?: number },
    signal?: AbortSignal
  ): Promise<CompaniesResponse> {
    const query = buildQueryString({
      snapshot_date: params.snapshot_date,
      limit: params.limit,
    });
    return fetchJson<CompaniesResponse>(`/api/analytics/companies${query}`, signal);
  },

  getDataQuality(signal?: AbortSignal): Promise<DataQualityResponse> {
    return fetchJson<DataQualityResponse>('/api/analytics/data-quality', signal);
  },
};
