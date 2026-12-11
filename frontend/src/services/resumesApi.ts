import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  ResumeListResponse,
  ResumeSkillsResponse,
  ResumeUploadResponse,
} from '../types/resumes';
import type { UserSkillItem } from '../types/users';

async function resumeRequest<T>(
  path: string,
  accessToken: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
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
      userMessage: 'Unable to reach resume service. Please try again.',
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

export function listMyResumes(accessToken: string): Promise<ResumeListResponse> {
  return resumeRequest<ResumeListResponse>('/api/users/me/resumes', accessToken, {
    method: 'GET',
  });
}

export function uploadResume(
  accessToken: string,
  file: File,
  consent: boolean
): Promise<ResumeUploadResponse> {
  const form = new FormData();
  form.append('file', file);
  form.append('consent', String(consent));
  return resumeRequest<ResumeUploadResponse>('/api/users/me/resumes', accessToken, {
    method: 'POST',
    body: form,
  });
}

export function deleteResume(
  accessToken: string,
  resumeId: string
): Promise<{ status: string }> {
  return resumeRequest<{ status: string }>(`/api/users/me/resumes/${resumeId}`, accessToken, {
    method: 'DELETE',
  });
}

export function getResumeSkills(
  accessToken: string,
  resumeId: string
): Promise<ResumeSkillsResponse> {
  return resumeRequest<ResumeSkillsResponse>(
    `/api/users/me/resumes/${resumeId}/skills`,
    accessToken,
    { method: 'GET' }
  );
}

export function reviewExtractedSkill(
  accessToken: string,
  skillId: number,
  status: 'confirmed' | 'rejected'
): Promise<UserSkillItem> {
  return resumeRequest<UserSkillItem>(`/api/users/me/skills/${skillId}/review`, accessToken, {
    method: 'PUT',
    body: JSON.stringify({ status }),
  });
}
