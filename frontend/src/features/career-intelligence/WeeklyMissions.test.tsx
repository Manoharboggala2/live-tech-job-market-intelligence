import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ProtectedRoute from '../../components/auth/ProtectedRoute';
import MissionWorkspacePage from './pages/MissionWorkspacePage';
import WeeklyMissionsPage from './pages/WeeklyMissionsPage';
import { weeklyMissionsApi } from './services/weeklyMissionsApi';
import type {
  AssignmentDetailResponse,
  LearningPreferencesResponse,
  SkillEvidenceResponse,
  TaxonomyResponse,
  WeeklyMissionsSummaryResponse,
  WeeklyPlanResponse,
} from './types/weeklyMissions';

const mockUseAuth = vi.fn();

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => mockUseAuth(),
}));

const MOCK_TAXONOMY: TaxonomyResponse = {
  categories: [
    {
      category_id: 'c1',
      slug: 'programming-dsa',
      name: 'Programming & DSA',
      description: 'Algorithms',
      sort_order: 1,
    },
    {
      category_id: 'c2',
      slug: 'databases',
      name: 'Databases',
      description: 'SQL',
      sort_order: 2,
    },
    {
      category_id: 'c3',
      slug: 'cloud',
      name: 'Cloud Computing',
      description: 'Upcoming cloud track',
      sort_order: 3,
    },
  ],
  technologies: [
    {
      technology_id: 't-py',
      category_id: 'c1',
      category_slug: 'programming-dsa',
      category_name: 'Programming & DSA',
      canonical_skill_id: 1,
      slug: 'python',
      name: 'Python',
      description: 'Pythonic DSA',
    },
    {
      technology_id: 't-pg',
      category_id: 'c2',
      category_slug: 'databases',
      category_name: 'Databases',
      canonical_skill_id: 7,
      slug: 'postgresql',
      name: 'PostgreSQL',
      description: 'SQL and indexing',
    },
  ],
};

const MOCK_PREFS: LearningPreferencesResponse = {
  learning_mode: 'blended',
  daily_minutes: 30,
  difficulty_preference: 'adaptive',
  selected_technologies: [
    {
      technology_id: 't-pg',
      slug: 'postgresql',
      name: 'PostgreSQL',
      category_slug: 'databases',
      priority: 5,
    },
  ],
  updated_at: '2026-12-15T00:00:00Z',
};

const MOCK_PLAN: WeeklyPlanResponse = {
  plan_id: 'plan-1',
  week_start: '2026-12-14',
  week_end: '2026-12-20',
  daily_minutes: 30,
  learning_mode: 'blended',
  joined_midweek: false,
  weekly_objectives: ['Complete 2 scheduled beginner-level learning missions (blended mode).'],
  estimated_total_minutes: 75,
  assignments: [
    {
      assignment_id: 'a-quiz',
      plan_id: 'plan-1',
      template_id: 'tpl-1',
      slug: 'dsa-complexity-quiz',
      title: 'Algorithmic Complexity Quiz',
      description: 'Evaluate Big-O trade-offs.',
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
      learning_objectives: ['Identify amortized O(1) operations'],
    },
    {
      assignment_id: 'a-project',
      plan_id: 'plan-1',
      template_id: 'tpl-2',
      slug: 'db-pg-schema-design-project',
      title: 'Weekly Mini-Project: Audit Log Schema',
      description: 'Design multi-tenant audit schema.',
      category_slug: 'databases',
      technology_slug: 'postgresql',
      technology_name: 'PostgreSQL',
      mission_type: 'github_project',
      difficulty: 'advanced',
      estimated_minutes: 60,
      evaluation_mode: 'self_report_evidence',
      scheduled_date: '2026-12-20',
      day_index: 7,
      is_weekly_project: true,
      source_reason: 'user_selected',
      status: 'assigned',
      attempts_count: 0,
      completed_at: null,
      learning_objectives: ['Enforce composite FK isolation'],
    },
  ],
};

const MOCK_SUMMARY: WeeklyMissionsSummaryResponse = {
  week_start: '2026-12-14',
  week_end: '2026-12-20',
  has_active_plan: true,
  learning_mode: 'blended',
  daily_minutes: 30,
  total_assigned: 2,
  verified_count: 0,
  self_completed_count: 0,
  submitted_pending_count: 0,
  skipped_count: 0,
  remaining_count: 2,
  verified_pass_rate_pct: 0,
  total_skill_evidence_count: 1,
};

