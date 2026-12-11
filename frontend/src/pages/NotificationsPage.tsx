import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, Bell, Check, CheckCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../services/jobAlertsApi';
import type { NotificationItem } from '../types/jobAlerts';

export default function NotificationsPage() {
  const { accessToken } = useAuth();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadNotifications = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await listNotifications(accessToken, {
        unread_only: unreadOnly,
        page,
        page_size: 15,
      });
      setItems(resp.items);
      setUnreadCount(resp.unread_count);
      setTotalPages(resp.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load notifications.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, unreadOnly, page]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  const handleMarkRead = async (notificationId: string) => {
    if (!accessToken) return;
    try {
      await markNotificationRead(accessToken, notificationId);
      await loadNotifications();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to mark notification as read.');
    }
  };

  const handleMarkAll = async () => {
    if (!accessToken) return;
    try {
      await markAllNotificationsRead(accessToken);
      await loadNotifications();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to mark all as read.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Notifications ({unreadCount} unread)</h1>
          <p className="text-sm text-gray-600 mt-1">
            Job matches triggered by your active alerts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setPage(1);
              setUnreadOnly((v) => !v);
            }}
            className={`px-3 py-2 rounded-lg border text-xs font-medium ${
              unreadOnly
                ? 'bg-blue-600 text-white border-blue-600'
                : 'bg-white text-gray-700 border-gray-300'
            }`}
          >
            {unreadOnly ? 'Showing Unread Only' : 'Filter: Unread Only'}
          </button>
          {unreadCount > 0 && (
            <button
              type="button"
              onClick={() => void handleMarkAll()}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 text-white text-xs font-medium hover:bg-slate-900"
            >
              <CheckCheck size={14} />
              Mark All Read
            </button>
          )}
          <Link
            to="/job-alerts"
            className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            Manage Alerts
          </Link>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="h-40 bg-white rounded-xl border border-gray-200 animate-pulse" />
      ) : items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-10 text-center">
          <Bell className="mx-auto text-gray-400 mb-3" size={28} />
          <p className="text-sm font-medium text-gray-800">No notifications yet.</p>
          <p className="text-xs text-gray-500 mt-1">
            Create a Job Alert to be notified when matching roles arrive.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((n) => (
            <div
              key={n.notification_id}
              className={`rounded-xl border p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 ${
                n.is_read
                  ? 'bg-white border-gray-200'
                  : 'bg-blue-50/50 border-blue-200'
              }`}
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  {!n.is_read && (
                    <span
                      aria-label="Unread notification"
                      className="w-2 h-2 rounded-full bg-blue-600 flex-shrink-0"
                    />
                  )}
                  <Link
                    to={`/jobs/${n.job_id}`}
                    className="text-sm font-semibold text-gray-900 hover:text-blue-600"
                  >
                    {n.title}
                  </Link>
                  {n.match_percentage !== null && (
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                      {n.match_percentage}% match
                    </span>
                  )}
                </div>
                <p className="text-xs text-gray-600 mt-1">{n.message}</p>
                <p className="text-[11px] text-gray-400 mt-1">
                  {new Date(n.created_at).toLocaleString()}
                </p>
              </div>

              <div className="flex items-center gap-2 flex-shrink-0">
                <Link
                  to={`/jobs/${n.job_id}`}
                  className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50"
                >
                  View Job
                </Link>
                {!n.is_read && (
                  <button
                    type="button"
                    onClick={() => void handleMarkRead(n.notification_id)}
                    aria-label={`Mark notification read: ${n.title}`}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
                  >
                    <Check size={13} />
                    Mark Read
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-gray-600">
            Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium disabled:opacity-50"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
