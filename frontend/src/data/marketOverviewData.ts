import type {
  DateRangeOption,
  DistributionItem,
  ExperienceLevel,
  MarketEmploymentType,
  MarketJobRecord,
  MarketKPIStats,
  MarketOverviewFilters,
  MonthlyTrendItem,
  OracleApiResponse,
  SkillDemandItem,
  WorkMode,
} from '../types';

// ============================================================
// Centralized Demo / Mock Dataset (Oracle-Compatible Schema)
// NOTE: This is simulated demo data structured for future
// Oracle Autonomous Database REST API integration.
// ============================================================

export const MARKET_MONTHS: { key: string; shortLabel: string; yearMonth: string }[] = [
  { key: 'Dec 2025', shortLabel: "Dec '25", yearMonth: '2025-12' },
  { key: 'Jan 2026', shortLabel: "Jan '26", yearMonth: '2026-01' },
  { key: 'Feb 2026', shortLabel: "Feb '26", yearMonth: '2026-02' },
  { key: 'Mar 2026', shortLabel: "Mar '26", yearMonth: '2026-03' },
  { key: 'Apr 2026', shortLabel: "Apr '26", yearMonth: '2026-04' },
  { key: 'May 2026', shortLabel: "May '26", yearMonth: '2026-05' },
  { key: 'Jun 2026', shortLabel: "Jun '26", yearMonth: '2026-06' },
  { key: 'Jul 2026', shortLabel: "Jul '26", yearMonth: '2026-07' },
  { key: 'Aug 2026', shortLabel: "Aug '26", yearMonth: '2026-08' },
  { key: 'Sep 2026', shortLabel: "Sep '26", yearMonth: '2026-09' },
  { key: 'Oct 2026', shortLabel: "Oct '26", yearMonth: '2026-10' },
  { key: 'Nov 2026', shortLabel: "Nov '26", yearMonth: '2026-11' },
];

export const COUNTRY_OPTIONS = [
  'All Countries',
  'United States',
  'India',
  'United Kingdom',
  'Germany',
  'Canada',
  'Netherlands',
  'Australia',
  'Singapore',
  'France',
] as const;

export const ROLE_OPTIONS = [
  'All Roles',
  'Software Developer',
  'Data Engineer',
  'Data Analyst',
  'Data Scientist',
  'Cloud Engineer',
  'DevOps Engineer',
  'ML Engineer',
  'Full Stack Developer',
] as const;

export const WORK_MODE_OPTIONS = ['All Modes', 'Remote', 'Hybrid', 'On-site'] as const;

export const EXPERIENCE_LEVEL_OPTIONS = ['All Levels', 'Entry', 'Mid', 'Senior', 'Lead'] as const;

export const DATE_RANGE_OPTIONS: { value: DateRangeOption; label: string }[] = [
  { value: '12m', label: 'Last 12 Months' },
  { value: '6m', label: 'Last 6 Months' },
  { value: '3m', label: 'Last 3 Months' },
  { value: '30d', label: 'Last 30 Days' },
];

export const DEFAULT_MARKET_FILTERS: MarketOverviewFilters = {
  country: 'All Countries',
  role: 'All Roles',
  workMode: 'All Modes',
  experienceLevel: 'All Levels',
  dateRange: '12m',
};

interface RoleTemplate {
  role: string;
  titles: string[];
  coreSkills: string[];
  secondarySkills: string[];
  weight: number;
}

