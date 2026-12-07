// Skill Explorer Data Service
// Centralized data calculations for the Skill Explorer page.
// Uses the same mock dataset as Market Overview.

import type {
  MarketJobRecord,
  MarketOverviewFilters,
  SkillDemandItem,
  DistributionItem,
  MonthlyTrendItem,
  MarketKPIStats,
  MarketEmploymentType,
  ExperienceLevel,
  WorkMode,
  DateRangeOption,
} from '../types';
import {
  marketJobPostings,
  filterMarketPostings,
  computeTopSkills,
  computeDistribution,
  computeMonthlyTrend,
  computeMarketKPIs,
} from './marketOverviewData';
import { topSkills as skillCatalog } from './mockData';

/**
 * Extended filters used by the Skill Explorer page.
 */
export interface SkillExplorerFilters extends MarketOverviewFilters {
  search: string; // skill name search term
  category: string; // skill category filter
}

/**
 * Helper to get postings after applying all filters.
 */
export function getFilteredPostings(filters: SkillExplorerFilters): MarketJobRecord[] {
  const baseFilters: MarketOverviewFilters = {
    country: filters.country,
    role: filters.role,
    workMode: filters.workMode,
    experienceLevel: filters.experienceLevel,
    dateRange: filters.dateRange,
  };
  const filtered = filterMarketPostings(marketJobPostings, baseFilters);
  if (!filters.search) return filtered;
  const term = filters.search.toLowerCase();
  return filtered.filter((p) =>
    p.required_skills.some((s) => s.toLowerCase().includes(term))
  );
}

/**
 * Compute KPIs for the Skill Explorer.
 * - totalSkills: distinct skill names in the filtered dataset.
 * - mostInDemandSkill: skill with highest job count.
 * - skillsShowingGrowth: skill with highest month‑over‑month growth (approximate using catalog growth_percent).
 * - mostPopularCategory: skill category with most demand.
 */
export function computeSkillKPIs(postings: MarketJobRecord[]): {
  totalSkills: number;
  mostInDemandSkill: string;
  skillsShowingGrowth: string;
  mostPopularCategory: string;
} {
  const skillCounts = new Map<string, number>();
  for (const p of postings) {
    for (const s of p.required_skills) {
      skillCounts.set(s, (skillCounts.get(s) ?? 0) + 1);
    }
  }
  const totalSkills = skillCounts.size;
  let mostInDemandSkill = '';
  let maxCount = 0;
  for (const [skill, cnt] of skillCounts.entries()) {
    if (cnt > maxCount) {
      maxCount = cnt;
      mostInDemandSkill = skill;
    }
  }
  // Growth – use the static catalog which includes growth_percent.
  const catalogGrowth = skillCatalog
    .filter((s) => skillCounts.has(s.name))
    .sort((a, b) => b.growth_percent - a.growth_percent)[0];
  const skillsShowingGrowth = catalogGrowth?.name ?? 'N/A';

  // Category distribution – map skill name to its category via catalog.
  const categoryCounts = new Map<string, number>();
  for (const [skill, cnt] of skillCounts.entries()) {
    const cat = skillCatalog.find((c) => c.name === skill)?.category ?? 'Other';
    categoryCounts.set(cat, (categoryCounts.get(cat) ?? 0) + cnt);
  }
  const mostPopularCategory = Array.from(categoryCounts.entries())
    .sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'Other';

  return { totalSkills, mostInDemandSkill, skillsShowingGrowth, mostPopularCategory };
}

/**
 * Top N in‑demand skills from the filtered postings.
 */
export function computeTopSkillDemand(
  postings: MarketJobRecord[],
  limit = 15
): SkillDemandItem[] {
  const counts = new Map<string, number>();
  for (const p of postings) {
    for (const s of p.required_skills) {
      counts.set(s, (counts.get(s) ?? 0) + 1);
    }
  }
  const total = postings.length || 1;
  return Array.from(counts.entries())
    .map(([skill, demandCount]) => ({
      skill,
      demandCount,
      sharePercent: Math.round((demandCount / total) * 1000) / 10,
    }))
    .sort((a, b) => b.demandCount - a.demandCount)
    .slice(0, limit);
}

/**
 * Distribution of demand by skill category.
 */
