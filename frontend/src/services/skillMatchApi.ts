import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  JobSkillMatchDetailResponse,
  JobSkillMatchListResponse,
  SkillMatchSort,
  SkillMatchSummaryResponse,
} from '../types/skillMatch';

async function skillMatchRequest<T>(path: string, accessToken: string): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE_URL}${path}`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${accessToken}` },
      credentials: 'include',
    });
  } catch {
    throw new ApiError(0, 'Network error', {
      userMessage: 'Unable to reach skill-matching service. Please try again.',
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

export function getSkillMatchSummary(
  accessToken: string
): Promise<SkillMatchSummaryResponse> {
  return skillMatchRequest<SkillMatchSummaryResponse>(
    '/api/users/me/skill-match/summary',
    accessToken
  );
}

export function listSkillMatchedJobs(
  accessToken: string,
  params: {
    country?: string;
    experience_level?: string;
    min_match?: number;
    sort?: SkillMatchSort;
    page?: number;
    page_size?: number;
  } = {}
): Promise<JobSkillMatchListResponse> {
  const search = new URLSearchParams();
  if (params.country) search.set('country', params.country);
  if (params.experience_level) search.set('experience_level', params.experience_level);
  if (params.min_match !== undefined && params.min_match > 0) {
    search.set('min_match', String(params.min_match));
  }
  if (params.sort) search.set('sort', params.sort);
  if (params.page) search.set('page', String(params.page));
  if (params.page_size) search.set('page_size', String(params.page_size));
  const qs = search.toString();
  return skillMatchRequest<JobSkillMatchListResponse>(
    `/api/users/me/skill-match/jobs${qs ? `?${qs}` : ''}`,
    accessToken
  );
}

export function getJobSkillMatchDetail(
  accessToken: string,
  jobId: number
): Promise<JobSkillMatchDetailResponse> {
  return skillMatchRequest<JobSkillMatchDetailResponse>(
    `/api/users/me/skill-match/jobs/${jobId}`,
    accessToken
  );
}
