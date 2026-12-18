export type LearningMode = 'recommended' | 'custom' | 'blended';
export type DifficultyPreference = 'adaptive' | 'beginner' | 'intermediate' | 'advanced';
export type MissionDifficulty = 'beginner' | 'intermediate' | 'advanced';
export type MissionType =
  | 'coding'
  | 'dsa'
  | 'sql'
  | 'frontend'
  | 'backend'
  | 'debugging'
  | 'cloud'
  | 'devops'
  | 'ai_ml'
  | 'deep_learning'
  | 'rag'
  | 'system_design'
  | 'github_project'
  | 'quiz';

export type EvaluationMode =
  | 'deterministic_quiz'
  | 'structured_rubric'
  | 'self_report_evidence'
  | 'deferred_sandbox';

export type SourceReason =
  | 'role_gap'
  | 'market_demand'
  | 'user_selected'
  | 'adaptive_review';

export type AssignmentStatus =
  | 'assigned'
  | 'in_progress'
  | 'submitted'
  | 'verified'
  | 'self_completed'
  | 'skipped'
  | 'expired';

export type SubmissionType =
  | 'quiz'
  | 'code'
  | 'sql'
  | 'url'
  | 'design_doc'
  | 'self_report';

export type EvaluationStatus = 'pending' | 'passed' | 'failed' | 'needs_review' | 'error';
export type ExecutionStatus =
  | 'queued'
  | 'running'
  | 'passed'
  | 'failed'
  | 'timed_out'
  | 'rejected'
  | 'infrastructure_error';
export type EvidenceLevel = 'self_reported' | 'automated_verified' | 'project_verified';
export type ProficiencySignal = 'emerging' | 'practiced' | 'demonstrated';

export interface LearningCategoryItem {
  category_id: string;
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
}

export interface LearningTechnologyItem {
  technology_id: string;
  category_id: string;
  category_slug: string;
  category_name: string;
  canonical_skill_id: number | null;
  slug: string;
  name: string;
  description: string | null;
}

export interface TaxonomyResponse {
  categories: LearningCategoryItem[];
  technologies: LearningTechnologyItem[];
}

export interface SelectedTechnologyItem {
  technology_id: string;
  slug: string;
  name: string;
  category_slug: string;
  priority: number;
}

export interface TechnologySelectionInput {
  technology_id: string;
  priority: number;
}

export interface LearningPreferencesResponse {
  learning_mode: LearningMode;
  daily_minutes: 15 | 30 | 45 | 60;
  difficulty_preference: DifficultyPreference;
  selected_technologies: SelectedTechnologyItem[];
  updated_at: string | null;
}

export interface UpdateLearningPreferencesRequest {
  learning_mode: LearningMode;
  daily_minutes: 15 | 30 | 45 | 60;
  difficulty_preference: DifficultyPreference;
  selected_technologies: TechnologySelectionInput[];
}

export interface MissionCatalogueItem {
  template_id: string;
  slug: string;
  category_slug: string;
  category_name: string;
  technology_slug: string;
  technology_name: string;
  canonical_skill_id: number | null;
  title: string;
  description: string;
  mission_type: MissionType;
  difficulty: MissionDifficulty;
  estimated_minutes: number;
  evaluation_mode: EvaluationMode;
  is_weekly_project: boolean;
}