const ROLE_TEMPLATES: RoleTemplate[] = [
  {
    role: 'Software Developer',
    titles: [
      'Senior Software Developer',
      'Software Engineer II',
      'Backend Java Developer',
      'Platform Software Developer',
    ],
    coreSkills: ['Java', 'Python', 'SQL', 'Spring Boot', 'TypeScript'],
    secondarySkills: ['React', 'AWS', 'Docker', 'Git', 'REST APIs'],
    weight: 28,
  },
  {
    role: 'Data Engineer',
    titles: [
      'Senior Data Engineer',
      'Cloud Data Engineer',
      'ETL & Data Pipeline Engineer',
      'Analytics Data Engineer',
    ],
    coreSkills: ['Python', 'SQL', 'AWS', 'Docker'],
    secondarySkills: ['Azure', 'Spark', 'Kafka', 'Kubernetes', 'Airflow'],
    weight: 16,
  },
  {
    role: 'DevOps Engineer',
    titles: [
      'DevOps & SRE Engineer',
      'Senior DevOps Engineer',
      'Kubernetes Platform Engineer',
      'Release Automation Engineer',
    ],
    coreSkills: ['Docker', 'Kubernetes', 'AWS', 'Python'],
    secondarySkills: ['Azure', 'Terraform', 'Linux', 'CI/CD', 'Java'],
    weight: 14,
  },
  {
    role: 'Full Stack Developer',
    titles: [
      'Full Stack Engineer',
      'Senior Full Stack Developer',
      'React & Java Full Stack Engineer',
      'TypeScript Full Stack Developer',
    ],
    coreSkills: ['React', 'TypeScript', 'SQL', 'Java', 'Spring Boot'],
    secondarySkills: ['Python', 'Docker', 'AWS', 'Node.js', 'Azure'],
    weight: 12,
  },
  {
    role: 'Data Scientist',
    titles: [
      'Data Scientist',
      'Senior Applied Data Scientist',
      'Product Data Scientist',
      'Quantitative Data Scientist',
    ],
    coreSkills: ['Python', 'SQL', 'AWS'],
    secondarySkills: ['Azure', 'TensorFlow', 'Pandas', 'Docker', 'Spark'],
    weight: 10,
  },
  {
    role: 'Cloud Engineer',
    titles: [
      'Cloud Infrastructure Engineer',
      'Senior AWS Cloud Engineer',
      'Azure Cloud Solutions Engineer',
      'Multi-Cloud Platform Engineer',
    ],
    coreSkills: ['AWS', 'Azure', 'Docker', 'Kubernetes'],
    secondarySkills: ['Python', 'SQL', 'Terraform', 'TypeScript', 'Java'],
    weight: 9,
  },
  {
    role: 'Data Analyst',
    titles: [
      'Senior Data Analyst',
      'Business Intelligence Analyst',
      'Product Analytics Specialist',
      'Operations Data Analyst',
    ],
    coreSkills: ['SQL', 'Python'],
    secondarySkills: ['Azure', 'AWS', 'Power BI', 'Tableau', 'TypeScript'],
    weight: 6,
  },
  {
    role: 'ML Engineer',
    titles: [
      'Machine Learning Engineer',
      'Applied AI/ML Engineer',
      'MLOps Platform Engineer',
      'LLM Systems Engineer',
    ],
    coreSkills: ['Python', 'Docker', 'Kubernetes', 'AWS'],
    secondarySkills: ['SQL', 'Azure', 'PyTorch', 'TensorFlow', 'TypeScript'],
    weight: 5,
  },
];

const COUNTRY_POOL: { country: string; weight: number }[] = [
  { country: 'United States', weight: 32 },
  { country: 'India', weight: 20 },
  { country: 'United Kingdom', weight: 13 },
  { country: 'Germany', weight: 10 },
  { country: 'Canada', weight: 8 },
  { country: 'Netherlands', weight: 5 },
  { country: 'Australia', weight: 5 },
  { country: 'Singapore', weight: 4 },
  { country: 'France', weight: 3 },
];

const COMPANIES_BY_COUNTRY: Record<string, string[]> = {
  'United States': ['Northstar Cloud', 'Apex Systems', 'Vanguard Tech', 'Meridian AI', 'BluePeak Data', 'Cascade Labs'],
  'India': ['Infosys Digital', 'FinStack India', 'ZetaCore Labs', 'BharatCloud', 'Noviq Systems', 'Deccan Analytics'],
  'United Kingdom': ['Thames FinTech', 'Albion Cloud', 'Kestrel Data', 'London Ledger', 'Brightline Tech'],
  'Germany': ['RheinTech GmbH', 'Bavaria Cloud', 'NordicAuto Digital', 'BerlinGrid AI', 'MainWerk Systems'],
  'Canada': ['MapleStack', 'TrueNorth AI', 'Pacific Cloud Corp', 'Ottawa DataWorks', 'HarborTech'],
  'Netherlands': ['CanalSoft BV', 'Windmill Cloud', 'Randstad Digital', 'DeltaData NL'],
  'Australia': ['SouthernCross Tech', 'HarbourBridge AI', 'Outback Cloud', 'Melbourne Data'],
  'Singapore': ['LionCity FinTech', 'Marina Bay Cloud', 'ASEAN Data Hub', 'Sentosa Systems'],
  'France': ['SeineTech SAS', 'Lumiere AI', 'Hexagon Cloud', 'Lyon Analytics'],
};

