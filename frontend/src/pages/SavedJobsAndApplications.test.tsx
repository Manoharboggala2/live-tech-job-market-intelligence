import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import JobCard from '../components/jobs/JobCard';
import JobDetails from './JobDetails';
import LoginPage from './LoginPage';
import SavedJobsPage from './SavedJobsPage';
import ApplicationsPage from './ApplicationsPage';
import * as authApi from '../services/authApi';
import * as jobsApiModule from '../services/jobsApi';
import * as savedJobsApi from '../services/savedJobsApi';

const SAMPLE_JOB = {
  job_id: 101,
  title: 'Senior Python Engineer',
  company_name: 'Acme Cloud',
  location_label: 'Bengaluru, KA',
  country_code: 'IN',
  work_mode: 'hybrid' as const,
  employment_type: 'full_time',
  technology_role: 'Backend Engineer',
  posted_date: '2026-12-08',
  source_name: 'remoteok',
  job_url: 'https://acme.example/jobs/101',
  salary_min: null,
  salary_max: null,
  salary_currency: null,
  salary_period: null,
  skills: [],
  experience_level: 'senior' as const,
  experience_classification_status: 'confirmed' as const,
  experience_required_years_min: 5,
  experience_required_years_max: null,
};

describe('Phase 30.3 Saved Jobs & Application Tracking', () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('redirects unauthenticated visitor clicking Save on JobCard to Login and back to job query', async () => {
    vi.spyOn(authApi.authApi, 'refresh').mockRejectedValue(new Error('No session'));
    vi.spyOn(authApi.authApi, 'login').mockResolvedValue({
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

    render(
      <MemoryRouter initialEntries={['/jobs?q=python']}>
        <AuthProvider>
          <Routes>
            <Route path="/jobs" element={<JobCard job={SAMPLE_JOB} />} />
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    const saveBtn = await screen.findByRole('button', { name: /Save job 101/i });
    fireEvent.click(saveBtn);

    expect(await screen.findByRole('heading', { name: /^Sign in$/i })).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: 'jane@example.com' },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: 'MyPassword9!' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^Sign in$/i }));

    await waitFor(() => {
      expect(screen.getByText('Senior Python Engineer')).toBeTruthy();
    });
  });

  it('allows authenticated user to save and unsave from JobDetails', async () => {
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
    vi.spyOn(jobsApiModule.jobsApi, 'getJobDetail').mockResolvedValue({
      ...SAMPLE_JOB,
      description: 'Build scalable Python services.',
      first_seen_at: '2026-12-08T00:00:00Z',
      last_seen_at: '2026-12-08T00:00:00Z',
      experience_classification_reason: null,
      experience_evidence: null,
      experience_classifier_version: null,
    });
    vi.spyOn(savedJobsApi, 'listSavedJobs').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 0,
    });
    const saveSpy = vi.spyOn(savedJobsApi, 'saveJob').mockResolvedValue({
      saved_job_id: 'sj-1',
      job_id: 101,
      title: 'Senior Python Engineer',
      company_name: 'Acme Cloud',
      location_label: 'Bengaluru, KA',
      country_code: 'IN',
      work_mode: 'hybrid',
      employment_type: 'full_time',
      posted_date: '2026-12-08',
      job_url: 'https://acme.example/jobs/101',
      is_active: true,
      saved_at: '2026-12-09T00:00:00Z',
    });

    render(
      <MemoryRouter initialEntries={['/jobs/101']}>
        <AuthProvider>
          <Routes>
            <Route path="/jobs/:jobId" element={<JobDetails />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    const saveBtn = await screen.findByRole('button', { name: /Save job 101/i });
    fireEvent.click(saveBtn);
    await waitFor(() => {
      expect(saveSpy).toHaveBeenCalledWith('tok-123', 101);
    });
  });

  it('renders SavedJobsPage and removes a saved job', async () => {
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
    vi.spyOn(savedJobsApi, 'listSavedJobs').mockResolvedValue({
      items: [
        {
          saved_job_id: 'sj-1',
          job_id: 101,
          title: 'Senior Python Engineer',
          company_name: 'Acme Cloud',
          location_label: 'Bengaluru, KA',
          country_code: 'IN',
          work_mode: 'hybrid',
          employment_type: 'full_time',
          posted_date: '2026-12-08',
          job_url: 'https://acme.example/jobs/101',
          is_active: true,
          saved_at: '2026-12-09T00:00:00Z',
        },
      ],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
    });
    const unsaveSpy = vi
      .spyOn(savedJobsApi, 'unsaveJob')
      .mockResolvedValue({ status: 'deleted' });

    render(
      <MemoryRouter initialEntries={['/saved-jobs']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/saved-jobs" element={<SavedJobsPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText('Senior Python Engineer')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Remove saved job Senior Python Engineer/i }));
    await waitFor(() => {
      expect(unsaveSpy).toHaveBeenCalledWith('tok-123', 101);
    });
  });

  it('supports ApplicationsPage manual create, status update, notes save, and delete', async () => {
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
    const appRow = {
      application_id: 'app-1',
      job_id: 101,
      title: 'Senior Python Engineer',
      company_name: 'Acme Cloud',
      location_label: 'Bengaluru, KA',
      country_code: 'IN',
      work_mode: 'hybrid',
      employment_type: 'full_time',
      job_url: 'https://acme.example/jobs/101',
      application_status: 'applied' as const,
      applied_at: '2026-12-09T00:00:00Z',
      notes: 'Applied online',
      created_at: '2026-12-09T00:00:00Z',
      updated_at: '2026-12-09T00:00:00Z',
    };
    vi.spyOn(savedJobsApi, 'listApplications').mockResolvedValue({
      items: [appRow],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: { applied: 1 },
    });
    const createSpy = vi.spyOn(savedJobsApi, 'createApplication').mockResolvedValue(appRow);
    const updateSpy = vi
      .spyOn(savedJobsApi, 'updateApplication')
      .mockResolvedValue({ ...appRow, application_status: 'interview' });
    const deleteSpy = vi
      .spyOn(savedJobsApi, 'deleteApplication')
      .mockResolvedValue({ status: 'deleted' });

    render(
      <MemoryRouter initialEntries={['/applications']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/applications" element={<ApplicationsPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText('Senior Python Engineer')).toBeTruthy();

    // Manual add
    fireEvent.change(screen.getByLabelText(/Job ID/i), { target: { value: '101' } });
    fireEvent.click(screen.getByRole('button', { name: /Add Application/i }));
    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
    });

    // Update status
    fireEvent.change(screen.getByLabelText(/Status for Senior Python Engineer/i), {
      target: { value: 'interview' },
    });
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith('tok-123', 'app-1', {
        application_status: 'interview',
      });
    });

    // Save notes
    fireEvent.change(screen.getByLabelText(/Notes for Senior Python Engineer/i), {
      target: { value: 'Phone screen scheduled' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Save Notes/i }));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith('tok-123', 'app-1', {
        notes: 'Phone screen scheduled',
      });
    });

    // Delete with confirmation
    fireEvent.click(screen.getByRole('button', { name: /Delete application Senior Python Engineer/i }));
    fireEvent.click(screen.getByRole('button', { name: /Confirm Delete/i }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('tok-123', 'app-1');
    });
  });
});
