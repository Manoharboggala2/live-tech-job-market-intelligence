import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  AuthTokenResponse,
  AuthUser,
  LoginPayload,
  RegisterPayload,
} from '../types/auth';

async function authRequest<T>(
  path: string,
  options: RequestInit & { accessToken?: string | null } = {}
): Promise<T> {
  const { accessToken, headers, ...rest } = options;
  const mergedHeaders = new Headers(headers);
  if (!mergedHeaders.has('Content-Type') && rest.body) {
    mergedHeaders.set('Content-Type', 'application/json');
  }
  if (accessToken) {
    mergedHeaders.set('Authorization', `Bearer ${accessToken}`);
  }

  let resp: Response;
  try {
    resp = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers: mergedHeaders,
      credentials: 'include',
    });
  } catch {
    throw new ApiError(0, 'Network error', {
      userMessage: 'Unable to reach authentication service. Please try again.',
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
        : `HTTP ${resp.status}`;
    throw new ApiError(resp.status, detail, {
      userMessage: detail,
      isTransient: resp.status >= 500,
    });
  }

  return body as T;
}

export const authApi = {
  register(payload: RegisterPayload): Promise<AuthTokenResponse> {
    return authRequest<AuthTokenResponse>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  login(payload: LoginPayload): Promise<AuthTokenResponse> {
    return authRequest<AuthTokenResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  refresh(): Promise<AuthTokenResponse> {
    return authRequest<AuthTokenResponse>('/api/auth/refresh', {
      method: 'POST',
    });
  },

  logout(): Promise<{ detail: string }> {
    return authRequest<{ detail: string }>('/api/auth/logout', {
      method: 'POST',
    });
  },

  me(accessToken: string): Promise<AuthUser> {
    return authRequest<AuthUser>('/api/auth/me', {
      method: 'GET',
      accessToken,
    });
  },
};
