import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  ApplicationSort,
  ApplicationsListResponse,
  ApplicationStatus,
  CreateApplicationPayload,
  JobApplicationItem,
  SavedJobItem,
  SavedJobsListResponse,
  UpdateApplicationPayload,
} from '../types/savedJobs';

async function trackingRequest<T>(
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
      userMessage: 'Unable to reach job tracking service. Please try again.',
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

export function listSavedJobs(
  accessToken: string,
  params: { q?: string; page?: number; page_size?: number } = {}
): Promise<SavedJobsListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set('q', params.q);
  if (params.page) search.set('page', String(params.page));
  if (params.page_size) search.set('page_size', String(params.page_size));
  const qs = search.toString();
  return trackingRequest<SavedJobsListResponse>(
    `/api/users/me/saved-jobs${qs ? `?${qs}` : ''}`,
    accessToken,
    { method: 'GET' }
  );
}

export function saveJob(accessToken: string, jobId: number): Promise<SavedJobItem> {
  return trackingRequest<SavedJobItem>('/api/users/me/saved-jobs', accessToken, {
    method: 'POST',
    body: JSON.stringify({ job_id: jobId }),
  });
}

export function unsaveJob(
  accessToken: string,
  jobId: number
): Promise<{ status: string }> {
  return trackingRequest<{ status: string }>(
    `/api/users/me/saved-jobs/${jobId}`,
    accessToken,
    { method: 'DELETE' }
  );
}

export function listApplications(
  accessToken: string,
  params: {
    status?: ApplicationStatus | '';
    q?: string;
    sort?: ApplicationSort;
    page?: number;
    page_size?: number;
  } = {}
): Promise<ApplicationsListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set('status', params.status);
  if (params.q) search.set('q', params.q);
  if (params.sort) search.set('sort', params.sort);
  if (params.page) search.set('page', String(params.page));
  if (params.page_size) search.set('page_size', String(params.page_size));
  const qs = search.toString();
  return trackingRequest<ApplicationsListResponse>(
    `/api/users/me/applications${qs ? `?${qs}` : ''}`,
    accessToken,
    { method: 'GET' }
  );
}

export function createApplication(
  accessToken: string,
  payload: CreateApplicationPayload
): Promise<JobApplicationItem> {
  return trackingRequest<JobApplicationItem>('/api/users/me/applications', accessToken, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateApplication(
  accessToken: string,
  applicationId: string,
  payload: UpdateApplicationPayload
): Promise<JobApplicationItem> {
  return trackingRequest<JobApplicationItem>(
    `/api/users/me/applications/${applicationId}`,
    accessToken,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    }
  );
}

export function deleteApplication(
  accessToken: string,
  applicationId: string
): Promise<{ status: string }> {
  return trackingRequest<{ status: string }>(
    `/api/users/me/applications/${applicationId}`,
    accessToken,
    { method: 'DELETE' }
  );
}
