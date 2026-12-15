import { API_BASE_URL, ApiError } from '../../../services/analyticsApi';
import type {
  AssignmentDetailResponse,
  CreateSubmissionRequest,
  ExecutionCapabilitiesResponse,
  GenerateWeeklyPlanRequest,
  LearningPreferencesResponse,
  MissionCatalogueResponse,
  MissionDetailResponse,
  MissionDifficulty,
  MissionType,
  SkillEvidenceResponse,
  SkillGapPathwaysResponse,
  SkipAssignmentResponse,
  SubmissionCreateResponse,
  SubmissionItem,
  SubmissionListResponse,
  SubmissionStatusResponse,
  TaxonomyResponse,
  UpdateLearningPreferencesRequest,
  WeeklyMissionsSummaryResponse,
  WeeklyPlanResponse,
} from '../types/weeklyMissions';

const PREFIX = '/api/users/me/weekly-missions';

async function missionsRequest<T>(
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
      userMessage: 'Unable to reach Weekly Missions service. Please try again.',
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

export interface CatalogueQueryParams {
  category_slug?: string;
  technology_slug?: string;
  difficulty?: MissionDifficulty | '';
  mission_type?: MissionType | '';
  search?: string;
  page?: number;
  page_size?: number;
}

export const weeklyMissionsApi = {
  getExecutionCapabilities(
    accessToken: string,
    signal?: AbortSignal
  ): Promise<ExecutionCapabilitiesResponse> {
    return missionsRequest<ExecutionCapabilitiesResponse>(
      `${PREFIX}/execution/capabilities`,
      accessToken,
      { signal }
    );
  },

  getTaxonomy(
    accessToken: string,
    categorySlug?: string,
    signal?: AbortSignal
  ): Promise<TaxonomyResponse> {
    const qs = categorySlug ? `?category_slug=${encodeURIComponent(categorySlug)}` : '';
    return missionsRequest<TaxonomyResponse>(`${PREFIX}/taxonomy${qs}`, accessToken, { signal });
  },

  getPreferences(
    accessToken: string,
    signal?: AbortSignal
  ): Promise<LearningPreferencesResponse> {
    return missionsRequest<LearningPreferencesResponse>(`${PREFIX}/preferences`, accessToken, {
      signal,
    });
  },

  updatePreferences(
    accessToken: string,
    body: UpdateLearningPreferencesRequest,
    signal?: AbortSignal
  ): Promise<LearningPreferencesResponse> {
    return missionsRequest<LearningPreferencesResponse>(`${PREFIX}/preferences`, accessToken, {
      method: 'PUT',
      body: JSON.stringify(body),
      signal,
    });
  },

  listCatalogue(
    accessToken: string,
    params: CatalogueQueryParams = {},
    signal?: AbortSignal
  ): Promise<MissionCatalogueResponse> {
    const sp = new URLSearchParams();
    if (params.category_slug) sp.set('category_slug', params.category_slug);
    if (params.technology_slug) sp.set('technology_slug', params.technology_slug);
    if (params.difficulty) sp.set('difficulty', params.difficulty);
    if (params.mission_type) sp.set('mission_type', params.mission_type);
    if (params.search && params.search.trim()) sp.set('search', params.search.trim());
    if (params.page) sp.set('page', String(params.page));
    if (params.page_size) sp.set('page_size', String(params.page_size));
    const qs = sp.toString();
    return missionsRequest<MissionCatalogueResponse>(
      `${PREFIX}/catalogue${qs ? `?${qs}` : ''}`,
      accessToken,
      { signal }
    );
  },

  getCatalogueDetail(
    accessToken: string,
    missionSlug: string,
    signal?: AbortSignal
  ): Promise<MissionDetailResponse> {
    return missionsRequest<MissionDetailResponse>(
      `${PREFIX}/catalogue/${encodeURIComponent(missionSlug)}`,
      accessToken,
      { signal }
    );
  },

  getPlan(
    accessToken: string,
    weekStart?: string,
    signal?: AbortSignal
  ): Promise<WeeklyPlanResponse> {
    const qs = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : '';
    return missionsRequest<WeeklyPlanResponse>(`${PREFIX}/plan${qs}`, accessToken, { signal });
  },

  generatePlan(
    accessToken: string,
    body?: GenerateWeeklyPlanRequest,
    signal?: AbortSignal
  ): Promise<WeeklyPlanResponse> {
    return missionsRequest<WeeklyPlanResponse>(`${PREFIX}/plan/generate`, accessToken, {
      method: 'POST',
      body: body ? JSON.stringify(body) : undefined,
      signal,
    });
  },

  getAssignmentDetail(
    accessToken: string,
    assignmentId: string,
    signal?: AbortSignal
  ): Promise<AssignmentDetailResponse> {
    return missionsRequest<AssignmentDetailResponse>(
      `${PREFIX}/assignments/${encodeURIComponent(assignmentId)}`,
      accessToken,
      { signal }
    );
  },

  skipAssignment(
    accessToken: string,
    assignmentId: string,
    reason?: string,
    signal?: AbortSignal
  ): Promise<SkipAssignmentResponse> {
    return missionsRequest<SkipAssignmentResponse>(
      `${PREFIX}/assignments/${encodeURIComponent(assignmentId)}/skip`,
      accessToken,
      {
        method: 'POST',
        body: reason ? JSON.stringify({ reason }) : undefined,
        signal,
      }
    );
  },

  createSubmission(
    accessToken: string,
    assignmentId: string,
    body: CreateSubmissionRequest,
    signal?: AbortSignal
  ): Promise<SubmissionCreateResponse> {
    return missionsRequest<SubmissionCreateResponse>(
      `${PREFIX}/assignments/${encodeURIComponent(assignmentId)}/submissions`,
      accessToken,
      {
        method: 'POST',
        body: JSON.stringify(body),
        signal,
      }
    );
  },

  listAssignmentSubmissions(
    accessToken: string,
    assignmentId: string,
    signal?: AbortSignal
  ): Promise<SubmissionListResponse> {
    return missionsRequest<SubmissionListResponse>(
      `${PREFIX}/assignments/${encodeURIComponent(assignmentId)}/submissions`,
      accessToken,
      { signal }
    );
  },

  getSubmission(
    accessToken: string,
    submissionId: string,
    signal?: AbortSignal
  ): Promise<SubmissionItem> {
    return missionsRequest<SubmissionItem>(
      `${PREFIX}/submissions/${encodeURIComponent(submissionId)}`,
      accessToken,
      { signal }
    );
  },

  pollSubmissionStatus(
    accessToken: string,
    submissionId: string,
    signal?: AbortSignal
  ): Promise<SubmissionStatusResponse> {
    return missionsRequest<SubmissionStatusResponse>(
      `${PREFIX}/submissions/${encodeURIComponent(submissionId)}/status`,
      accessToken,
      { signal }
    );
  },

  getSummary(
    accessToken: string,
    weekStart?: string,
    signal?: AbortSignal
  ): Promise<WeeklyMissionsSummaryResponse> {
    const qs = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : '';
    return missionsRequest<WeeklyMissionsSummaryResponse>(`${PREFIX}/summary${qs}`, accessToken, {
      signal,
    });
  },

  getSkillEvidence(
    accessToken: string,
    skillId?: number,
    signal?: AbortSignal
  ): Promise<SkillEvidenceResponse> {
    const qs = skillId ? `?skill_id=${skillId}` : '';
    return missionsRequest<SkillEvidenceResponse>(
      `${PREFIX}/skill-evidence${qs}`,
      accessToken,
      { signal }
    );
  },

  getPathways(
    accessToken: string,
    limit = 8,
    signal?: AbortSignal
  ): Promise<SkillGapPathwaysResponse> {
    return missionsRequest<SkillGapPathwaysResponse>(
      `${PREFIX}/pathways?limit=${limit}`,
      accessToken,
      { signal }
    );
  },
};