export interface MissionCatalogueResponse {
  items: MissionCatalogueItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PublicQuizChoice {
  id: string;
  text: string;
}

export interface PublicQuizQuestion {
  id: string;
  order: number;
  prompt: string;
  choices: PublicQuizChoice[];
  context?: string | null;
}

export interface MissionDetailResponse extends MissionCatalogueItem {
  learning_objectives: string[];
  prerequisites: string[];
  instructions_md: string;
  hints: string[];
  resources: string[];
  acceptance_criteria: string[];
  quiz_questions?: PublicQuizQuestion[];
  supported_languages?: string[];
  sql_dialect?: string | null;
}

export interface MissionAssignmentItem {
  assignment_id: string;
  plan_id: string;
  template_id: string;
  slug: string;
  title: string;
  description: string;
  category_slug: string;
  technology_slug: string;
  technology_name: string;
  mission_type: MissionType;
  difficulty: MissionDifficulty;
  estimated_minutes: number;
  evaluation_mode: EvaluationMode;
  scheduled_date: string;
  day_index: number;
  is_weekly_project: boolean;
  source_reason: SourceReason;
  status: AssignmentStatus;
  attempts_count: number;
  completed_at: string | null;
  learning_objectives: string[];
  recommendation_reason?: string | null;
  addressed_skill_name?: string | null;
  market_job_count?: number | null;
  market_company_count?: number | null;
  market_snapshot_date?: string | null;
  market_demand_delta_pct?: number | null;
}

export interface AssignmentDetailResponse extends MissionAssignmentItem {
  prerequisites: string[];
  instructions_md: string;
  hints: string[];
  resources: string[];
  acceptance_criteria: string[];
  quiz_questions?: PublicQuizQuestion[];
  supported_languages?: string[];
  sql_dialect?: string | null;
}

export interface WeeklyPlanResponse {
  plan_id: string;
  week_start: string;
  week_end: string;
  daily_minutes: 15 | 30 | 45 | 60;
  learning_mode: LearningMode;
  joined_midweek: boolean;
  weekly_objectives: string[];
  estimated_total_minutes: number;
  assignments: MissionAssignmentItem[];
}

export interface GenerateWeeklyPlanRequest {
  week_start?: string;
  force_regenerate_pending?: boolean;
}

export interface SkipAssignmentResponse {
  assignment_id: string;
  status: AssignmentStatus;
}

export interface CreateSubmissionRequest {
  submission_type: SubmissionType;
  payload: Record<string, unknown>;
  idempotency_key?: string;
}

export interface SubmissionItem {
  submission_id: string;
  assignment_id: string;
  attempt_number: number;
  submission_type: SubmissionType;
  payload: Record<string, unknown>;
  evaluation_status: EvaluationStatus;
  execution_status?: ExecutionStatus | null;
  execution_job_id?: string | null;
  execution_provider?: string | null;
  score: number | null;
  feedback: Record<string, unknown>;
  evaluated_at: string | null;
  created_at: string;
}

export interface SubmissionStatusResponse {
  submission: SubmissionItem;
  assignment_status: AssignmentStatus;
  evidence_recorded: boolean;
  evidence_level: EvidenceLevel | null;
}

export interface ExecutionCapabilitiesResponse {
  provider_configured: boolean;
  provider_name: string;
  supported_languages: string[];
  supported_sql_dialects: string[];
  timeout_seconds: number;
  max_output_bytes: number;
  code_unavailable_reason?: string | null;
  sql_unavailable_reason?: string | null;
}

export interface PathwayStepItem {
  template_id: string;
  slug: string;
  title: string;
  difficulty: MissionDifficulty;
  estimated_minutes: number;
  evaluation_mode: EvaluationMode;
  step_order: number;
  status:
    | 'completed_verified'
    | 'self_completed'
    | 'in_progress'
    | 'available'
    | 'locked_prerequisite';
  is_prerequisite_met: boolean;
}

export interface SkillGapPathwayItem {
  skill_id: number;
  skill_name: string;
  market_job_count: number;
  market_company_count: number;
  demand_delta_pct: number | null;
  coverage_status: 'available' | 'unavailable';
  technology_name: string | null;
  steps: PathwayStepItem[];
}

export interface SkillGapPathwaysResponse {
  market_data_available: boolean;
  market_snapshot_date: string | null;
  comparison_snapshot_date: string | null;
  market_data_stale: boolean;
  active_jobs_population: number;
  target_role: string | null;
  pathways: SkillGapPathwayItem[];
}

export interface SubmissionCreateResponse {
  submission: SubmissionItem;
  assignment_status: AssignmentStatus;
  attempts_count: number;
  evidence_recorded: boolean;
  evidence_level: EvidenceLevel | null;
}

export interface SubmissionListResponse {
  assignment_id: string;
  items: SubmissionItem[];
  total: number;
}

export interface SkillEvidenceSummaryItem {
  skill_id: number;
  skill_name: string;
  verified_count: number;
  self_reported_count: number;
  distinct_missions_count: number;
  highest_difficulty: MissionDifficulty;
  proficiency_signal: ProficiencySignal;
  is_profile_confirmed?: boolean;
  latest_verified_at: string;
}

export interface VerifiedChallengeItem {
  evidence_id: string;
  skill_id: number;
  skill_name: string;
  assignment_id: string;
  submission_id: string;
  mission_slug: string;
  mission_title: string;
  evidence_level: EvidenceLevel;
  difficulty: MissionDifficulty;
  verified_at: string;
}

export interface SkillEvidenceResponse {
  demonstrated_skills: SkillEvidenceSummaryItem[];
  recent_evidence: VerifiedChallengeItem[];
  total_verified_evidence: number;
  total_self_reported_evidence: number;
}

export interface WeeklyMissionsSummaryResponse {
  week_start: string;
  week_end: string;
  has_active_plan: boolean;
  learning_mode: LearningMode;
  daily_minutes: 15 | 30 | 45 | 60;
  total_assigned: number;
  verified_count: number;
  self_completed_count: number;
  submitted_pending_count: number;
  skipped_count: number;
  remaining_count: number;
  verified_pass_rate_pct: number;
  total_skill_evidence_count: number;
}
