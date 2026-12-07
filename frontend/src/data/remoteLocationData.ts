// Remote & Location Intelligence Data Service
// Centralized calculations for the Remote & Location Intelligence dashboard.

import type {
  MarketJobRecord,
  MarketOverviewFilters,
  DistributionItem,
  MonthlyTrendItem,
} from '../types';
import { marketJobPostings, filterMarketPostings } from './marketOverviewData';

/** Extended filters for this feature. */
export interface RemoteLocationFilters extends MarketOverviewFilters {
  /** Skill name search term (empty = no filter) */
  skill: string;
  /** Optional employment type filter (e.g., Full-time, Contract) */
  employmentType?: string;
}

/** Helper to filter postings according to the extended filters. */
export function getFilteredPostings(filters: RemoteLocationFilters): MarketJobRecord[] {
  const baseFilters: MarketOverviewFilters = {
    country: filters.country,
    role: filters.role,
    workMode: filters.workMode,
    experienceLevel: filters.experienceLevel,
    dateRange: filters.dateRange,
  };
  let filtered = filterMarketPostings(marketJobPostings, baseFilters);

  if (filters.skill) {
    const term = filters.skill.toLowerCase();
    filtered = filtered.filter((p) =>
      p.required_skills.some((s) => s.toLowerCase().includes(term))
    );
  }

  if (filters.employmentType && filters.employmentType !== 'All Types') {
    filtered = filtered.filter((p) => p.employment_type === filters.employmentType);
  }

  return filtered;
}

/** KPI calculations based on the filtered postings. */
export function computeKPIs(postings: MarketJobRecord[]) {
  const countrySet = new Set<string>();
  const remoteSet = new Set<string>();
  const countryCounts: Record<string, number> = {};

  for (const p of postings) {
    countrySet.add(p.country);
    countryCounts[p.country] = (countryCounts[p.country] ?? 0) + 1;
    if (p.work_mode === 'Remote') {
      remoteSet.add(p.country);
    }
  }

  const topCountry = Object.entries(countryCounts).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'N/A';
  const countriesWithRemote = remoteSet.size;

  return {
    distinctCountries: countrySet.size,
    totalRemotePostings: postings.filter((p) => p.work_mode === 'Remote').length,
    topHiringCountry: topCountry,
    countriesOfferingRemote: countriesWithRemote,
  };
}

/** Country job distribution (total & remote). */
export interface CountryJobStats {
  country: string;
  total: number;
  remote: number;
  percentage: number; // of total filtered postings
}
export function computeCountryDistribution(postings: MarketJobRecord[]): CountryJobStats[] {
  const totalPostings = postings.length || 1;
  const map: Record<string, { total: number; remote: number }> = {};
  for (const p of postings) {
    if (!map[p.country]) map[p.country] = { total: 0, remote: 0 };
    map[p.country].total++;
    if (p.work_mode === 'Remote') map[p.country].remote++;
  }
  return Object.entries(map)
    .map(([country, { total, remote }]) => ({
      country,
      total,
      remote,
      percentage: Math.round((total / totalPostings) * 1000) / 10,
    }))
    .sort((a, b) => b.total - a.total);
}

/** Remote vs Hybrid vs On‑site aggregation. */
export function computeWorkModeDistribution(postings: MarketJobRecord[]): DistributionItem[] {
  const total = postings.length || 1;
  const counts: Record<string, number> = { Remote: 0, Hybrid: 0, 'On‑site': 0 };
  for (const p of postings) {
    counts[p.work_mode] = (counts[p.work_mode] ?? 0) + 1;
  }
  return Object.entries(counts)
    .map(([name, count]) => ({
      name,
      count,
      percentage: Math.round((count / total) * 1000) / 10,
    }))
    .sort((a, b) => b.count - a.count);
}

/** Monthly remote hiring trend (uses posted_month). */
export function computeRemoteTrend(postings: MarketJobRecord[]): MonthlyTrendItem[] {
  const months = postings
    .map((p) => p.posted_month)
    .filter((v, i, a) => a.indexOf(v) === i)
    .slice(-12);
  const monthMap = new Map<string, number>();
  months.forEach((m) => monthMap.set(m, 0));
  for (const p of postings) {
    if (p.work_mode === 'Remote' && monthMap.has(p.posted_month)) {
      monthMap.set(p.posted_month, (monthMap.get(p.posted_month) ?? 0) + 1);
    }
  }
  return months.map((m) => ({
    month: m,
    shortLabel: m.slice(0, 3),
    totalPostings: monthMap.get(m) ?? 0,
    remotePostings: monthMap.get(m) ?? 0,
  }));
}

/** Role distribution by country – for a selected country. */
export interface RoleStats {
  role: string;
  count: number;
}
export function computeRolesByCountry(postings: MarketJobRecord[], country: string): RoleStats[] {
  const filtered = postings.filter((p) => p.country === country);
  const map = new Map<string, number>();
  for (const p of filtered) {
    map.set(p.technology_role, (map.get(p.technology_role) ?? 0) + 1);
  }
  return Array.from(map.entries())
    .map(([role, count]) => ({ role, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 10);
}

/** Top skills by country. */
export interface SkillStats {
  skill: string;
  count: number;
}
export function computeTopSkillsByCountry(
  postings: MarketJobRecord[],
  country: string,
  limit = 10,
): SkillStats[] {
  const filtered = postings.filter((p) => p.country === country);
  const map = new Map<string, number>();
  for (const p of filtered) {
    for (const s of p.required_skills) {
      map.set(s, (map.get(s) ?? 0) + 1);
    }
  }
  return Array.from(map.entries())
    .map(([skill, count]) => ({ skill, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, limit);
}

/** Remote posting aggregation per technology role. */
export interface RemoteRoleStats {
  role: string;
  total: number;
  remote: number;
  remotePct: number;
}
export function computeRemoteByRole(postings: MarketJobRecord[]): RemoteRoleStats[] {
  const roleMap = new Map<string, { total: number; remote: number }>();
  for (const p of postings) {
    const entry = roleMap.get(p.technology_role) ?? { total: 0, remote: 0 };
    entry.total++;
    if (p.work_mode === 'Remote') entry.remote++;
    roleMap.set(p.technology_role, entry);
  }
  return Array.from(roleMap.entries())
    .map(([role, { total, remote }]) => ({
      role,
      total,
      remote,
      remotePct: Math.round((remote / total) * 1000) / 10,
    }))
    .sort((a, b) => b.total - a.total);
}

/** Paginated job insights table data. */
export function getJobInsights(
  postings: MarketJobRecord[],
  page: number,
  pageSize = 10,
): { rows: (string | number)[][]; total: number } {
  const start = (page - 1) * pageSize;
  const slice = postings.slice(start, start + pageSize);
  const rows = slice.map((p) => [
    p.job_title,
    p.company_name,
    p.country,
    p.work_mode,
    p.technology_role,
    p.experience_level,
    p.employment_type,
    p.required_skills.join(', '),
  ]);
  return { rows, total: postings.length };
}
