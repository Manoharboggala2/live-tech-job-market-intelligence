import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import Sidebar from '../../components/layout/Sidebar';
import ProtectedRoute from '../../components/auth/ProtectedRoute';
import DepthCard3D from './components/DepthCard3D';
import CareerIntelligenceOverviewPage from './pages/CareerIntelligenceOverviewPage';
import CareerReadinessPage from './pages/CareerReadinessPage';
import WeeklyMissionsPage from './pages/WeeklyMissionsPage';
import CareerProgressPage from './pages/CareerProgressPage';
import WeeklyCareerReportPage from './pages/WeeklyCareerReportPage';
import { careerIntelligenceApi } from './services/careerIntelligenceApi';
import { weeklyMissionsApi } from './services/weeklyMissionsApi';

const mockUseAuth = vi.fn();
const mockUseOptionalAuth = vi.fn();

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => mockUseAuth(),
  useOptionalAuth: () => mockUseOptionalAuth(),
}));

describe('Phase 2 Career Intelligence Frontend Foundation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      accessToken: 'test-token',
      user: { user_id: 'u1', email: 'alice@example.com', full_name: 'Alice' },
    });
    mockUseOptionalAuth.mockReturnValue({
      isAuthenticated: true,
      user: { user_id: 'u1', email: 'alice@example.com', full_name: 'Alice' },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('redirects unauthenticated visitors on /career-intelligence to /login', () => {
    mockUseAuth.mockReturnValue({
      isAuthenticated: false,
      isLoading: false,
      accessToken: null,
      user: null,
    });
    render(
      <MemoryRouter initialEntries={['/career-intelligence']}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route element={<ProtectedRoute />}>
            <Route path="/career-intelligence" element={<CareerIntelligenceOverviewPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    );
    expect(screen.getByText('Login Page')).toBeInTheDocument();
  });

  it('toggles Career Intelligence dropdown in Sidebar', () => {
    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <Sidebar />
      </MemoryRouter>
    );
    const toggle = screen.getAllByRole('button', { name: /Career Intelligence/i })[0];
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getAllByText('Readiness Score').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Weekly Missions').length).toBeGreaterThan(0);
  });

  it('renders overview with incomplete profile and no fake scores', async () => {
    vi.spyOn(careerIntelligenceApi, 'getOverview').mockResolvedValue({
      readiness: {
        overall_score: null,
        status: 'incomplete_profile',
        components: [
          {
            key: 'profile_completeness',
            label: 'Profile Completeness',
            score: null,
            max_score: 20,
            status: 'incomplete',
            explanation: 'Profile has not been created yet.',
          },
        ],
        missing_inputs: ['preferred_role', 'confirmed_skills'],
        data_completeness: {
          has_profile: false,
          has_preferred_role: false,
          has_confirmed_skills: false,
          has_completed_resume: false,
          has_market_snapshots: true,
          confirmed_skills_count: 0,
          pending_skills_count: 0,
        },
        calculated_at: '2026-12-14T10:00:00Z',
      },
      missions_summary: {
        week_start: '2026-12-14',
        active_count: 0,
        completed_count: 0,
        total_count: 0,
      },
      top_skill_demand: [],
      trend_available: false,
      latest_report: null,
    });

    render(
      <MemoryRouter initialEntries={['/career-intelligence']}>
        <CareerIntelligenceOverviewPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Profile incomplete/i)).toBeInTheDocument();
    });
    expect(screen.getByText('No market skill demand data yet')).toBeInTheDocument();
    expect(screen.getByText('No weekly career reports generated yet')).toBeInTheDocument();
  });

  it('renders insufficient market data state and API error state on Readiness page', async () => {
    vi.spyOn(careerIntelligenceApi, 'getReadiness')
      .mockRejectedValueOnce(new Error('Service temporarily unavailable'))
      .mockResolvedValueOnce({
        overall_score: null,
        status: 'insufficient_market_data',
        components: [],
        missing_inputs: ['market_snapshots'],
        data_completeness: {
          has_profile: true,
          has_preferred_role: true,
          has_confirmed_skills: true,
          has_completed_resume: true,
          has_market_snapshots: false,
          confirmed_skills_count: 3,
          pending_skills_count: 0,
        },
        calculated_at: '2026-12-14T10:00:00Z',
      });

    render(
      <MemoryRouter initialEntries={['/career-intelligence/readiness']}>
        <CareerReadinessPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Unable to calculate readiness')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => {
      expect(screen.getByText('Insufficient market data for alignment')).toBeInTheDocument();
    });
  });

  it('renders empty states for missions, progress history, and weekly reports', async () => {
    vi.spyOn(weeklyMissionsApi, 'getPlan').mockResolvedValue({
      plan_id: 'p1',
      week_start: '2026-12-14',
      week_end: '2026-12-20',
      daily_minutes: 30,
      learning_mode: 'blended',
      joined_midweek: false,
      weekly_objectives: [],
      estimated_total_minutes: 0,
      assignments: [],
    });
    vi.spyOn(weeklyMissionsApi, 'getSummary').mockResolvedValue({
      week_start: '2026-12-14',
      week_end: '2026-12-20',
      has_active_plan: true,
      learning_mode: 'blended',
      daily_minutes: 30,
      total_assigned: 0,
      verified_count: 0,
      self_completed_count: 0,
      submitted_pending_count: 0,
      skipped_count: 0,
      remaining_count: 0,
      verified_pass_rate_pct: 0,
      total_skill_evidence_count: 0,
    });
    vi.spyOn(weeklyMissionsApi, 'getPreferences').mockResolvedValue({
      learning_mode: 'blended',
      daily_minutes: 30,
      difficulty_preference: 'adaptive',
      selected_technologies: [],
      updated_at: null,
    });
    vi.spyOn(weeklyMissionsApi, 'getTaxonomy').mockResolvedValue({
      categories: [],
      technologies: [],
    });
    vi.spyOn(weeklyMissionsApi, 'getSkillEvidence').mockResolvedValue({
      demonstrated_skills: [],
      recent_evidence: [],
      total_verified_evidence: 0,
      total_self_reported_evidence: 0,
    });
    vi.spyOn(careerIntelligenceApi, 'getProgress').mockResolvedValue({
      days: 90,
      snapshots: [],
      events: [],
      has_snapshots: false,
    });
    vi.spyOn(careerIntelligenceApi, 'listReports').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 6,
      total_pages: 0,
    });

    const { unmount: u1 } = render(
      <MemoryRouter>
        <WeeklyMissionsPage />
      </MemoryRouter>
    );
    await waitFor(() =>
      expect(screen.getByText("No missions in this week's plan")).toBeInTheDocument()
    );
    u1();

    const { unmount: u2 } = render(
      <MemoryRouter>
        <CareerProgressPage />
      </MemoryRouter>
    );
    await waitFor(() =>
      expect(screen.getByText('No historical readiness snapshots recorded yet')).toBeInTheDocument()
    );
    expect(screen.getByText('No career activity in this time window')).toBeInTheDocument();
    u2();

    render(
      <MemoryRouter>
        <WeeklyCareerReportPage />
      </MemoryRouter>
    );
    await waitFor(() =>
      expect(screen.getByText('No weekly career reports available yet')).toBeInTheDocument()
    );
  });

  it('disables 3D pointer transform when prefers-reduced-motion is active', () => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn().mockImplementation((query: string) => ({
        matches: query.includes('prefers-reduced-motion'),
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }))
    );

    const { container } = render(
      <DepthCard3D>
        <div>Reduced Motion Card</div>
      </DepthCard3D>
    );
    const card = container.querySelector('.ci-card-3d') as HTMLElement;
    fireEvent.mouseMove(card, { clientX: 50, clientY: 50 });
    expect(card.style.transform).toBe('');
  });

  it('skips an active mission and displays weekly report details', async () => {
    vi.spyOn(weeklyMissionsApi, 'getPlan').mockResolvedValue({
      plan_id: 'p1',
      week_start: '2026-12-14',
      week_end: '2026-12-20',
      daily_minutes: 30,
      learning_mode: 'blended',
      joined_midweek: false,
      weekly_objectives: ['Complete Python quiz'],
      estimated_total_minutes: 15,
      assignments: [
        {
          assignment_id: 'a1',
          plan_id: 'p1',
          template_id: 't1',
          slug: 'dsa-complexity-quiz',
          title: 'Algorithmic Complexity Quiz',
          description: 'Big-O quiz.',
          category_slug: 'programming-dsa',
          technology_slug: 'python',
          technology_name: 'Python',
          mission_type: 'quiz',
          difficulty: 'beginner',
          estimated_minutes: 15,
          evaluation_mode: 'deterministic_quiz',
          scheduled_date: '2026-12-15',
          day_index: 2,
          is_weekly_project: false,
          source_reason: 'role_gap',
          status: 'assigned',
          attempts_count: 0,
          completed_at: null,
          learning_objectives: ['Analyze O(1) vs O(n)'],
        },
      ],
    });
    vi.spyOn(weeklyMissionsApi, 'getSummary').mockResolvedValue({
      week_start: '2026-12-14',
      week_end: '2026-12-20',
      has_active_plan: true,
      learning_mode: 'blended',
      daily_minutes: 30,
      total_assigned: 1,
      verified_count: 0,
      self_completed_count: 0,
      submitted_pending_count: 0,
      skipped_count: 0,
      remaining_count: 1,
      verified_pass_rate_pct: 0,
      total_skill_evidence_count: 0,
    });
    vi.spyOn(weeklyMissionsApi, 'getPreferences').mockResolvedValue({
      learning_mode: 'blended',
      daily_minutes: 30,
      difficulty_preference: 'adaptive',
      selected_technologies: [],
      updated_at: null,
    });
    vi.spyOn(weeklyMissionsApi, 'getTaxonomy').mockResolvedValue({
      categories: [],
      technologies: [],
    });
    vi.spyOn(weeklyMissionsApi, 'getSkillEvidence').mockResolvedValue({
      demonstrated_skills: [],
      recent_evidence: [],
      total_verified_evidence: 0,
      total_self_reported_evidence: 0,
    });
    vi.spyOn(weeklyMissionsApi, 'skipAssignment').mockResolvedValue({
      assignment_id: 'a1',
      status: 'skipped',
    });

    const { unmount } = render(
      <MemoryRouter>
        <WeeklyMissionsPage />
      </MemoryRouter>
    );
    await waitFor(() =>
      expect(screen.getAllByText('Algorithmic Complexity Quiz').length).toBeGreaterThan(0)
    );
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    await waitFor(() => expect(screen.getAllByText('Skipped').length).toBeGreaterThan(0));
    unmount();

    vi.spyOn(careerIntelligenceApi, 'listReports').mockResolvedValue({
      items: [
        {
          report_id: 'r1',
          week_start: '2026-12-07',
          week_end: '2026-12-13',
          readiness_score: 76.5,
          readiness_delta: 3.0,
          new_matching_jobs_count: 15,
          applications_count: 2,
          missions_completed_count: 3,
          created_at: '2026-12-14T00:00:00Z',
        },
      ],
      total: 1,
      page: 1,
      page_size: 6,
      total_pages: 1,
    });
    vi.spyOn(careerIntelligenceApi, 'getReportDetail').mockResolvedValue({
      report_id: 'r1',
      week_start: '2026-12-07',
      week_end: '2026-12-13',
      readiness_score: 76.5,
      readiness_delta: 3.0,
      new_matching_jobs_count: 15,
      applications_count: 2,
      missions_completed_count: 3,
      created_at: '2026-12-14T00:00:00Z',
      report_payload: { delta_status: 'computed' },
    });

    render(
      <MemoryRouter>
        <WeeklyCareerReportPage />
      </MemoryRouter>
    );
    await waitFor(() => expect(screen.getByRole('button', { name: 'View report' })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'View report' }));
    await waitFor(() =>
      expect(screen.getByText('Report Details (2026-12-07 – 2026-12-13)')).toBeInTheDocument()
    );
  });
});
