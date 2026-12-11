import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import SkillMatchPage from './SkillMatchPage';
import SkillMatchJobDetailPage from './SkillMatchJobDetailPage';
import * as authApi from '../services/authApi';
import * as skillMatchApi from '../services/skillMatchApi';
import * as savedJobsApi from '../services/savedJobsApi';

describe('Phase 30.4 SkillMatchPage and SkillMatchJobDetailPage', () => {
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

  it('renders empty state when user has zero confirmed skills', async () => {
    vi.spyOn(skillMatchApi, 'getSkillMatchSummary').mockResolvedValue({
      confirmed_skills_count: 0,
      pending_review_skills_count: 2,
      confirmed_skills: [],
      total_active_jobs: 100,
      jobs_with_skills_count: 90,
      matching_jobs_count: 0,
      strong_matches_count: 0,
      average_match_percentage: 0,
      top_missing_skills: [],
      formula: '(matched_required_skills / total_required_skills) * 100',
    });
    vi.spyOn(skillMatchApi, 'listSkillMatchedJobs').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 0,
      confirmed_skills_count: 0,
    });

    render(
      <MemoryRouter initialEntries={['/skill-match']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/skill-match" element={<SkillMatchPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText(/No confirmed skills in your profile yet/i)).toBeTruthy();
    expect(screen.getByText(/2 skill\(s\) awaiting review/i)).toBeTruthy();
  });

  it('renders ranked job matches and skill-gap detail page', async () => {
    vi.spyOn(skillMatchApi, 'getSkillMatchSummary').mockResolvedValue({
      confirmed_skills_count: 1,
      pending_review_skills_count: 0,
      confirmed_skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
      total_active_jobs: 10,
      jobs_with_skills_count: 8,
      matching_jobs_count: 3,
      strong_matches_count: 1,
      average_match_percentage: 50.0,
      top_missing_skills: [
        { skill_id: 2, name: 'PostgreSQL', category: 'Database', missing_in_jobs_count: 6 },
      ],
      formula: '(matched_required_skills / total_required_skills) * 100',
    });
    vi.spyOn(skillMatchApi, 'listSkillMatchedJobs').mockResolvedValue({
      items: [
        {
          job_id: 101,
          title: 'Backend Python Engineer',
          company_name: 'Acme Cloud',
          location_label: 'Bengaluru',
          country_code: 'IN',
          work_mode: 'hybrid',
          employment_type: 'full_time',
          experience_level: 'mid',
          posted_date: '2026-12-08',
          job_url: 'https://acme.example/101',
          match_percentage: 50.0,
          matched_count: 1,
          total_required_skills: 2,
          has_skill_requirements: true,
          matching_skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
          missing_required_skills: [{ skill_id: 2, name: 'PostgreSQL', category: 'Database' }],
        },
      ],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      confirmed_skills_count: 1,
    });

    render(
      <MemoryRouter initialEntries={['/skill-match']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/skill-match" element={<SkillMatchPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText('Backend Python Engineer')).toBeTruthy();
    expect(screen.getByText(/50% Match \(1\/2\)/i)).toBeTruthy();
    expect(screen.getByText(/Highest-Impact Skills to Learn/i)).toBeTruthy();

    cleanup();

    vi.spyOn(skillMatchApi, 'getJobSkillMatchDetail').mockResolvedValue({
      job_id: 101,
      title: 'Backend Python Engineer',
      company_name: 'Acme Cloud',
      location_label: 'Bengaluru',
      country_code: 'IN',
      work_mode: 'hybrid',
      employment_type: 'full_time',
      experience_level: 'mid',
      posted_date: '2026-12-08',
      job_url: 'https://acme.example/101',
      description: 'Python and PostgreSQL',
      match_percentage: 50.0,
      matched_count: 1,
      total_required_skills: 2,
      has_skill_requirements: true,
      matching_skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
      missing_required_skills: [{ skill_id: 2, name: 'PostgreSQL', category: 'Database' }],
      additional_matching_skills: [],
      suggested_skills_to_learn: [{ skill_id: 2, name: 'PostgreSQL', category: 'Database' }],
      formula: '(matched_required_skills / total_required_skills) * 100',
    });
    vi.spyOn(savedJobsApi, 'listSavedJobs').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 0,
    });

    render(
      <MemoryRouter initialEntries={['/skill-match/jobs/101']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/skill-match/jobs/:jobId" element={<SkillMatchJobDetailPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/50% Skill Match \(1 of 2 required skills\)/i)).toBeTruthy();
    });
    expect(screen.getByText(/Suggested Skills to Learn/i)).toBeTruthy();
  });
});
