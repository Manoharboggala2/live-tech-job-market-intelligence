import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, Lightbulb, Percent, Users, X } from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import ChartCard from '../components/common/ChartCard';
import SearchInput from '../components/common/SearchInput';
import KPICard from '../components/common/KPICard';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import EmptyState from '../components/common/EmptyState';
import DataTable from '../components/common/DataTable';
import SkillBadge from '../components/common/SkillBadge';
import GlobalFilterBar from '../components/common/GlobalFilterBar';
import HorizontalSkillBarChart from '../components/charts/HorizontalSkillBarChart';
import { useGlobalFilters } from '../context/FiltersContext';
import { analyticsApi, ApiError, isAbortError } from '../services/analyticsApi';
import type { SkillDetailResponse, SkillsListResponse } from '../types/analytics';
import type { SkillDemandItem } from '../types';

export default function SkillExplorer() {
  const { filters, metadata, loadingMetadata, metadataError } = useGlobalFilters();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [skillsResp, setSkillsResp] = useState<SkillsListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const [selectedSkillId, setSelectedSkillId] = useState<number | null>(null);
  const [skillDetail, setSkillDetail] = useState<SkillDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailRetryTick, setDetailRetryTick] = useState(0);

  // Reset to page 1 when global filters change
  useEffect(() => {
    setPage(1);
  }, [
    filters.snapshot_date,
    filters.country,
    filters.work_mode,
    filters.source,
    filters.employment_type,
  ]);

  const retryLoad = useCallback(() => setRetryTick((t) => t + 1), []);

  useEffect(() => {
    if (loadingMetadata && !metadata && !metadataError) {
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    analyticsApi
      .getSkills(
        {
          snapshot_date: filters.snapshot_date || undefined,
          country: filters.country || undefined,
          work_mode: filters.work_mode || undefined,
          source: filters.source || undefined,
          employment_type: filters.employment_type || undefined,
          page,
          page_size: pageSize,
        },
        controller.signal
      )
      .then((data) => {
        if (controller.signal.aborted) return;
        setSkillsResp(data);
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load skill demand metrics. Please try again."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [
    loadingMetadata,
    metadata,
    metadataError,
    filters.snapshot_date,
    filters.country,
    filters.work_mode,
    filters.source,
    filters.employment_type,
    page,
    retryTick,
  ]);

  useEffect(() => {
    if (selectedSkillId === null) {
      setSkillDetail(null);
      setDetailError(null);
      return;
    }

    const controller = new AbortController();
    setDetailLoading(true);
    setDetailError(null);

    analyticsApi
      .getSkillDetail(
        selectedSkillId,
        {
          snapshot_date: filters.snapshot_date || undefined,
          country: filters.country || undefined,
          work_mode: filters.work_mode || undefined,
          source: filters.source || undefined,
          employment_type: filters.employment_type || undefined,
          limit: 50,
        },
        controller.signal
      )
      .then((detail) => {
        if (!controller.signal.aborted) {
          setSkillDetail(detail);
        }
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setDetailError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load skill details. Please try again."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setDetailLoading(false);
        }
      });

    return () => controller.abort();
  }, [
    selectedSkillId,
    filters.snapshot_date,
    filters.country,
    filters.work_mode,
    filters.source,
    filters.employment_type,
    detailRetryTick,
  ]);

  const filteredItems = useMemo(() => {
    if (!skillsResp) return [];
    const term = search.trim().toLowerCase();
    if (!term) return skillsResp.items;
    return skillsResp.items.filter(
      (item) =>
        item.skill_name.toLowerCase().includes(term) ||
        (item.category && item.category.toLowerCase().includes(term))
    );
  }, [skillsResp, search]);

  const chartData: SkillDemandItem[] = useMemo(
    () =>
      filteredItems.slice(0, 12).map((row) => ({
        skill: row.skill_name,
        demandCount: row.job_count,
        sharePercent: row.demand_percentage,
      })),
    [filteredItems]
  );

  const totalPages = skillsResp
    ? Math.max(1, Math.ceil(skillsResp.total_skills / skillsResp.page_size))
    : 1;

  const topSkill = skillsResp?.items[0];

  return (
    <div>
      <PageHeader
        title="Skill Intelligence"
        description="Searchable, paginated skill demand rankings, percentages, and matching job postings"
      />

      <GlobalFilterBar scopeNote="All filters synchronize directly with /api/analytics/skills and skill detail." />

      {loading ? (
        <LoadingState message="Loading skill intelligence..." />
      ) : error ? (
        <ErrorState message={error} onRetry={retryLoad} />
      ) : !skillsResp ? (
        <EmptyState title="No skill data" message="No skill records returned." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
            <KPICard
              title="Skills Matching Filters"
              value={skillsResp.total_skills}
              icon={Lightbulb}
            />
            <KPICard
              title="Job Population"
              value={skillsResp.population_jobs}
              icon={Users}
            />
            <KPICard
              title="Top Skill Share (Page 1)"
              value={
                topSkill
                  ? `${topSkill.skill_name} (${topSkill.demand_percentage}%)`
                  : '-'
              }
              icon={Percent}
            />
          </div>

          <ChartCard
            title="Top-Demand Skills Visualization"
            subtitle={`Showing top ${chartData.length} skills on page ${skillsResp.page} (snapshot ${skillsResp.snapshot_date})`}
            className="mb-6"
          >
            <HorizontalSkillBarChart data={chartData} />
          </ChartCard>

          <ChartCard
            title="Skills Demand Table"
            subtitle="Click any skill row to inspect matching job postings and direct job links"
            action={
              <div className="w-full sm:w-64">
                <SearchInput
                  value={search}
                  onChange={setSearch}
                  placeholder="Filter current page by skill or category..."
                />
              </div>
            }
            className="mb-6"
          >
            {filteredItems.length === 0 ? (
              <EmptyState
                title="No matching skills"
                message="Try clearing your search term or adjusting global filters."
              />
            ) : (
              <>
                <DataTable
                  headers={['Skill', 'Category', 'Job Count', 'Demand %', 'Action']}
                  rows={filteredItems.map((row) => [
                    <span key={`name-${row.skill_id}`} className="font-medium text-gray-900">
                      {row.skill_name}
                    </span>,
                    row.category ? (
                      <SkillBadge key={`cat-${row.skill_id}`} skill={row.category} />
                    ) : (
                      <span className="text-xs text-gray-400">Uncategorized</span>
                    ),
                    row.job_count.toLocaleString(),
                    `${row.demand_percentage.toFixed(1)}%`,
                    <button
                      key={`btn-${row.skill_id}`}
                      type="button"
                      onClick={() => setSelectedSkillId(row.skill_id)}
                      className={`text-xs font-medium px-2.5 py-1 rounded border transition-colors ${
                        selectedSkillId === row.skill_id
                          ? 'bg-blue-600 text-white border-blue-600'
                          : 'text-blue-600 border-blue-200 hover:bg-blue-50'
                      }`}
                    >
                      {selectedSkillId === row.skill_id ? 'Selected' : 'View Jobs'}
                    </button>,
                  ])}
                />

                {/* Pagination */}
                <div className="flex items-center justify-between pt-4 mt-4 border-t border-gray-100 text-xs text-gray-600">
                  <span>
                    Page {skillsResp.page} of {totalPages} ({skillsResp.total_skills} total skills)
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-gray-200 disabled:opacity-40 hover:bg-gray-50"
                    >
                      <ChevronLeft size={14} />
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-gray-200 disabled:opacity-40 hover:bg-gray-50"
                    >
                      Next
                      <ChevronRight size={14} />
                    </button>
                  </div>
                </div>
              </>
            )}
          </ChartCard>

          {/* Skill Detail View */}
          {selectedSkillId !== null && (
            <ChartCard
              title={
                skillDetail
                  ? `Skill Detail: ${skillDetail.skill_name}`
                  : 'Skill Detail'
              }
              subtitle={
                skillDetail
                  ? `${skillDetail.demand_count} matching jobs in snapshot ${skillDetail.snapshot_date}${
                      skillDetail.category ? ` · Category: ${skillDetail.category}` : ''
                    }`
                  : 'Loading matching job postings...'
              }
              action={
                <button
                  type="button"
                  onClick={() => setSelectedSkillId(null)}
                  className="p-1.5 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100"
                  aria-label="Close skill detail"
                >
                  <X size={16} />
                </button>
              }
            >
              {detailLoading ? (
                <LoadingState message="Loading matching jobs..." />
              ) : detailError ? (
                <ErrorState message={detailError} onRetry={() => setDetailRetryTick((t) => t + 1)} />
              ) : !skillDetail || skillDetail.jobs.length === 0 ? (
                <EmptyState
                  title="No matching jobs"
                  message="No active jobs match this skill under the current filters."
                />
              ) : (
                <DataTable
                  headers={[
                    'Job Title',
                    'Company',
                    'Country',
                    'Work Mode',
                    'Employment',
                    'Source',
                    'Posted',
                    'Link',
                  ]}
                  rows={skillDetail.jobs.map((job) => [
                    <span key={`t-${job.job_id}`} className="font-medium text-gray-900">
                      {job.title}
                    </span>,
                    job.company_name,
                    `${job.country_name} (${job.country_code})`,
                    job.work_mode,
                    job.employment_type,
                    job.source_name,
                    job.posted_date || '-',
                    job.job_url ? (
                      <a
                        key={`url-${job.job_id}`}
                        href={job.job_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
                      >
                        Open <ExternalLink size={12} />
                      </a>
                    ) : (
                      <span className="text-xs text-gray-400">-</span>
                    ),
                  ])}
                />
              )}
            </ChartCard>
          )}
        </>
      )}
    </div>
  );
}
