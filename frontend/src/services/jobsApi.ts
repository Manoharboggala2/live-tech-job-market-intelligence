import { fetchJson } from './analyticsApi';
import type {
  JobDetailResponse,
  JobFiltersResponse,
  JobsListResponse,
  JobsSearchParams,
} from '../types/jobs';

export function buildJobsQueryString(params: JobsSearchParams): string {
  const search = new URLSearchParams();
  if (params.q) search.set('q', params.q);
  if (params.include_descriptions) search.set('include_descriptions', 'true');
  if (params.country) search.set('country', params.country);
  if (params.city) search.set('city', params.city);
  if (params.company) search.set('company', params.company);
  if (params.skills && params.skills.length > 0) {
    for (const skill of params.skills) {
      if (skill.trim()) search.append('skills', skill.trim());
    }
  }
  if (params.role) search.set('role', params.role);
  if (params.employment_type) search.set('employment_type', params.employment_type);
  if (params.work_mode) search.set('work_mode', params.work_mode);
  if (params.source) search.set('source', params.source);
  if (params.experience_level) search.set('experience_level', params.experience_level);
  if (params.posted_within_days !== undefined) {
    search.set('posted_within_days', String(params.posted_within_days));
  }
  if (params.sort) search.set('sort', params.sort);
  if (params.page !== undefined) search.set('page', String(params.page));
  if (params.page_size !== undefined) search.set('page_size', String(params.page_size));
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

export function formatSalaryRange(
  salaryMin: number | null,
  salaryMax: number | null,
  currency: string | null,
  period: string | null
): string | null {
  if (salaryMin === null && salaryMax === null) {
    return null;
  }
  const curr = currency ? `${currency} ` : '';
  const fmt = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 0 });
  let rangeText = '';
  if (salaryMin !== null && salaryMax !== null) {
    rangeText = salaryMin === salaryMax ? `${curr}${fmt(salaryMin)}` : `${curr}${fmt(salaryMin)} - ${curr}${fmt(salaryMax)}`;
  } else if (salaryMin !== null) {
    rangeText = `${curr}${fmt(salaryMin)}+`;
  } else if (salaryMax !== null) {
    rangeText = `Up to ${curr}${fmt(salaryMax)}`;
  }
  if (period && period !== 'unknown') {
    return `${rangeText} / ${period}`;
  }
  return `${rangeText} (period unspecified)`;
}

export function isSafeExternalUrl(url: string | null | undefined): url is string {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

/** Convert HTML-heavy ATS descriptions into safe plain text without dangerouslySetInnerHTML. */
export function formatJobDescription(raw: string | null | undefined): string {
  if (!raw || !raw.trim()) {
    return 'No detailed job description was provided by the source.';
  }
  return raw
    .replace(/<\s*(br|\/p|\/div|\/li|\/h[1-6])\s*\/?>/gi, '\n')
    .replace(/<li[^>]*>/gi, '• ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}

export const EXPERIENCE_LEVEL_LABELS: Record<string, string> = {
  fresher: 'Fresher / Entry Level',
  internship: 'Internship',
  junior: 'Junior (1–2 years)',
  mid: 'Mid-Level (3–5 years)',
  senior: 'Senior (5+ years)',
  not_specified: 'Not specified',
};

export function formatExperienceLevelLabel(level?: string | null): string {
  if (!level) return 'Not specified';
  return EXPERIENCE_LEVEL_LABELS[level] ?? 'Not specified';
}

export function formatRequiredYears(
  minYears?: number | null,
  maxYears?: number | null
): string | null {
  if (minYears === null || minYears === undefined) return null;
  if (maxYears !== null && maxYears !== undefined) {
    return `${minYears}–${maxYears} years`;
  }
  return minYears === 0 ? '0 years' : `${minYears}+ years`;
}

export const jobsApi = {
  getJobs(params: JobsSearchParams, signal?: AbortSignal): Promise<JobsListResponse> {
    return fetchJson<JobsListResponse>(`/api/jobs${buildJobsQueryString(params)}`, { signal });
  },

  getJobDetail(jobId: number, signal?: AbortSignal): Promise<JobDetailResponse> {
    return fetchJson<JobDetailResponse>(`/api/jobs/${jobId}`, { signal });
  },

  getFilters(signal?: AbortSignal): Promise<JobFiltersResponse> {
    return fetchJson<JobFiltersResponse>('/api/jobs/filters', { signal });
  },
};
