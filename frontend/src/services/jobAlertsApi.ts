import { API_BASE_URL, ApiError } from './analyticsApi';
import type {
  JobAlertItem,
  JobAlertPayload,
  JobAlertsListResponse,
  NotificationItem,
  NotificationsListResponse,
} from '../types/jobAlerts';

async function alertRequest<T>(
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
      userMessage: 'Unable to reach alerts service. Please try again.',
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

export function listJobAlerts(
  accessToken: string,
  params: { page?: number; page_size?: number } = {}
): Promise<JobAlertsListResponse> {
  const sp = new URLSearchParams();
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return alertRequest<JobAlertsListResponse>(
    `/api/users/me/job-alerts${qs ? `?${qs}` : ''}`,
    accessToken,
    { method: 'GET' }
  );
}

export function createJobAlert(
  accessToken: string,
  payload: JobAlertPayload
): Promise<JobAlertItem> {
  return alertRequest<JobAlertItem>('/api/users/me/job-alerts', accessToken, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateJobAlert(
  accessToken: string,
  alertId: string,
  payload: JobAlertPayload
): Promise<JobAlertItem> {
  return alertRequest<JobAlertItem>(`/api/users/me/job-alerts/${alertId}`, accessToken, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteJobAlert(
  accessToken: string,
  alertId: string
): Promise<{ status: string }> {
  return alertRequest<{ status: string }>(`/api/users/me/job-alerts/${alertId}`, accessToken, {
    method: 'DELETE',
  });
}

export function listNotifications(
  accessToken: string,
  params: { unread_only?: boolean; page?: number; page_size?: number } = {}
): Promise<NotificationsListResponse> {
  const sp = new URLSearchParams();
  if (params.unread_only) sp.set('unread_only', 'true');
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return alertRequest<NotificationsListResponse>(
    `/api/users/me/notifications${qs ? `?${qs}` : ''}`,
    accessToken,
    { method: 'GET' }
  );
}

export function getUnreadNotificationCount(
  accessToken: string
): Promise<{ unread_count: number }> {
  return alertRequest<{ unread_count: number }>(
    '/api/users/me/notifications/unread-count',
    accessToken,
    { method: 'GET' }
  );
}

export function markNotificationRead(
  accessToken: string,
  notificationId: string
): Promise<NotificationItem> {
  return alertRequest<NotificationItem>(
    `/api/users/me/notifications/${notificationId}/read`,
    accessToken,
    { method: 'PUT' }
  );
}

export function markAllNotificationsRead(
  accessToken: string
): Promise<{ unread_count: number }> {
  return alertRequest<{ unread_count: number }>(
    '/api/users/me/notifications/read-all',
    accessToken,
    { method: 'PUT' }
  );
}
