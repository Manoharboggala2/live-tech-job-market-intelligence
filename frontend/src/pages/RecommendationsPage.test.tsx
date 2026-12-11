import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import ProtectedRoute from '../components/auth/ProtectedRoute';
import RecommendationsPage from './RecommendationsPage';
import RecommendationDetailPage from './RecommendationDetailPage';
import * as authApi from '../services/authApi';
import * as recommendationsApi from '../services/recommendationsApi';
import * as savedJobsApi from '../services/savedJobsApi';

describe('Phase 30.6 RecommendationsPage and RecommendationDetailPage', () => {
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
    vi.spyOn(savedJobsApi, 'listSavedJobs').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 0,
    });
  });

  it('renders empty profile prompt, ranked recommendations, and feedback removal', async () => {
    const recItem = {
      job_id: 101,
      title: 'Senior Python Backend Engineer',
      company_name: 'Acme Cloud',
      location_label: 'Bengaluru',
      country_code: 'IN',
      work_mode: 'hybrid',
      employment_type: 'full_time',
      experience_level: 'mid',
      posted_date: '2026-12-10',
      job_url: 'https://acme.example/101',
      recommendation_score: 92.5,
      skill_match_percentage: 100.0,
      experience_compatibility: 'exact',
      title_relevance: 'strong',
      location_compatibility: 'match',
      matching_skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
      missing_required_skills: [],
      explanation: 'Matches 1/1 required skills; Strong role title alignment',
      breakdown: {
        skill_score: 50,
        title_score: 20,
        experience_score: 15,
        location_score: 8,
        activity_freshness_score: 2,
      },
      user_feedback: null,
    };

    vi.spyOn(recommendationsApi, 'listRecommendations').mockResolvedValue({
      items: [recItem],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      has_sufficient_profile: false,
    });
    const fbSpy = vi
      .spyOn(recommendationsApi, 'submitRecommendationFeedback')
      .mockResolvedValue({ job_id: 101, feedback: 'not_relevant' });

    render(
      <MemoryRouter initialEntries={['/recommendations']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/recommendations" element={<RecommendationsPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText('Senior Python Backend Engineer')).toBeTruthy();
    expect(screen.getByText(/Score: 92.5\/100/i)).toBeTruthy();
    expect(screen.getByText(/Add profile details and confirmed skills/i)).toBeTruthy();

    fireEvent.click(
      screen.getByRole('button', { name: /Mark not relevant Senior Python Backend Engineer/i })
    );
    await waitFor(() => {
      expect(fbSpy).toHaveBeenCalledWith('tok-123', 101, 'not_relevant');
    });
    expect(screen.queryByText('Senior Python Backend Engineer')).toBeNull();
  });

  it('renders RecommendationDetailPage score breakdown', async () => {
    vi.spyOn(recommendationsApi, 'getRecommendationDetail').mockResolvedValue({
      job_id: 101,
      title: 'Senior Python Backend Engineer',
      company_name: 'Acme Cloud',
      location_label: 'Bengaluru',
      country_code: 'IN',
      work_mode: 'hybrid',
      employment_type: 'full_time',
      experience_level: 'mid',
      posted_date: '2026-12-10',
      job_url: 'https://acme.example/101',
      description: 'Python services',
      recommendation_score: 92.5,
      skill_match_percentage: 100.0,
      experience_compatibility: 'exact',
      title_relevance: 'strong',
      location_compatibility: 'match',
      matching_skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
      missing_required_skills: [],
      additional_matching_skills: [],
      explanation: 'Matches 1/1 required skills',
      breakdown: {
        skill_score: 50,
        title_score: 20,
        experience_score: 15,
        location_score: 8,
        activity_freshness_score: 2,
      },
      user_feedback: null,
      formula_summary: '50% Skills + 20% Title + 15% Exp + 10% Loc + 5% Activity/Fresh',
    });

    render(
      <MemoryRouter initialEntries={['/recommendations/jobs/101']}>
        <AuthProvider>
          <Routes>
            <Route element={<ProtectedRoute />}>
              <Route path="/recommendations/jobs/:jobId" element={<RecommendationDetailPage />} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText(/Recommendation Score: 92.5\/100/i)).toBeTruthy();
    expect(screen.getByText('Skills (50)')).toBeTruthy();
    expect(screen.getByText('Title (20)')).toBeTruthy();
  });
});
