import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ChevronLeft, ChevronRight, RotateCcw, SlidersHorizontal, X } from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import SearchInput from '../components/common/SearchInput';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import EmptyState from '../components/common/EmptyState';
import JobCard from '../components/jobs/JobCard';
import { useOptionalAuth } from '../context/AuthContext';
import { ApiError, isAbortError } from '../services/analyticsApi';
import { EXPERIENCE_LEVEL_LABELS, jobsApi } from '../services/jobsApi';
import { listSavedJobs } from '../services/savedJobsApi';
import type {
  JobFiltersResponse,
  JobSortOption,
  JobsListResponse,
  JobsSearchParams,
} from '../types/jobs';

const WORK_MODE_LABELS: Record<string, string> = {
  remote: 'Remote',
  hybrid: 'Hybrid',
  on_site: 'On-site',
  unknown: 'Unspecified',
};

const RECENCY_OPTIONS = [
  { value: '', label: 'Any time' },
  { value: '1', label: 'Last 24 hours' },
  { value: '3', label: 'Last 3 days' },
  { value: '7', label: 'Last 7 days' },
  { value: '14', label: 'Last 14 days' },
  { value: '30', label: 'Last 30 days' },
];

const VALID_SORTS = new Set<JobSortOption>(['newest', 'oldest', 'title_asc', 'company_asc']);

function parsePositiveInt(raw: string | null, fallback: number): number {
  if (!raw) return fallback;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 1 ? n : fallback;
}