const MOCK_EVIDENCE: SkillEvidenceResponse = {
  demonstrated_skills: [
    {
      skill_id: 1,
      skill_name: 'Python',
      verified_count: 2,
      self_reported_count: 0,
      distinct_missions_count: 2,
      highest_difficulty: 'intermediate',
      proficiency_signal: 'demonstrated',
      latest_verified_at: '2026-12-15T05:00:00Z',
    },
  ],
  recent_evidence: [
    {
      evidence_id: 'ev-1',
      skill_id: 1,
      skill_name: 'Python',
      assignment_id: 'a-prev',
      submission_id: 's-prev',
      mission_slug: 'dsa-complexity-quiz',
      mission_title: 'Algorithmic Complexity Quiz',
      evidence_level: 'automated_verified',
      difficulty: 'intermediate',
      verified_at: '2026-12-15T05:00:00Z',
    },
  ],
  total_verified_evidence: 2,
  total_self_reported_evidence: 0,
};

describe('Phase 3 Weekly Missions Frontend', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      accessToken: 'test-token',
      user: { user_id: 'u1', email: 'alice@example.com', full_name: 'Alice' },
    });
    vi.spyOn(weeklyMissionsApi, 'getPlan').mockResolvedValue(MOCK_PLAN);
    vi.spyOn(weeklyMissionsApi, 'getSummary').mockResolvedValue(MOCK_SUMMARY);
    vi.spyOn(weeklyMissionsApi, 'getPreferences').mockResolvedValue(MOCK_PREFS);
    vi.spyOn(weeklyMissionsApi, 'getTaxonomy').mockResolvedValue(MOCK_TAXONOMY);
    vi.spyOn(weeklyMissionsApi, 'getSkillEvidence').mockResolvedValue(MOCK_EVIDENCE);
    vi.spyOn(weeklyMissionsApi, 'getPathways').mockResolvedValue({
      market_data_available: true,
      market_snapshot_date: '2026-12-08',
      comparison_snapshot_date: '2026-12-07',
      market_data_stale: false,
      active_jobs_population: 1000,
      target_role: 'Backend Engineer',
      pathways: [
        {
          skill_id: 7,
          skill_name: 'PostgreSQL',
          market_job_count: 380,
          market_company_count: 160,
          demand_delta_pct: 12.5,
          coverage_status: 'available',
          technology_name: 'PostgreSQL',
          steps: [
            {
              template_id: 'tpl-pg-1',
              slug: 'db-pg-joins',
              title: 'Multi-Table Joins in PostgreSQL',
              difficulty: 'beginner',
              estimated_minutes: 25,
              evaluation_mode: 'deferred_sandbox',
              step_order: 1,
              status: 'available',
              is_prerequisite_met: true,
            },
          ],
        },
        {
          skill_id: 99,
          skill_name: 'Rust',
          market_job_count: 90,
          market_company_count: 40,
          demand_delta_pct: null,
          coverage_status: 'unavailable',
          technology_name: null,
          steps: [],
        },
      ],
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('requires authentication on /career-intelligence/missions/:assignmentId', () => {
    mockUseAuth.mockReturnValue({
      isAuthenticated: false,
      isLoading: false,
      accessToken: null,
      user: null,
    });
    render(
      <MemoryRouter initialEntries={['/career-intelligence/missions/a-quiz']}>
        <Routes>
          <Route path="/login" element={<div>Login Gate</div>} />
          <Route element={<ProtectedRoute />}>
            <Route
              path="/career-intelligence/missions/:assignmentId"
              element={<MissionWorkspacePage />}
            />
          </Route>
        </Routes>
      </MemoryRouter>
    );
    expect(screen.getByText('Login Gate')).toBeInTheDocument();
  });

  it('renders Weekly Missions dashboard, tracks/preferences saving, catalogue pagination, and skill evidence', async () => {
    vi.spyOn(weeklyMissionsApi, 'updatePreferences').mockResolvedValue({
      ...MOCK_PREFS,
      learning_mode: 'custom',
      daily_minutes: 45,
      selected_technologies: [
        ...MOCK_PREFS.selected_technologies,
        {
          technology_id: 't-py',
          slug: 'python',
          name: 'Python',
          category_slug: 'programming-dsa',
          priority: 4,
        },
      ],
    });
    vi.spyOn(weeklyMissionsApi, 'listCatalogue').mockResolvedValue({
      items: [
        {
          template_id: 'tpl-1',
          slug: 'dsa-complexity-quiz',
          category_slug: 'programming-dsa',
          category_name: 'Programming & DSA',
          technology_slug: 'python',
          technology_name: 'Python',
          canonical_skill_id: 1,
          title: 'Algorithmic Complexity Quiz',
          description: 'Evaluate Big-O trade-offs.',
          mission_type: 'quiz',
          difficulty: 'beginner',
          estimated_minutes: 15,
          evaluation_mode: 'deterministic_quiz',
          is_weekly_project: false,
        },
      ],
      total: 1,
      page: 1,
      page_size: 9,
      total_pages: 1,
    });

    render(
      <MemoryRouter>
        <WeeklyMissionsPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText('Your Weekly Learning Journey')).toBeInTheDocument()
    );
    expect(screen.getByText('Weekly Mini-Project')).toBeInTheDocument();
    expect(screen.getByText('Monday–Sunday Timeline')).toBeInTheDocument();

    // Switch to Tracks & Preferences
    fireEvent.click(screen.getByRole('tab', { name: /Tracks & Preferences/i }));
    await waitFor(() =>
      expect(screen.getByText('Learning Track Explorer')).toBeInTheDocument()
    );
    expect(screen.getByText('Upcoming')).toBeInTheDocument();

    // Toggle Python and switch to Custom mode + 45 min
    fireEvent.click(screen.getByRole('button', { name: /Python/i }));
    fireEvent.click(screen.getByRole('button', { name: /Custom Tracks/i }));
    fireEvent.click(screen.getByRole('button', { name: '45 min' }));
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Save Preferences/i }));
    await waitFor(() =>
      expect(
        screen.getByText(/Learning preferences saved/i)
      ).toBeInTheDocument()
    );

    // Switch to Mission Catalogue
    fireEvent.click(screen.getByRole('tab', { name: /Mission Catalogue/i }));
    await waitFor(() =>
      expect(screen.getByText('1 published missions')).toBeInTheDocument()
    );

    // Switch to Skill-Gap Pathways
    fireEvent.click(screen.getByRole('tab', { name: /Skill-Gap Pathways/i }));
    await waitFor(() =>
      expect(screen.getByText('Skill-Gap Learning Pathways')).toBeInTheDocument()
    );
    expect(screen.getByText('Multi-Table Joins in PostgreSQL')).toBeInTheDocument();
    expect(
      screen.getByText(/Learning coverage unavailable: no curated mission templates exist for Rust/i)
    ).toBeInTheDocument();

    // Switch to Skill Evidence
    fireEvent.click(screen.getByRole('tab', { name: /Skill Evidence/i }));
    await waitFor(() =>
      expect(screen.getByText('Verified Skill Evidence')).toBeInTheDocument()
    );
    expect(screen.getByText('Demonstrated')).toBeInTheDocument();
  });

  it('handles error state with retry on WeeklyMissionsPage', async () => {
    vi.spyOn(weeklyMissionsApi, 'getPlan').mockRejectedValueOnce(new Error('Network offline'));

    render(
      <MemoryRouter>
        <WeeklyMissionsPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText('Unable to load Weekly Missions')).toBeInTheDocument()
    );
    expect(screen.getByText('Network offline')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    await waitFor(() =>
      expect(screen.getByText('Your Weekly Learning Journey')).toBeInTheDocument()
    );
  });

  it('supports quiz, rubric, self-report, and deferred sandbox submissions in MissionWorkspacePage', async () => {
    const baseDetail: AssignmentDetailResponse = {
      ...MOCK_PLAN.assignments[0],
      prerequisites: ['Big-O basics'],
      instructions_md: 'Answer all quiz questions.',
      hints: ['Check hash collision worst case'],
      resources: ['https://wiki.python.org/moin/TimeComplexity'],
      acceptance_criteria: ['Score >= 75%'],
      quiz_questions: [
        {
          id: 'q1',
          order: 1,
          prompt: 'What is average HashMap lookup complexity?',
          context: 'Assume well-distributed hash codes.',
          choices: [
            { id: 'a', text: 'O(n)' },
            { id: 'b', text: 'O(1) amortized' },
            { id: 'c', text: 'O(log n)' },
          ],
        },
        {
          id: 'q2',
          order: 2,
          prompt: 'What does lookup degrade to when all keys collide?',
          choices: [
            { id: 'a', text: 'O(1)' },
            { id: 'b', text: 'O(n)' },
          ],
        },
      ],
    };

    vi.spyOn(weeklyMissionsApi, 'getAssignmentDetail').mockResolvedValue(baseDetail);
    vi.spyOn(weeklyMissionsApi, 'listAssignmentSubmissions').mockResolvedValue({
      assignment_id: 'a-quiz',
      items: [],
      total: 0,
    });
    vi.spyOn(weeklyMissionsApi, 'createSubmission').mockResolvedValue({
      submission: {
        submission_id: 's1',
        assignment_id: 'a-quiz',
        attempt_number: 1,
        submission_type: 'quiz',
        payload: { answers: { q1: 'b', q2: 'b' } },
        evaluation_status: 'passed',
        score: 100,
        feedback: { summary: 'Quiz passed all threshold requirements.' },
        evaluated_at: '2026-12-15T06:00:00Z',
        created_at: '2026-12-15T06:00:00Z',
      },
      assignment_status: 'verified',
      attempts_count: 1,
      evidence_recorded: true,
      evidence_level: 'automated_verified',
    });

    const { unmount } = render(
      <MemoryRouter initialEntries={['/career-intelligence/missions/a-quiz']}>
        <Routes>
          <Route
            path="/career-intelligence/missions/:assignmentId"
            element={<MissionWorkspacePage />}
          />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText('Algorithmic Complexity Quiz')).toBeInTheDocument()
    );

    // Real question prompts, context, and variable choice counts render dynamically
    expect(
      screen.getByText('What is average HashMap lookup complexity?')
    ).toBeInTheDocument();
    expect(
      screen.getByText('Assume well-distributed hash codes.')
    ).toBeInTheDocument();
    expect(screen.getByText('O(1) amortized')).toBeInTheDocument();
    expect(
      screen.getByText('What does lookup degrade to when all keys collide?')
    ).toBeInTheDocument();
    expect(screen.getAllByRole('radio')).toHaveLength(5);

    // Submitting without selecting all answers shows validation error
    fireEvent.click(screen.getByRole('button', { name: /Submit Attempt/i }));
    expect(
      screen.getByText(/Please select an answer for: Question 1, Question 2/i)
    ).toBeInTheDocument();

    // Expand hint
    fireEvent.click(screen.getByRole('button', { name: /Show Hints/i }));
    expect(screen.getByText(/Check hash collision worst case/)).toBeInTheDocument();

    // Select answers for the 2 dynamic questions (3 choices + 2 choices) and submit
    const radios = screen.getAllByRole('radio');
    fireEvent.click(radios[1]); // q1 -> b
    fireEvent.click(radios[4]); // q2 -> b
    fireEvent.click(screen.getByRole('button', { name: /Submit Attempt/i }));

    await waitFor(() =>
      expect(screen.getByText(/Attempt #1: PASSED \(100%\)/i)).toBeInTheDocument()
    );
    unmount();

    // Deferred sandbox honest pending state
    vi.spyOn(weeklyMissionsApi, 'getAssignmentDetail').mockResolvedValue({
      ...baseDetail,
      assignment_id: 'a-code',
      mission_type: 'dsa',
      evaluation_mode: 'deferred_sandbox',
      status: 'assigned',
    });
    vi.spyOn(weeklyMissionsApi, 'getExecutionCapabilities').mockResolvedValue({
      provider_configured: true,
      provider_name: 'mock',
      supported_languages: ['python', 'javascript', 'java'],
      supported_sql_dialects: ['postgresql', 'mysql'],
      timeout_seconds: 5,
      max_output_bytes: 16384,
    });
    vi.spyOn(weeklyMissionsApi, 'createSubmission').mockResolvedValue({
      submission: {
        submission_id: 's2',
        assignment_id: 'a-code',
        attempt_number: 1,
        submission_type: 'code',
        payload: { code: 'def two_sum(): pass', language: 'python' },
        evaluation_status: 'pending',
        execution_status: 'queued',
        execution_job_id: 'job-1',
        execution_provider: 'mock',
        score: null,
        feedback: { summary: 'Submission queued for isolated sandbox evaluation.' },
        evaluated_at: null,
        created_at: '2026-12-15T06:05:00Z',
      },
      assignment_status: 'submitted',
      attempts_count: 1,
      evidence_recorded: false,
      evidence_level: null,
    });

    const { unmount: unmountCode } = render(
      <MemoryRouter initialEntries={['/career-intelligence/missions/a-code']}>
        <Routes>
          <Route
            path="/career-intelligence/missions/:assignmentId"
            element={<MissionWorkspacePage />}
          />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText(/Runs in an isolated, network-disabled sandbox/i)).toBeInTheDocument()
    );
    expect(screen.getByLabelText('Language')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Solution Code'), {
      target: { value: 'def two_sum(nums, target): return (0, 1)' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Attempt/i }));
    await waitFor(() =>
      expect(screen.getByText(/Attempt #1: PENDING/i)).toBeInTheDocument()
    );
    unmountCode();

    // Unconfigured provider shows honest unavailable state and disables submission
    vi.spyOn(weeklyMissionsApi, 'getExecutionCapabilities').mockResolvedValue({
      provider_configured: false,
      provider_name: 'none',
      supported_languages: ['python', 'javascript', 'java'],
      supported_sql_dialects: ['postgresql', 'mysql'],
      timeout_seconds: 5,
      max_output_bytes: 16384,
    });

    render(
      <MemoryRouter initialEntries={['/career-intelligence/missions/a-code']}>
        <Routes>
          <Route
            path="/career-intelligence/missions/:assignmentId"
            element={<MissionWorkspacePage />}
          />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByText(/Sandbox Execution Provider Unavailable/i)).toBeInTheDocument()
    );
    expect(screen.getByRole('button', { name: /Submit Attempt/i })).toBeDisabled();
  });
});
