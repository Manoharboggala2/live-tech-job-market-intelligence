export type ExperienceLevel =
  | 'fresher'
  | 'internship'
  | 'junior'
  | 'mid'
  | 'senior'
  | 'not_specified';

export type WorkMode = 'remote' | 'hybrid' | 'on_site' | 'unknown';

export type SkillSource = 'user_added' | 'resume_extracted';
export type SkillStatus = 'pending_review' | 'confirmed' | 'rejected';

export interface UserProfile {
  user_id: string;
  email: string;
  full_name: string | null;
  phone_number: string | null;
  location: string | null;
  country: string | null;
  headline: string | null;
  years_of_experience: number | null;
  experience_level: ExperienceLevel;
  current_job_title: string | null;
  preferred_job_title: string | null;
  preferred_work_mode: WorkMode;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
  summary: string | null;
  completion_percentage: number;
  updated_at: string | null;
}

export interface UserProfileUpdatePayload {
  full_name?: string | null;
  phone_number?: string | null;
  location?: string | null;
  country?: string | null;
  headline?: string | null;
  years_of_experience?: number | null;
  experience_level?: ExperienceLevel | null;
  current_job_title?: string | null;
  preferred_job_title?: string | null;
  preferred_work_mode?: WorkMode | null;
  linkedin_url?: string | null;
  github_url?: string | null;
  portfolio_url?: string | null;
  summary?: string | null;
}

export interface CanonicalSkillItem {
  skill_id: number;
  name: string;
  category: string | null;
}

export interface UserSkillItem {
  user_skill_id: string;
  skill_id: number;
  name: string;
  category: string | null;
  source: SkillSource;
  status: SkillStatus;
  confidence: number | null;
  updated_at: string | null;
}

export interface UserSkillsResponse {
  skills: UserSkillItem[];
  canonical_skills: CanonicalSkillItem[];
}

export interface UserSkillSelectionItem {
  skill_id: number;
  status: SkillStatus;
}