export default function JobExplorer() {
  const [searchParams, setSearchParams] = useSearchParams();

  const urlQ = (searchParams.get('q') ?? '').trim();
  const urlIncludeDescriptions = searchParams.get('include_descriptions') === 'true';
  const urlCountry = (searchParams.get('country') ?? '').trim().toUpperCase();
  const urlCity = (searchParams.get('city') ?? '').trim();
  const urlCompany = (searchParams.get('company') ?? '').trim();
  const urlSkills = searchParams
    .getAll('skills')
    .map((s) => s.trim())
    .filter(Boolean);
  const urlRole = (searchParams.get('role') ?? '').trim();
  const urlEmploymentType = (searchParams.get('employment_type') ?? '').trim();
  const urlWorkMode = (searchParams.get('work_mode') ?? '').trim();
  const urlSource = (searchParams.get('source') ?? '').trim();
  const urlExperienceLevel = (searchParams.get('experience_level') ?? '').trim();
  const urlPostedWithinDays = (searchParams.get('posted_within_days') ?? '').trim();
  const rawSort = (searchParams.get('sort') ?? 'newest') as JobSortOption;
  const urlSort: JobSortOption = VALID_SORTS.has(rawSort) ? rawSort : 'newest';
  const urlPage = parsePositiveInt(searchParams.get('page'), 1);
  const rawPageSize = parsePositiveInt(searchParams.get('page_size'), 20);
  const urlPageSize = rawPageSize === 50 ? 50 : 20;

  const [filtersMeta, setFiltersMeta] = useState<JobFiltersResponse | null>(null);
  const [searchInput, setSearchInput] = useState(urlQ);
  const [cityInput, setCityInput] = useState(urlCity);
  const [companyInput, setCompanyInput] = useState(urlCompany);

  const [jobsResp, setJobsResp] = useState<JobsListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);
  const auth = useOptionalAuth();
  const [savedIds, setSavedIds] = useState<Set<number>>(new Set());

  useEffect(() => {
    const token = auth?.accessToken;
    if (!auth?.isAuthenticated || !token) {
      setSavedIds(new Set());
      return;
    }
    let active = true;
    listSavedJobs(token, { page: 1, page_size: 100 })
      .then((resp) => {
        if (active) {
          setSavedIds(new Set(resp.items.map((item) => item.job_id)));
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [auth?.isAuthenticated, auth?.accessToken]);

  const handleToggleSave = useCallback((jobId: number, nextSaved: boolean) => {
    setSavedIds((prev) => {
      const next = new Set(prev);
      if (nextSaved) next.add(jobId);
      else next.delete(jobId);
      return next;
    });
  }, []);

  const updateUrl = useCallback(
    (mutator: (next: URLSearchParams) => void) => {
      const next = new URLSearchParams(searchParams);
      mutator(next);
      if (next.toString() !== searchParams.toString()) {
        setSearchParams(next);
      }
    },
    [searchParams, setSearchParams]
  );

  useEffect(() => {
    const controller = new AbortController();
    jobsApi
      .getFilters(controller.signal)
      .then((meta) => {
        if (!controller.signal.aborted) {
          setFiltersMeta(meta);
        }
      })
      .catch((err) => {
        if (!isAbortError(err)) {
          // Filters metadata failure is non-fatal; search still works.
        }
      });
    return () => controller.abort();
  }, []);

  // Synchronize text inputs when URL changes externally (e.g. direct URL, browser Back/Forward, clear all).
  useEffect(() => {
    setSearchInput(urlQ);
    setCityInput(urlCity);
    setCompanyInput(urlCompany);
  }, [urlQ, urlCity, urlCompany]);

  // Debounce only actual user text changes relative to URL state; never reset page on mount.
  useEffect(() => {
    const nextQ = searchInput.trim();
    const nextCity = cityInput.trim();
    const nextCompany = companyInput.trim();
    if (nextQ === urlQ && nextCity === urlCity && nextCompany === urlCompany) {
      return;
    }

    const timer = setTimeout(() => {
      updateUrl((next) => {
        if (nextQ) next.set('q', nextQ);
        else next.delete('q');
        if (nextCity) next.set('city', nextCity);
        else next.delete('city');
        if (nextCompany) next.set('company', nextCompany);
        else next.delete('company');
        next.delete('page');
      });
    }, 250);

    return () => clearTimeout(timer);
  }, [searchInput, cityInput, companyInput, urlQ, urlCity, urlCompany, updateUrl]);

  const urlSkillsKey = urlSkills.join('\0');

  const searchParamsObj: JobsSearchParams = useMemo(() => {
    const parsedDays = urlPostedWithinDays ? Number(urlPostedWithinDays) : undefined;
    return {
      q: urlQ || undefined,
      include_descriptions: urlIncludeDescriptions || undefined,
      country: urlCountry || undefined,
      city: urlCity || undefined,
      company: urlCompany || undefined,
      skills: urlSkills.length > 0 ? urlSkills : undefined,
      role: urlRole || undefined,
      employment_type: urlEmploymentType || undefined,
      work_mode: urlWorkMode || undefined,
      source: urlSource || undefined,
      experience_level: urlExperienceLevel || undefined,
      posted_within_days: parsedDays && Number.isFinite(parsedDays) ? parsedDays : undefined,
      sort: urlSort,
      page: urlPage,
      page_size: urlPageSize,
    };
  }, [
    urlQ,
    urlIncludeDescriptions,
    urlCountry,
    urlCity,
    urlCompany,
    urlSkillsKey,
    urlRole,
    urlEmploymentType,
    urlWorkMode,
    urlSource,
    urlExperienceLevel,
    urlPostedWithinDays,
    urlSort,
    urlPage,
    urlPageSize,
  ]);

  const loadJobs = useCallback(() => {
    setRetryTick((t) => t + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    jobsApi
      .getJobs(searchParamsObj, controller.signal)
      .then((resp) => {
        if (controller.signal.aborted) return;
        setJobsResp(resp);
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load active job postings. Please try again."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [searchParamsObj, retryTick]);

  const clearAllFilters = () => {
    setSearchInput('');
    setCityInput('');
    setCompanyInput('');
    setSearchParams(new URLSearchParams());
  };

  const setSingleFilterParam = (key: string, value: string) => {
    updateUrl((next) => {
      if (value) next.set(key, value);
      else next.delete(key);
      next.delete('page');
    });
  };

  const activeFilterChips = useMemo(() => {
    const chips: { key: string; label: string; onRemove: () => void }[] = [];
    if (urlQ) {
      chips.push({
        key: 'q',
        label: `Search: "${urlQ}"`,
        onRemove: () => {
          setSearchInput('');
          setSingleFilterParam('q', '');
        },
      });
    }
    if (urlIncludeDescriptions) {
      chips.push({
        key: 'include_descriptions',
        label: 'Include descriptions',
        onRemove: () => setSingleFilterParam('include_descriptions', ''),
      });
    }
    if (urlCountry) {
      chips.push({
        key: 'country',
        label: `Country: ${urlCountry}`,
        onRemove: () => setSingleFilterParam('country', ''),
      });
    }
    if (urlCity) {
      chips.push({
        key: 'city',
        label: `City: ${urlCity}`,
        onRemove: () => {
          setCityInput('');
          setSingleFilterParam('city', '');
        },
      });
    }
    if (urlCompany) {
      chips.push({
        key: 'company',
        label: `Company: ${urlCompany}`,
        onRemove: () => {
          setCompanyInput('');
          setSingleFilterParam('company', '');
        },
      });
    }
    if (urlRole) {
      chips.push({
        key: 'role',
        label: `Role: ${urlRole}`,
        onRemove: () => setSingleFilterParam('role', ''),
      });
    }
    if (urlWorkMode) {
      chips.push({
        key: 'work_mode',
        label: `Work Mode: ${WORK_MODE_LABELS[urlWorkMode] ?? urlWorkMode}`,
        onRemove: () => setSingleFilterParam('work_mode', ''),
      });
    }
    if (urlEmploymentType) {
      chips.push({
        key: 'emp_type',
        label: `Type: ${urlEmploymentType}`,
        onRemove: () => setSingleFilterParam('employment_type', ''),
      });
    }
    if (urlPostedWithinDays) {
      chips.push({
        key: 'recency',
        label: `Posted: Last ${urlPostedWithinDays}d`,
        onRemove: () => setSingleFilterParam('posted_within_days', ''),
      });
    }
    if (urlSource) {
      chips.push({
        key: 'source',
        label: `Source: ${urlSource}`,
        onRemove: () => setSingleFilterParam('source', ''),
      });
    }
    if (urlExperienceLevel) {
      chips.push({
        key: 'experience_level',
        label: `Experience: ${EXPERIENCE_LEVEL_LABELS[urlExperienceLevel] ?? urlExperienceLevel}`,
        onRemove: () => setSingleFilterParam('experience_level', ''),
      });
    }
    for (const sk of urlSkills) {
      chips.push({
        key: `skill:${sk}`,
        label: `Skill: ${sk}`,
        onRemove: () => {
          updateUrl((next) => {
            const remaining = next.getAll('skills').filter((item) => item !== sk);
            next.delete('skills');
            for (const r of remaining) next.append('skills', r);
            next.delete('page');
          });
        },
      });
    }
    return chips;
  }, [
    urlQ,
    urlIncludeDescriptions,
    urlCountry,
    urlCity,
    urlCompany,
    urlRole,
    urlWorkMode,
    urlEmploymentType,
    urlPostedWithinDays,
    urlSource,
    urlExperienceLevel,
    urlSkillsKey,
  ]);

  const startIdx = jobsResp && jobsResp.total_count > 0 ? (jobsResp.page - 1) * jobsResp.page_size + 1 : 0;
  const endIdx = jobsResp ? Math.min(jobsResp.page * jobsResp.page_size, jobsResp.total_count) : 0;

  return (
    <div>
      <PageHeader
        title="Job Explorer"
        description="Search and inspect live active technology job openings across curated ATS boards and job feeds"
      />

      {/* Search + Filter Panel */}
      <section className="bg-white border border-gray-200 rounded-lg p-4 mb-6 space-y-4">
        <div className="flex flex-col md:flex-row gap-3">
          <div className="flex-1">
            <SearchInput
              value={searchInput}
              onChange={setSearchInput}
              placeholder="Search by job title, company, skill, location, or keywords..."
            />
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="jobs-sort-select" className="text-xs font-medium text-gray-500 whitespace-nowrap">
              Sort by
            </label>
            <select
              id="jobs-sort-select"
              value={urlSort}
              onChange={(e) => {
                const val = e.target.value as JobSortOption;
                updateUrl((next) => {
                  if (val && val !== 'newest') next.set('sort', val);
                  else next.delete('sort');
                  next.delete('page');
                });
              }}
              className="px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="title_asc">Job title (A–Z)</option>
              <option value="company_asc">Company (A–Z)</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-gray-600">
          <label className="inline-flex items-center gap-2 cursor-pointer select-none font-medium text-gray-700">
            <input
              type="checkbox"
              checked={urlIncludeDescriptions}
              onChange={(e) => setSingleFilterParam('include_descriptions', e.target.checked ? 'true' : '')}
              className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
            />
            <span>Include job descriptions</span>
          </label>
          <span className="text-[11px] text-gray-500">
            Standard search covers title, company, location, and skills. Enabling descriptions may take longer.
          </span>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-gray-100">
          <div className="flex items-center gap-2 text-xs font-semibold text-gray-700 uppercase tracking-wider">
            <SlidersHorizontal size={14} className="text-blue-600" />
            <span>Filters</span>
          </div>
          {activeFilterChips.length > 0 && (
            <button
              type="button"
              onClick={clearAllFilters}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              <RotateCcw size={12} />
              Clear all filters
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <div>
            <label htmlFor="filter-country" className="block text-[11px] font-medium text-gray-500 mb-1">
              Country
            </label>
            <select
              id="filter-country"
              value={urlCountry}
              onChange={(e) => setSingleFilterParam('country', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">All countries</option>
              {filtersMeta?.countries.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label} ({c.value}) · {c.count}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-city" className="block text-[11px] font-medium text-gray-500 mb-1">
              City
            </label>
            <input
              id="filter-city"
              list="explorer-cities-list"
              value={cityInput}
              onChange={(e) => setCityInput(e.target.value)}
              placeholder="e.g. Berlin, San Francisco"
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            />
            <datalist id="explorer-cities-list">
              {filtersMeta?.cities.map((c) => (
                <option key={c.value} value={c.value} />
              ))}
            </datalist>
          </div>

          <div>
            <label htmlFor="filter-company" className="block text-[11px] font-medium text-gray-500 mb-1">
              Company
            </label>
            <input
              id="filter-company"
              list="explorer-companies-list"
              value={companyInput}
              onChange={(e) => setCompanyInput(e.target.value)}
              placeholder="e.g. Databricks, Stripe"
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            />
            <datalist id="explorer-companies-list">
              {filtersMeta?.companies.map((c) => (
                <option key={c.value} value={c.value} />
              ))}
            </datalist>
          </div>

          <div>
            <label htmlFor="filter-role" className="block text-[11px] font-medium text-gray-500 mb-1">
              Technology Role
            </label>
            <select
              id="filter-role"
              value={urlRole}
              onChange={(e) => setSingleFilterParam('role', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">All roles</option>
              {filtersMeta?.roles.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-work-mode" className="block text-[11px] font-medium text-gray-500 mb-1">
              Work Mode
            </label>
            <select
              id="filter-work-mode"
              value={urlWorkMode}
              onChange={(e) => setSingleFilterParam('work_mode', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">All work modes</option>
              {(filtersMeta?.work_modes ?? ['remote', 'hybrid', 'on_site', 'unknown']).map((wm) => (
                <option key={wm} value={wm}>
                  {WORK_MODE_LABELS[wm] ?? wm}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-emp-type" className="block text-[11px] font-medium text-gray-500 mb-1">
              Employment Type
            </label>
            <select
              id="filter-emp-type"
              value={urlEmploymentType}
              onChange={(e) => setSingleFilterParam('employment_type', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">All types</option>
              {filtersMeta?.employment_types.map((et) => (
                <option key={et} value={et}>
                  {et}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-recency" className="block text-[11px] font-medium text-gray-500 mb-1">
              Posting Recency
            </label>
            <select
              id="filter-recency"
              value={urlPostedWithinDays}
              onChange={(e) => setSingleFilterParam('posted_within_days', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              {RECENCY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-source" className="block text-[11px] font-medium text-gray-500 mb-1">
              Source
            </label>
            <select
              id="filter-source"
              value={urlSource}
              onChange={(e) => setSingleFilterParam('source', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">All sources</option>
              {filtersMeta?.sources.map((src) => (
                <option key={src} value={src}>
                  {src}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-experience-level" className="block text-[11px] font-medium text-gray-500 mb-1">
              Experience Level
            </label>
            <select
              id="filter-experience-level"
              value={urlExperienceLevel}
              onChange={(e) => setSingleFilterParam('experience_level', e.target.value)}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">All experience levels</option>
              <option value="fresher">Fresher / Entry Level</option>
              <option value="internship">Internship</option>
              <option value="junior">Junior (1–2 years)</option>
              <option value="mid">Mid-Level (3–5 years)</option>
              <option value="senior">Senior (5+ years)</option>
              <option value="not_specified">Not specified</option>
            </select>
          </div>

          <div>
            <label htmlFor="filter-skill" className="block text-[11px] font-medium text-gray-500 mb-1">
              Add Skill Filter
            </label>
            <select
              id="filter-skill"
              value=""
              onChange={(e) => {
                const val = e.target.value;
                if (val && !urlSkills.includes(val)) {
                  updateUrl((next) => {
                    next.append('skills', val);
                    next.delete('page');
                  });
                }
              }}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900"
            >
              <option value="">Select skill...</option>
              {filtersMeta?.skills.map((s) => (
                <option key={s.value} value={s.value} disabled={urlSkills.includes(s.value)}>
                  {s.label} ({s.count})
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Active filter chips */}
        {activeFilterChips.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-gray-100">
            {activeFilterChips.map((chip) => (
              <button
                key={chip.key}
                type="button"
                onClick={chip.onRemove}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100"
              >
                <span>{chip.label}</span>
                <X size={12} />
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Results Area */}
      {loading ? (
        <LoadingState message="Searching active job postings..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadJobs} />
      ) : !jobsResp || jobsResp.items.length === 0 ? (
        <EmptyState
          title="No matching jobs found"
          message="Try broadening your search terms or clearing one or more filters."
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4 text-xs text-gray-600">
            <span data-testid="jobs-result-count" className="font-medium">
              Showing {startIdx.toLocaleString()}–{endIdx.toLocaleString()} of{' '}
              {jobsResp.total_count.toLocaleString()} active jobs
            </span>
            <div className="flex items-center gap-2">
              <label htmlFor="jobs-page-size">Per page</label>
              <select
                id="jobs-page-size"
                value={urlPageSize}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  updateUrl((next) => {
                    if (val === 50) next.set('page_size', '50');
                    else next.delete('page_size');
                    next.delete('page');
                  });
                }}
                className="px-2 py-1 border border-gray-200 rounded bg-white text-gray-900"
              >
                <option value={20}>20</option>
                <option value={50}>50</option>
              </select>
            </div>
          </div>

          <div className="space-y-4 mb-6">
            {jobsResp.items.map((job) => (
              <JobCard
                key={job.job_id}
                job={job}
                isSaved={savedIds.has(job.job_id)}
                onToggleSave={handleToggleSave}
              />
            ))}
          </div>

          {jobsResp.total_pages > 1 && (
            <nav
              aria-label="Pagination"
              className="flex items-center justify-between bg-white border border-gray-200 rounded-lg px-4 py-3 text-sm"
            >
              <button
                type="button"
                disabled={jobsResp.page <= 1}
                onClick={() => {
                  const prevPage = Math.max(1, jobsResp.page - 1);
                  updateUrl((next) => {
                    if (prevPage > 1) next.set('page', String(prevPage));
                    else next.delete('page');
                  });
                }}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <ChevronLeft size={16} />
                Previous
              </button>
              <span className="text-xs font-medium text-gray-600">
                Page {jobsResp.page} of {jobsResp.total_pages}
              </span>
              <button
                type="button"
                disabled={jobsResp.page >= jobsResp.total_pages}
                onClick={() => {
                  const nextPage = Math.min(jobsResp.total_pages, jobsResp.page + 1);
                  updateUrl((next) => {
                    next.set('page', String(nextPage));
                  });
                }}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Next
                <ChevronRight size={16} />
              </button>
            </nav>
          )}
        </>
      )}
    </div>
  );
}
