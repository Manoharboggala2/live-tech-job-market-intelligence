export type ReadinessStatus = 'ready' | 'incomplete_profile' | 'insufficient_market_data';
export type ComponentStatus = 'scored' | 'incomplete' | 'unavailable';
export type MissionStatus = 'active' | 'completed' | 'dismissed' | 'expired';
export type UserSkillPresence = 'confirmed' | 'pending_review' | 'rejected' | 'missing';

export interface ReadinessComponent {
  key: string;
  label: string;
  score: number | null;
  max_score: number;
  status: ComponentStatus;
  explanation: string;
}

export interface DataCompleteness {
  has_profile: boolean;
  has_preferred_role: boolean;
  has_confirmed_skills: boolean;
  has_completed_resume: boolean;
  has_market_snapshots: boolean;
  confirmed_skills_count: number;
  pending_skills_count: number;
}

export interface CareerReadinessResponse {
  overall_score: number | null;
  status: ReadinessStatus;
  components: ReadinessComponent[];
  missing_inputs: string[];
  data_completeness: DataCompleteness;
  calculated_at: string;
}

export interface MissionItem {
  mission_id: string;
  week_start: string;
  mission_code: string;
  title: string;
  description: string | null;
  target_value: number;
  current_value: number;
  progress_percentage: number;
  status: MissionStatus;
  completed_at: string | null;
}

export interface MissionsListResponse {
  week_start: string;
  week_end: string;
  items: MissionItem[];
  completed_count: number;
  total_count: number;
}

export interface MissionDismissResponse {
  mission_id: string;
  status: MissionStatus;
}

export interface SkillDemandRadarItem {
  skill_id: number;
  skill_name: string;
  category: string | null;
  job_count: number;
  share_percent: number;
  previous_job_count: number | null;
  trend_delta_percent: number | null;
  user_skill_status: UserSkillPresence;
}

export interface SkillDemandRadarResponse {
  snapshot_date: string | null;
  comparison_snapshot_date: string | null;
  trend_available: boolean;
  population_jobs: number;
  items: SkillDemandRadarItem[];
}

export interface ReadinessSnapshotPoint {
  snapshot_date: string;
  overall_score: number | null;
  confirmed_skills_count: number;
}

export interface CareerActivityEvent {
  event_type: string;
  title: string;
  detail: string | null;
  occurred_at: string;
}

export interface CareerProgressResponse {
  days: number;
  snapshots: ReadinessSnapshotPoint[];
  events: CareerActivityEvent[];
  has_snapshots: boolean;
}

export interface WeeklyReportSummary {
  report_id: string;
  week_start: string;
  week_end: string;
  readiness_score: number | null;
  readiness_delta: number | null;
  new_matching_jobs_count: number;
  applications_count: number;
  missions_completed_count: number;
  created_at: string;
}

export interface WeeklyReportDetail extends WeeklyReportSummary {
  report_payload: Record<string, unknown>;
}

export interface WeeklyReportsListResponse {
  items: WeeklyReportSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface MissionsOverviewSummary {
  week_start: string;
  active_count: number;
  completed_count: number;
  total_count: number;
}

export interface CareerOverviewResponse {
  readiness: CareerReadinessResponse;
  missions_summary: MissionsOverviewSummary;
  top_skill_demand: SkillDemandRadarItem[];
  trend_available: boolean;
  latest_report: WeeklyReportSummary | null;
}
