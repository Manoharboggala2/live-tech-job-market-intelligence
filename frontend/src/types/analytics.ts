export type WorkModeFilter = 'remote' | 'hybrid' | 'on_site' | 'unknown';

export interface AnalyticsFilterParams {
  snapshot_date?: string;
  country?: string;
  work_mode?: WorkModeFilter | '';
  source?: string;
  employment_type?: string;
}

export interface BreakdownItem {
  label: string;
  count: number;
}

export interface CountryBreakdownItem {
  country_code: string;
  country_name: string;
  count: number;
}

export interface SourceFreshnessItem {
  source_name: string;
  last_success_at: string | null;
  records_extracted: number;
}

export interface FreshnessMetadata {
  snapshot_dates_available: number;
  latest_etl_run_at: string | null;
  latest_etl_status?: string | null;
  sources: SourceFreshnessItem[];
}

export interface OverviewResponse {
  snapshot_date: string;
  total_jobs: number;
  by_source: BreakdownItem[];
  by_work_mode: BreakdownItem[];
  by_employment_type: BreakdownItem[];
  by_location: CountryBreakdownItem[];
  by_company: BreakdownItem[];
  freshness: FreshnessMetadata;
}

export interface SkillDemandRow {
  skill_id: number;
  skill_name: string;
  category: string | null;
  job_count: number;
  demand_percentage: number;
}

export interface SkillsListResponse {
  snapshot_date: string;
  population_jobs: number;
  page: number;
  page_size: number;
  total_skills: number;
  items: SkillDemandRow[];
}

export interface SkillJobItem {
  job_id: number;
  title: string;
  company_name: string;
  source_name: string;
  country_code: string;
  country_name: string;
  work_mode: string;
  employment_type: string;
  posted_date: string | null;
  job_url: string | null;
}

export interface SkillDetailResponse {
  snapshot_date: string;
  skill_id: number;
  skill_name: string;
  category: string | null;
  demand_count: number;
  jobs: SkillJobItem[];
}

export interface LocationRow {
  country_code: string;
  country_name: string;
  location_category: string;
  total_jobs: number;
  remote_jobs: number;
  hybrid_jobs: number;
  on_site_jobs: number;
}

export interface LocationsResponse {
  snapshot_date: string;
  items: LocationRow[];
}

export interface CompanyRow {
  company_id: number;
  company_name: string;
  job_count: number;
  top_skills: string[];
}

export interface CompaniesResponse {
  snapshot_date: string;
  items: CompanyRow[];
}

export interface SourceCoverageItem {
  source_name: string;
  core_jobs: number;
}

export interface DataQualityResponse {
  total_core_jobs: number;
  jobs_with_valid_url: number;
  jobs_missing_location: number;
  jobs_missing_skills: number;
  cross_source_duplicate_candidates: number;
  salary_coverage_count: number;
  snapshot_dates_count: number;
  latest_snapshot_date: string | null;
  latest_snapshot_jobs: number;
  source_coverage: SourceCoverageItem[];
  summary_notes: string[];
}

export interface CountryOption {
  code: string;
  name: string;
}

export interface FiltersMetadataResponse {
  sources: string[];
  work_modes: string[];
  employment_types: string[];
  countries: CountryOption[];
  snapshot_dates: string[];
  skill_categories: string[];
}
