import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  FeedbackValue,
  RecommendationDetailResponse,
  RecommendationListResponse,
  RecommendationSort,
  RecommendationSummaryResponse,
} from '../types/recommendations';

async function recRequest<T>(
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
  } catch {
    throw new ApiError(0, 'Network error', {
      userMessage: 'Unable to reach recommendation service. Please try again.',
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

export function getRecommendationsSummary(
  accessToken: string
): Promise<RecommendationSummaryResponse> {
  return recRequest<RecommendationSummaryResponse>(
    '/api/users/me/recommendations/summary',
    accessToken
  );
}

export function listRecommendations(
  accessToken: string,
  params: {
    country?: string;
    experience_level?: string;
    min_score?: number;
    sort?: RecommendationSort;
    page?: number;
    page_size?: number;
  } = {}
): Promise<RecommendationListResponse> {
  const sp = new URLSearchParams();
  if (params.country) sp.set('country', params.country);
  if (params.experience_level) sp.set('experience_level', params.experience_level);
  if (params.min_score !== undefined && params.min_score > 0) {
    sp.set('min_score', String(params.min_score));
  }
  if (params.sort) sp.set('sort', params.sort);
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return recRequest<RecommendationListResponse>(
    `/api/users/me/recommendations${qs ? `?${qs}` : ''}`,
    accessToken
  );
}

export function getRecommendationDetail(
  accessToken: string,
  jobId: number
): Promise<RecommendationDetailResponse> {
  return recRequest<RecommendationDetailResponse>(
    `/api/users/me/recommendations/${jobId}`,
    accessToken
  );
}

export function submitRecommendationFeedback(
  accessToken: string,
  jobId: number,
  feedback: FeedbackValue
): Promise<{ job_id: number; feedback: FeedbackValue }> {
  return recRequest<{ job_id: number; feedback: FeedbackValue }>(
    `/api/users/me/recommendations/${jobId}/feedback`,
    accessToken,
    {
      method: 'POST',
      body: JSON.stringify({ feedback }),
    }
  );
}
