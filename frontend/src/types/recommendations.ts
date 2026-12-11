import type { SkillRefItem } from './skillMatch';

export type RecommendationSort = 'score_desc' | 'newest';
export type FeedbackValue = 'relevant' | 'not_relevant' | 'already_applied';

export interface RecommendationScoreBreakdown {
  skill_score: number;
  title_score: number;
  experience_score: number;
  location_score: number;
  activity_freshness_score: number;
}

export interface RecommendationItem {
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
  recommendation_score: number;
  skill_match_percentage: number;
  experience_compatibility: string;
  title_relevance: string;
  location_compatibility: string;
  matching_skills: SkillRefItem[];
  missing_required_skills: SkillRefItem[];
  explanation: string;
  breakdown: RecommendationScoreBreakdown;
  user_feedback: FeedbackValue | null;
}

export interface RecommendationListResponse {
  items: RecommendationItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_sufficient_profile: boolean;
}

export interface RecommendationDetailResponse extends RecommendationItem {
  description: string | null;
  additional_matching_skills: SkillRefItem[];
  formula_summary: string;
}

export interface RecommendationSummaryResponse {
  total_recommendations: number;
  high_fit_count: number;
  average_score: number;
  confirmed_skills_count: number;
  has_sufficient_profile: boolean;
  top_recommendations: RecommendationItem[];
  formula_summary: string;
}