const WORK_MODES: WorkMode[] = ['Remote', 'Hybrid', 'On-site'];
const EXPERIENCE_LEVELS: ExperienceLevel[] = ['Entry', 'Mid', 'Senior', 'Lead'];
export const EMPLOYMENT_TYPES: MarketEmploymentType[] = ['Full-time', 'Contract', 'Part-time', 'Internship'];

// Deterministic pseudo-random generator so mock data is 100% reproducible
function createSeededRandom(seed: number) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

function pickWeighted<T extends { weight: number }>(items: T[], rand: () => number): T {
  const total = items.reduce((acc, item) => acc + item.weight, 0);
  let target = rand() * total;
  for (const item of items) {
    target -= item.weight;
    if (target <= 0) return item;
  }
  return items[items.length - 1];
}

function buildMarketJobPostings(): MarketJobRecord[] {
  const rand = createSeededRandom(20261126);
  const records: MarketJobRecord[] = [];
  const totalRecords = 420;

  // Monthly volume curve across 12 months (index 0 = Dec 2025, 11 = Nov 2026)
  const monthWeights = [24, 27, 29, 33, 31, 35, 38, 36, 40, 42, 41, 44];
  const monthPool: number[] = [];
  monthWeights.forEach((w, idx) => {
    for (let i = 0; i < w; i++) monthPool.push(idx);
  });

  for (let i = 0; i < totalRecords; i++) {
    const monthIdx = monthPool[Math.floor(rand() * monthPool.length)];
    const monthInfo = MARKET_MONTHS[monthIdx];
    const day = String(Math.floor(rand() * 27) + 1).padStart(2, '0');
    const postedDate = `${monthInfo.yearMonth}-${day}`;

    const roleTpl = pickWeighted(ROLE_TEMPLATES, rand);
    const countryItem = pickWeighted(COUNTRY_POOL, rand);
    const companies = COMPANIES_BY_COUNTRY[countryItem.country];
    const companyName = companies[Math.floor(rand() * companies.length)];
    const title = roleTpl.titles[Math.floor(rand() * roleTpl.titles.length)];

    // Work mode distribution (~38% Remote, ~35% Hybrid, ~27% On-site, slightly higher remote in recent months)
    const wmRoll = rand();
    const remoteBoost = monthIdx >= 7 ? 0.05 : 0;
    const workMode: WorkMode =
      wmRoll < 0.36 + remoteBoost
        ? WORK_MODES[0]
        : wmRoll < 0.72
          ? WORK_MODES[1]
          : WORK_MODES[2];

    // Employment type (~74% Full-time, ~14% Contract, ~7% Part-time, ~5% Internship)
    const empRoll = rand();
    const employmentType: MarketEmploymentType =
      empRoll < 0.74
        ? EMPLOYMENT_TYPES[0]
        : empRoll < 0.88
          ? EMPLOYMENT_TYPES[1]
          : empRoll < 0.95
            ? EMPLOYMENT_TYPES[2]
            : EMPLOYMENT_TYPES[3];

    // Experience level (~18% Entry, ~39% Mid, ~31% Senior, ~12% Lead)
    const expRoll = rand();
    const experienceLevel: ExperienceLevel =
      employmentType === 'Internship'
        ? 'Entry'
        : expRoll < 0.18
          ? EXPERIENCE_LEVELS[0]
          : expRoll < 0.57
            ? EXPERIENCE_LEVELS[1]
            : expRoll < 0.88
              ? EXPERIENCE_LEVELS[2]
              : EXPERIENCE_LEVELS[3];

    // Build 4-5 skills per posting ensuring core skills appear frequently
    const selectedSkills = new Set<string>();
    const coreCount = Math.min(roleTpl.coreSkills.length, 2 + Math.floor(rand() * 2));
    for (let s = 0; s < coreCount; s++) {
      const skill = roleTpl.coreSkills[(i + s + Math.floor(rand() * roleTpl.coreSkills.length)) % roleTpl.coreSkills.length];
      selectedSkills.add(skill);
    }
    const secCount = 2;
    for (let s = 0; s < secCount; s++) {
      const skill = roleTpl.secondarySkills[Math.floor(rand() * roleTpl.secondarySkills.length)];
      selectedSkills.add(skill);
    }

    records.push({
      job_id: `ORA-JOB-${String(1001 + i)}`,
      job_title: title,
      company_name: companyName,
      country: countryItem.country,
      technology_role: roleTpl.role,
      work_mode: workMode,
      employment_type: employmentType,
      experience_level: experienceLevel,
      required_skills: Array.from(selectedSkills),
      posted_date: postedDate,
      posted_month: monthInfo.key,
    });
  }

  return records.sort((a, b) => b.posted_date.localeCompare(a.posted_date));
}

