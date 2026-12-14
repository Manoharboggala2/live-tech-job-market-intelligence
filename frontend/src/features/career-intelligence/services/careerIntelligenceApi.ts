import { API_BASE_URL, ApiError } from '../../../services/analyticsApi';
import type {
  CareerOverviewResponse,
  CareerProgressResponse,
  CareerReadinessResponse,
  MissionDismissResponse,
  MissionsListResponse,
  SkillDemandRadarResponse,
  WeeklyReportDetail,
  WeeklyReportsListResponse,
} from '../types/careerIntelligence';

async function careerRequest<T>(
  path: string,
  accessToken: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  headers.set('Authorization', `Bearer ${accessToken}`);

  let resp: Response;
  try {
    resp = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      credentials: 'include',
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw new ApiError(0, 'Network error', {
      userMessage: 'Unable to reach Career Intelligence service. Please try again.',
      isTransient: true,
    });
  }

  let body: unknown = null;
  const contentType = resp.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    body = await resp.json().catch(() => null);
  }

  if (!resp.ok) {
    const detail =
      body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string'
        ? body.detail
        : `Request failed with status ${resp.status}`;
    throw new ApiError(resp.status, detail, {
      userMessage: detail,
      isTransient: resp.status >= 500,
    });
  }

  return body as T;
}

export const careerIntelligenceApi = {
  getOverview(accessToken: string, signal?: AbortSignal): Promise<CareerOverviewResponse> {
    return careerRequest<CareerOverviewResponse>(
      '/api/users/me/career-intelligence/overview',
      accessToken,
      { signal }
    );
  },

  getReadiness(accessToken: string, signal?: AbortSignal): Promise<CareerReadinessResponse> {
    return careerRequest<CareerReadinessResponse>(
      '/api/users/me/career-intelligence/readiness',
      accessToken,
      { signal }
    );
  },

  getMissions(accessToken: string, signal?: AbortSignal): Promise<MissionsListResponse> {
    return careerRequest<MissionsListResponse>(
      '/api/users/me/career-intelligence/missions',
      accessToken,
      { signal }
    );
  },

  dismissMission(
    accessToken: string,
    missionId: string,
    signal?: AbortSignal
  ): Promise<MissionDismissResponse> {
    return careerRequest<MissionDismissResponse>(
      `/api/users/me/career-intelligence/missions/${encodeURIComponent(missionId)}/dismiss`,
      accessToken,
      { method: 'POST', signal }
    );
  },

  getSkillDemand(
    accessToken: string,
    params: { country?: string; role?: string; limit?: number } = {},
    signal?: AbortSignal
  ): Promise<SkillDemandRadarResponse> {
    const sp = new URLSearchParams();
    if (params.country) sp.set('country', params.country);
    if (params.role) sp.set('role', params.role);
    if (params.limit) sp.set('limit', String(params.limit));
    const qs = sp.toString();
    return careerRequest<SkillDemandRadarResponse>(
      `/api/users/me/career-intelligence/skill-demand${qs ? `?${qs}` : ''}`,
      accessToken,
      { signal }
    );
  },

  getProgress(
    accessToken: string,
    days = 90,
    signal?: AbortSignal
  ): Promise<CareerProgressResponse> {
    return careerRequest<CareerProgressResponse>(
      `/api/users/me/career-intelligence/progress?days=${days}`,
      accessToken,
      { signal }
    );
  },

  listReports(
    accessToken: string,
    params: { page?: number; page_size?: number } = {},
    signal?: AbortSignal
  ): Promise<WeeklyReportsListResponse> {
    const sp = new URLSearchParams();
    if (params.page) sp.set('page', String(params.page));
    if (params.page_size) sp.set('page_size', String(params.page_size));
    const qs = sp.toString();
    return careerRequest<WeeklyReportsListResponse>(
      `/api/users/me/career-intelligence/reports${qs ? `?${qs}` : ''}`,
      accessToken,
      { signal }
    );
  },

  getReportDetail(
    accessToken: string,
    weekStart: string,
    signal?: AbortSignal
  ): Promise<WeeklyReportDetail> {
    return careerRequest<WeeklyReportDetail>(
      `/api/users/me/career-intelligence/reports/${encodeURIComponent(weekStart)}`,
      accessToken,
      { signal }
    );
  },
};
