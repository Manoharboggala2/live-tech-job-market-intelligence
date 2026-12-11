import type { UserSkillItem } from './users';

export type ResumeProcessingStatus = 'pending' | 'processing' | 'completed' | 'failed';

export interface ResumeItem {
  resume_id: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  processing_status: ResumeProcessingStatus;
  processing_error: string | null;
  is_current: boolean;
  created_at: string;
  updated_at: string;
}

export interface ResumeUploadResponse {
  resume: ResumeItem;
  extracted_skills: UserSkillItem[];
}

export interface ResumeListResponse {
  resumes: ResumeItem[];
}

export interface ResumeSkillsResponse {
  resume_id: string;
  skills: UserSkillItem[];
}
