// ----- Types for the Tech Job Market Intelligence Hub -----

export interface JobPosting {
  id: string;
  title: string;
  company: string;
  location: string;
  country: string;
  salary_min: number;
  salary_max: number;
  salary_currency: string;
  salary_period: 'yearly' | 'monthly';
  employment_type: 'Full-time' | 'Part-time' | 'Contract' | 'Internship' | 'Freelance';
  remote_type: 'Remote' | 'Hybrid' | 'On-site';
  skills: string[];
  experience_level: 'Entry' | 'Mid' | 'Senior' | 'Lead' | 'Executive';
  posted_date: string;
  description: string;
}

export interface SkillData {
  name: string;
  category: string;
  demand_count: number;
  growth_percent: number;
  avg_salary: number;
  associated_skills: string[];
  roles: string[];
}

export interface SalaryData {
  role: string;
  min: number;
  median: number;
  max: number;
  currency: string;
  period: 'yearly';
  country: string;
  experience_level: string;
  remote: boolean;
}

export interface TrendPoint {
  month: string;
  count: number;
}

export interface CountryData {
  country: string;
  count: number;
  percentage: number;
}

export interface RoleData {
  role: string;
  count: number;
}

export interface EmploymentTypeData {
  type: string;
  count: number;
  percentage: number;
}

export interface SkillGapResult {
  target_role: string;
  user_skills: string[];
  matched_skills: string[];
  missing_skills: SkillGapItem[];
  match_percentage: number;
}

export interface SkillGapItem {
  skill: string;
  priority: 'Critical' | 'Important' | 'Nice to have';
  demand_percent: number;
  learning_time: string;
  resources: string[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  data?: ChatDataPayload;
}

export interface ChatDataPayload {
  type: 'table' | 'chart' | 'list' | 'card';
  title?: string;
  headers?: string[];
  rows?: string[][];
  items?: string[];
}

export interface KPICardData {
  title: string;
  value: string | number;
  change?: number;
  changeLabel?: string;
  icon: React.ComponentType<{ size?: number | string; className?: string }>;
  color?: string;
}

export interface NavItem {
  label: string;
  path: string;
  icon: React.ComponentType<{ size?: number | string; className?: string }>;
}

export interface FilterOption {
  value: string;
  label: string;
  count?: number;
}

// ----- Market Overview & Oracle-Compatible API Interfaces -----

export type WorkMode = 'Remote' | 'Hybrid' | 'On-site';
export type ExperienceLevel = 'Entry' | 'Mid' | 'Senior' | 'Lead';
export type MarketEmploymentType = 'Full-time' | 'Contract' | 'Internship' | 'Part-time';
export type DateRangeOption = '12m' | '6m' | '3m' | '30d';

export interface MarketJobRecord {
  job_id: string;
  job_title: string;
  company_name: string;
  country: string;
  technology_role: string;
  work_mode: WorkMode;
  employment_type: MarketEmploymentType;
  experience_level: ExperienceLevel;
  required_skills: string[];
  posted_date: string; // ISO YYYY-MM-DD
  posted_month: string; // e.g. 'Nov 2026'
}

export interface MarketOverviewFilters {
  country: string;
  role: string;
  workMode: string;
  experienceLevel: string;
  dateRange: DateRangeOption;
}

export interface MonthlyTrendItem {
  month: string;
  shortLabel: string;
  totalPostings: number;
  remotePostings: number;
}

export interface SkillDemandItem {
  skill: string;
  demandCount: number;
  sharePercent: number;
}

export interface DistributionItem {
  name: string;
  count: number;
  percentage: number;
}

export interface MarketKPIStats {
  totalJobPostings: number;
  remoteJobs: number;
  companiesHiring: number;
  skillsIdentified: number;
  remoteSharePercent: number;
}

export interface OracleApiResponse<T> {
  source: 'demo_mock' | 'oracle_adb';
  generated_at: string;
  total_records: number;
  data: T;
}
