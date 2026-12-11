import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import DashboardPage from './DashboardPage';
import ProfilePage from './ProfilePage';
import ProfileSkillsPage from './ProfileSkillsPage';
import LoginPage from './LoginPage';
import * as authApi from '../services/authApi';
import * as usersApi from '../services/usersApi';

describe('Phase 30.2.2 Dashboard, Profile, and Skills pages', () => {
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

  it('renders Dashboard empty state when profile is incomplete', async () => {
    vi.spyOn(usersApi, 'getMyProfile').mockResolvedValue({
      user_id: 'u-1',
      email: 'jane@example.com',
      full_name: 'Jane Doe',
      phone_number: null,
      location: null,
      country: null,
      headline: null,
      years_of_experience: null,
      experience_level: 'not_specified',
      current_job_title: null,
      preferred_job_title: null,
      preferred_work_mode: 'unknown',
      linkedin_url: null,
      github_url: null,
      portfolio_url: null,
      summary: null,
      completion_percentage: 10,
      updated_at: null,
    });
    vi.spyOn(usersApi, 'getMySkills').mockResolvedValue({
      skills: [],
      canonical_skills: [],
    });

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/dashboard" element={<DashboardPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Jane Doe/i)).toBeTruthy();
    });
    expect(screen.getByText('10%')).toBeTruthy();
    expect(screen.getByText(/Complete your career profile/i)).toBeTruthy();
    expect(screen.getByText(/No skills selected yet\./i)).toBeTruthy();
  });

  it('allows editing and saving profile fields on ProfilePage', async () => {
    vi.spyOn(usersApi, 'getMyProfile').mockResolvedValue({
      user_id: 'u-1',
      email: 'jane@example.com',
      full_name: 'Jane Doe',
      phone_number: null,
      location: 'Bengaluru',
      country: 'India',
      headline: 'Backend Developer',
      years_of_experience: 2,
      experience_level: 'junior',
      current_job_title: 'Developer',
      preferred_job_title: 'Senior Developer',
      preferred_work_mode: 'remote',
      linkedin_url: null,
      github_url: null,
      portfolio_url: null,
      summary: null,
      completion_percentage: 60,
      updated_at: null,
    });
    const updateSpy = vi.spyOn(usersApi, 'updateMyProfile').mockResolvedValue({
      user_id: 'u-1',
      email: 'jane@example.com',
      full_name: 'Jane Doe',
      phone_number: null,
      location: 'Bengaluru',
      country: 'India',
      headline: 'Staff Backend Engineer',
      years_of_experience: 2,
      experience_level: 'junior',
      current_job_title: 'Developer',
      preferred_job_title: 'Senior Developer',
      preferred_work_mode: 'remote',
      linkedin_url: null,
      github_url: null,
      portfolio_url: null,
      summary: null,
      completion_percentage: 70,
      updated_at: '2026-12-09T01:00:00Z',
    });

    render(
      <MemoryRouter initialEntries={['/profile']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/profile" element={<ProfilePage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    const headlineInput = await screen.findByLabelText(/Professional headline/i);
    fireEvent.change(headlineInput, { target: { value: 'Staff Backend Engineer' } });
    fireEvent.click(screen.getByRole('button', { name: /Save profile/i }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText(/Profile saved successfully\./i)).toBeTruthy();
  });

  it('searches canonical skills, adds a skill, and saves on ProfileSkillsPage', async () => {
    vi.spyOn(usersApi, 'getMySkills').mockResolvedValue({
      skills: [],
      canonical_skills: [
        { skill_id: 1, name: 'Python', category: 'Language' },
        { skill_id: 2, name: 'PostgreSQL', category: 'Database' },
      ],
    });
    const saveSpy = vi.spyOn(usersApi, 'updateMySkills').mockResolvedValue({
      skills: [
        {
          user_skill_id: 'us-1',
          skill_id: 1,
          name: 'Python',
          category: 'Language',
          source: 'user_added',
          status: 'confirmed',
          confidence: null,
          updated_at: null,
        },
      ],
      canonical_skills: [
        { skill_id: 1, name: 'Python', category: 'Language' },
        { skill_id: 2, name: 'PostgreSQL', category: 'Database' },
      ],
    });

    render(
      <MemoryRouter initialEntries={['/profile/skills']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/profile/skills" element={<ProfileSkillsPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    const searchBox = await screen.findByLabelText(/Search canonical skills/i);
    fireEvent.change(searchBox, { target: { value: 'Python' } });
    expect(screen.queryByText('PostgreSQL')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /Python/i }));
    fireEvent.click(screen.getByRole('button', { name: /Save Skills/i }));

    await waitFor(() => {
      expect(saveSpy).toHaveBeenCalledWith('tok-123', [{ skill_id: 1, status: 'confirmed' }]);
    });
    expect(await screen.findByText(/Skills updated successfully\./i)).toBeTruthy();
  });

  it('redirects unauthenticated users from /dashboard to /login', async () => {
    vi.spyOn(authApi.authApi, 'refresh').mockRejectedValue(new Error('No session'));

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<ProtectedRoute />}>
              <Route path="/dashboard" element={<DashboardPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /^Sign in$/i })).toBeTruthy();
    });
  });
});