export const marketJobPostings: MarketJobRecord[] = buildMarketJobPostings();

export function getMarketApiEnvelope(
  filters: MarketOverviewFilters
): OracleApiResponse<MarketJobRecord[]> {
  const filtered = filterMarketPostings(marketJobPostings, filters);
  return {
    source: 'demo_mock',
    generated_at: '2026-11-26T11:00:00Z',
    total_records: filtered.length,
    data: filtered,
  };
}

function getAllowedMonths(dateRange: DateRangeOption): typeof MARKET_MONTHS {
  switch (dateRange) {
    case '30d':
      return MARKET_MONTHS.slice(-1);
    case '3m':
      return MARKET_MONTHS.slice(-3);
    case '6m':
      return MARKET_MONTHS.slice(-6);
    case '12m':
    default:
      return MARKET_MONTHS;
  }
}

export function filterMarketPostings(
  postings: MarketJobRecord[],
  filters: MarketOverviewFilters
): MarketJobRecord[] {
  const allowedMonthKeys = new Set(getAllowedMonths(filters.dateRange).map((m) => m.key));

  return postings.filter((job) => {
    if (!allowedMonthKeys.has(job.posted_month)) return false;
    if (filters.country !== 'All Countries' && job.country !== filters.country) return false;
    if (filters.role !== 'All Roles' && job.technology_role !== filters.role) return false;
    if (filters.workMode !== 'All Modes' && job.work_mode !== filters.workMode) return false;
    if (filters.experienceLevel !== 'All Levels' && job.experience_level !== filters.experienceLevel) return false;
    return true;
  });
}

export function computeMarketKPIs(postings: MarketJobRecord[]): MarketKPIStats {
  const totalJobPostings = postings.length;
  const remoteJobs = postings.filter((p) => p.work_mode === 'Remote').length;
  const companies = new Set(postings.map((p) => p.company_name));
  const skills = new Set(postings.flatMap((p) => p.required_skills));

  return {
    totalJobPostings,
    remoteJobs,
    companiesHiring: companies.size,
    skillsIdentified: skills.size,
    remoteSharePercent: totalJobPostings > 0 ? Math.round((remoteJobs / totalJobPostings) * 1000) / 10 : 0,
  };
}

export function computeMonthlyTrend(
  postings: MarketJobRecord[],
  dateRange: DateRangeOption
): MonthlyTrendItem[] {
  const months = getAllowedMonths(dateRange);
  const grouped = new Map<string, { total: number; remote: number }>();

  for (const m of months) {
    grouped.set(m.key, { total: 0, remote: 0 });
  }

  for (const job of postings) {
    const entry = grouped.get(job.posted_month);
    if (entry) {
      entry.total += 1;
      if (job.work_mode === 'Remote') {
        entry.remote += 1;
      }
    }
  }

  return months.map((m) => {
    const entry = grouped.get(m.key) ?? { total: 0, remote: 0 };
    return {
      month: m.key,
      shortLabel: m.shortLabel,
      totalPostings: entry.total,
      remotePostings: entry.remote,
    };
  });
}

export function computeTopSkills(postings: MarketJobRecord[], limit = 10): SkillDemandItem[] {
  const counts = new Map<string, number>();
  for (const job of postings) {
    for (const skill of job.required_skills) {
      counts.set(skill, (counts.get(skill) ?? 0) + 1);
    }
  }

  const total = postings.length || 1;
  return Array.from(counts.entries())
    .map(([skill, demandCount]) => ({
      skill,
      demandCount,
      sharePercent: Math.round((demandCount / total) * 1000) / 10,
    }))
    .sort((a, b) => b.demandCount - a.demandCount || a.skill.localeCompare(b.skill))
    .slice(0, limit);
}

export function computeDistribution(
  postings: MarketJobRecord[],
  accessor: (job: MarketJobRecord) => string
): DistributionItem[] {
  const counts = new Map<string, number>();
  for (const job of postings) {
    const key = accessor(job);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }

  const total = postings.length || 1;
  return Array.from(counts.entries())
    .map(([name, count]) => ({
      name,
      count,
      percentage: Math.round((count / total) * 1000) / 10,
    }))
    .sort((a, b) => b.count - a.count);
}
