export type ApplicationStatus =
  | 'interested'
  | 'applied'
  | 'interview'
  | 'assessment'
  | 'offer'
  | 'rejected'
  | 'withdrawn';

export type ApplicationSort =
  | 'updated_desc'
  | 'applied_desc'
  | 'company_asc'
  | 'status_asc';

export interface SavedJobItem {
  saved_job_id: string;
  job_id: number;
  title: string;
  company_name: string;
  location_label: string;
  country_code: string;
  work_mode: string;
  employment_type: string;
  posted_date: string | null;
  job_url: string | null;
  is_active: boolean;
  saved_at: string;
}

export interface SavedJobsListResponse {
  items: SavedJobItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface JobApplicationItem {
  application_id: string;
  job_id: number;
  title: string;
  company_name: string;
  location_label: string;
  country_code: string;
  work_mode: string;
  employment_type: string;
  job_url: string | null;
  application_status: ApplicationStatus;
  applied_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationsListResponse {
  items: JobApplicationItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  status_counts: Record<string, number>;
}

export interface CreateApplicationPayload {
  job_id: number;
  application_status?: ApplicationStatus;
  applied_at?: string | null;
  notes?: string | null;
}

export interface UpdateApplicationPayload {
  application_status?: ApplicationStatus;
  applied_at?: string | null;
  notes?: string | null;
}