export function computeCategoryDistribution(
  postings: MarketJobRecord[]
): DistributionItem[] {
  const skillCounts = new Map<string, number>();
  for (const p of postings) {
    for (const s of p.required_skills) {
      skillCounts.set(s, (skillCounts.get(s) ?? 0) + 1);
    }
  }
  const categoryMap = new Map<string, number>();
  for (const [skill, cnt] of skillCounts.entries()) {
    const cat = skillCatalog.find((c) => c.name === skill)?.category ?? 'Other';
    categoryMap.set(cat, (categoryMap.get(cat) ?? 0) + cnt);
  }
  const total = postings.length || 1;
  return Array.from(categoryMap.entries())
    .map(([name, count]) => ({
      name,
      count,
      percentage: Math.round((count / total) * 1000) / 10,
    }))
    .sort((a, b) => b.count - a.count);
}

/**
 * Monthly demand trend for a single skill.
 */
export function computeSkillMonthlyTrend(
  skill: string,
  postings: MarketJobRecord[],
  dateRange: DateRangeOption
): MonthlyTrendItem[] {
  // Determine allowed months based on the selected date range.
  const months = (function getMonths() {
    switch (dateRange) {
      case '30d':
        return postings.slice(-1).map((p) => p.posted_month);
      case '3m':
        return postings
          .map((p) => p.posted_month)
          .filter((v, i, a) => a.indexOf(v) === i)
          .slice(-3);
      case '6m':
        return postings
          .map((p) => p.posted_month)
          .filter((v, i, a) => a.indexOf(v) === i)
          .slice(-6);
      case '12m':
      default:
        return postings
          .map((p) => p.posted_month)
          .filter((v, i, a) => a.indexOf(v) === i)
          .slice(-12);
    }
  })();

  // Initialise map for month -> count.
  const monthMap = new Map<string, number>();
  months.forEach((m) => monthMap.set(m, 0));
  for (const p of postings) {
    if (!monthMap.has(p.posted_month)) continue;
    if (p.required_skills.includes(skill)) {
      monthMap.set(
        p.posted_month,
        (monthMap.get(p.posted_month) ?? 0) + 1
      );
    }
  }
  // Build MonthlyTrendItem objects preserving chronological order.
  return months.map((m) => ({
    month: m,
    shortLabel: m.slice(0, 3),
    totalPostings: monthMap.get(m) ?? 0,
    remotePostings: 0, // not applicable for skill‑level trend
  }));
}

/**
 * Role association for a given skill.
 */
export function computeRolesForSkill(
  skill: string,
  postings: MarketJobRecord[]
): DistributionItem[] {
  const roleMap = new Map<string, number>();
  for (const p of postings) {
    if (p.required_skills.includes(skill)) {
      roleMap.set(
        p.technology_role,
        (roleMap.get(p.technology_role) ?? 0) + 1
      );
    }
  }
  const total = postings.length || 1;
  return Array.from(roleMap.entries())
    .map(([name, count]) => ({
      name,
      count,
      percentage: Math.round((count / total) * 1000) / 10,
    }))
    .sort((a, b) => b.count - a.count);
}

/**
 * Frequently co‑occurring skill pairs.
 * Returns top N pairs sorted by joint count.
 */
export function computeSkillCoOccurrences(
  postings: MarketJobRecord[],
  limit = 10
): { pair: string; count: number }[] {
  const pairMap = new Map<string, number>();
  for (const p of postings) {
    const skills = p.required_skills;
    // generate unordered pairs
    for (let i = 0; i < skills.length; i++) {
      for (let j = i + 1; j < skills.length; j++) {
        const a = skills[i];
        const b = skills[j];
        const key = a < b ? `${a}+${b}` : `${b}+${a}`;
        pairMap.set(key, (pairMap.get(key) ?? 0) + 1);
      }
    }
  }
  return Array.from(pairMap.entries())
    .map(([pair, count]) => ({ pair, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, limit);
}

/**
 * Paginated job postings that require a particular skill.
 */
export function getJobPostingsForSkill(
  skill: string,
  postings: MarketJobRecord[],
  page: number,
  pageSize = 10
): { rows: (string | number)[][]; total: number } {
  const matched = postings.filter((p) =>
    p.required_skills.includes(skill)
  );
  const total = matched.length;
  const start = (page - 1) * pageSize;
  const slice = matched.slice(start, start + pageSize);
  const rows = slice.map((p) => [
    p.job_title,
    p.company_name,
    p.country,
    p.work_mode,
    p.experience_level,
    p.employment_type,
    p.required_skills.join(', '),
  ]);
  return { rows, total };
}
