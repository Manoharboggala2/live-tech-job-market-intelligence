export type JobSortOption =
  | 'newest'
  | 'oldest'
  | 'title_asc'
  | 'company_asc';

export type ExperienceLevel =
  | 'fresher'
  | 'internship'
  | 'junior'
  | 'mid'
  | 'senior'
  | 'not_specified';

export type ExperienceClassificationStatus =
  | 'confirmed'
  | 'ambiguous'
  | 'not_specified';

export interface JobSkillBadge {
  skill_id: number;
  name: string;
  category: string | null;
}

export interface JobSummaryItem {
  job_id: number;
  title: string;
  company_id: number;
  company_name: string;
  country_code: string;
  country_name: string;
  city: string | null;
  location_label: string;
  technology_role: string;
  employment_type: string;
  work_mode: string;
  posted_date: string | null;
  first_seen_at: string;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  salary_period: string | null;
  source_name: string;
  job_url: string | null;
  experience_level?: ExperienceLevel | string;
  experience_classification_status?: ExperienceClassificationStatus | string;
  experience_required_years_min?: number | null;
  experience_required_years_max?: number | null;
  skills: JobSkillBadge[];
}

export interface JobDetailResponse extends JobSummaryItem {
  description: string | null;
  is_active: boolean;
  last_seen_at: string;
  company_website_url: string | null;
  experience_classification_reason?: string | null;
  experience_evidence?: string | null;
}

export interface JobsListResponse {
  items: JobSummaryItem[];
  total_count: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface JobFilterOption {
  value: string;
  label: string;
  count: number;
}

export interface JobFiltersResponse {
  countries: JobFilterOption[];
  cities: JobFilterOption[];
  companies: JobFilterOption[];
  skills: JobFilterOption[];
  roles: string[];
  employment_types: string[];
  work_modes: string[];
  sources: string[];
  experience_levels?: JobFilterOption[];
}

export interface JobsSearchParams {
  q?: string;
  include_descriptions?: boolean;
  country?: string;
  city?: string;
  company?: string;
  skills?: string[];
  role?: string;
  employment_type?: string;
  work_mode?: string;
  source?: string;
  experience_level?: string;
  posted_within_days?: number;
  sort?: JobSortOption;
  page?: number;
  page_size?: number;
}
