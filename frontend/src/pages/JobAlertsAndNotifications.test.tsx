import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import JobAlertsPage from './JobAlertsPage';
import NotificationsPage from './NotificationsPage';
import * as authApi from '../services/authApi';
import * as jobAlertsApi from '../services/jobAlertsApi';
import * as usersApi from '../services/usersApi';

describe('Phase 30.5 JobAlertsPage and NotificationsPage', () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(authApi.authApi, 'refresh').mockResolvedValue({
      access_token: 'tok-123',
      token_type: 'bearer',
      expires_in: 900,
      user: {
        user_id: 'u-1',
        email: 'jane@example.com',
        full_name: 'Jane Doe',
        is_active: true,
        email_verified: false,
        created_at: '2026-12-09T00:00:00Z',
      },
    });
  });

  it('creates and deletes a job alert on JobAlertsPage', async () => {
    const sampleAlert = {
      alert_id: 'al-1',
      alert_name: 'Python Remote',
      is_active: true,
      keywords: ['Python'],
      countries: ['IN'],
      locations: ['Remote'],
      experience_levels: ['mid'],
      required_skill_ids: [1],
      min_match_percentage: 50,
      notify_in_app: true,
      notify_email: false,
      last_evaluated_at: null,
      created_at: '2026-12-10T00:00:00Z',
      updated_at: '2026-12-10T00:00:00Z',
    };
    vi.spyOn(jobAlertsApi, 'listJobAlerts').mockResolvedValue({
      items: [sampleAlert],
      total: 1,
      page: 1,
      page_size: 50,
      total_pages: 1,
    });
    vi.spyOn(usersApi, 'getMySkills').mockResolvedValue({
      skills: [],
      canonical_skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
    });
    const createSpy = vi.spyOn(jobAlertsApi, 'createJobAlert').mockResolvedValue(sampleAlert);
    const deleteSpy = vi
      .spyOn(jobAlertsApi, 'deleteJobAlert')
      .mockResolvedValue({ status: 'deleted' });

    render(
      <MemoryRouter initialEntries={['/job-alerts']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/job-alerts" element={<JobAlertsPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText('Python Remote')).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/Alert name/i), {
      target: { value: 'Backend IN' },
    });
    fireEvent.change(screen.getByLabelText(/Keywords/i), {
      target: { value: 'Python, FastAPI' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Create Alert/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
    });

    fireEvent.click(screen.getByRole('button', { name: /Delete alert Python Remote/i }));
    fireEvent.click(screen.getByRole('button', { name: /Confirm Delete/i }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('tok-123', 'al-1');
    });
  });

  it('lists notifications and marks individual / all as read on NotificationsPage', async () => {
    const notif = {
      notification_id: 'n-1',
      alert_id: 'al-1',
      job_id: 101,
      job_title: 'Senior Python Engineer',
      company_name: 'Acme',
      title: "New match for 'Python Remote': Senior Python Engineer",
      message: 'Senior Python Engineer at Acme (100% skill match) matched your alert.',
      match_percentage: 100,
      is_read: false,
      read_at: null,
      created_at: '2026-12-10T00:00:00Z',
    };
    vi.spyOn(jobAlertsApi, 'listNotifications').mockResolvedValue({
      items: [notif],
      total: 1,
      unread_count: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    const markOneSpy = vi
      .spyOn(jobAlertsApi, 'markNotificationRead')
      .mockResolvedValue({ ...notif, is_read: true });
    const markAllSpy = vi
      .spyOn(jobAlertsApi, 'markAllNotificationsRead')
      .mockResolvedValue({ unread_count: 0 });

    render(
      <MemoryRouter initialEntries={['/notifications']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/notifications" element={<NotificationsPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(
      await screen.findByText(/New match for 'Python Remote': Senior Python Engineer/i)
    ).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Mark notification read/i }));
    await waitFor(() => {
      expect(markOneSpy).toHaveBeenCalledWith('tok-123', 'n-1');
    });

    fireEvent.click(screen.getByRole('button', { name: /Mark All Read/i }));
    await waitFor(() => {
      expect(markAllSpy).toHaveBeenCalledWith('tok-123');
    });
  });
});
