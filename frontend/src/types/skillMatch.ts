export type SkillMatchSort = 'match_desc' | 'newest';

export interface SkillRefItem {
  skill_id: number;
  name: string;
  category: string | null;
}

export interface MissingSkillGapItem {
  skill_id: number;
  name: string;
  category: string | null;
  missing_in_jobs_count: number;
}

export interface SkillMatchSummaryResponse {
  confirmed_skills_count: number;
  pending_review_skills_count: number;
  confirmed_skills: SkillRefItem[];
  total_active_jobs: number;
  jobs_with_skills_count: number;
  matching_jobs_count: number;
  strong_matches_count: number;
  average_match_percentage: number;
  top_missing_skills: MissingSkillGapItem[];
  formula: string;
}

export interface JobSkillMatchCard {
  job_id: number;
  title: string;
  company_name: string;
  location_label: string;
  country_code: string;
  work_mode: string;
  employment_type: string;
  experience_level: string;
  posted_date: string | null;
  job_url: string | null;
  match_percentage: number;
  matched_count: number;
  total_required_skills: number;
  has_skill_requirements: boolean;
  matching_skills: SkillRefItem[];
  missing_required_skills: SkillRefItem[];
}

export interface JobSkillMatchListResponse {
  items: JobSkillMatchCard[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  confirmed_skills_count: number;
}

export interface JobSkillMatchDetailResponse {
  job_id: number;
  title: string;
  company_name: string;
  location_label: string;
  country_code: string;
  work_mode: string;
  employment_type: string;
  experience_level: string;
  posted_date: string | null;
  job_url: string | null;
  description: string | null;
  match_percentage: number;
  matched_count: number;
  total_required_skills: number;
  has_skill_requirements: boolean;
  matching_skills: SkillRefItem[];
  missing_required_skills: SkillRefItem[];
  additional_matching_skills: SkillRefItem[];
  suggested_skills_to_learn: SkillRefItem[];
  formula: string;
}
