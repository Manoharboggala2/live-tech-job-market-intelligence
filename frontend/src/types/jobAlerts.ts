export interface JobAlertItem {
  alert_id: string;
  alert_name: string;
  is_active: boolean;
  keywords: string[];
  countries: string[];
  locations: string[];
  experience_levels: string[];
  required_skill_ids: number[];
  min_match_percentage: number | null;
  notify_in_app: boolean;
  notify_email: boolean;
  last_evaluated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface JobAlertsListResponse {
  items: JobAlertItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface JobAlertPayload {
  alert_name: string;
  is_active: boolean;
  keywords: string[];
  countries: string[];
  locations: string[];
  experience_levels: string[];
  required_skill_ids: number[];
  min_match_percentage: number | null;
  notify_in_app: boolean;
  notify_email: boolean;
}

export interface NotificationItem {
  notification_id: string;
  alert_id: string | null;
  job_id: number;
  job_title: string | null;
  company_name: string | null;
  title: string;
  message: string;
  match_percentage: number | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface NotificationsListResponse {
  items: NotificationItem[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
  total_pages: number;
}
