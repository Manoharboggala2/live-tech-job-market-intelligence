import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  UserProfile,
  UserProfileUpdatePayload,
  UserSkillSelectionItem,
  UserSkillsResponse,
} from '../types/users';

async function userRequest<T>(
  path: string,
  accessToken: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has('Content-Type') && options.body) {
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
      userMessage: 'Unable to reach profile service. Please try again.',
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

export function getMyProfile(accessToken: string): Promise<UserProfile> {
  return userRequest<UserProfile>('/api/users/me/profile', accessToken, {
    method: 'GET',
  });
}

export function updateMyProfile(
  accessToken: string,
  payload: UserProfileUpdatePayload
): Promise<UserProfile> {
  return userRequest<UserProfile>('/api/users/me/profile', accessToken, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function getMySkills(accessToken: string): Promise<UserSkillsResponse> {
  return userRequest<UserSkillsResponse>('/api/users/me/skills', accessToken, {
    method: 'GET',
  });
}

export function updateMySkills(
  accessToken: string,
  skills: UserSkillSelectionItem[]
): Promise<UserSkillsResponse> {
  return userRequest<UserSkillsResponse>('/api/users/me/skills', accessToken, {
    method: 'PUT',
    body: JSON.stringify({ skills }),
  });
}

export function deleteMyAccount(
  accessToken: string,
  confirmEmail: string
): Promise<{ status: string }> {
  return userRequest<{ status: string }>('/api/users/me', accessToken, {
    method: 'DELETE',
    body: JSON.stringify({ confirm_email: confirmEmail }),
  });
}
