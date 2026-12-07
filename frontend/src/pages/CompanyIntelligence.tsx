import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Briefcase, Building2, ChevronLeft, ChevronRight } from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import ChartCard from '../components/common/ChartCard';
import KPICard from '../components/common/KPICard';
import SearchInput from '../components/common/SearchInput';
import SkillBadge from '../components/common/SkillBadge';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import EmptyState from '../components/common/EmptyState';
import DataTable from '../components/common/DataTable';
import GlobalFilterBar from '../components/common/GlobalFilterBar';
import { useGlobalFilters } from '../context/FiltersContext';
import { analyticsApi, ApiError, isAbortError } from '../services/analyticsApi';
import type { CompaniesResponse } from '../types/analytics';

export default function CompanyIntelligence() {
  const { filters, metadata, loadingMetadata, metadataError } = useGlobalFilters();
  const [companiesResp, setCompaniesResp] = useState<CompaniesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const retryLoad = useCallback(() => setRetryTick((t) => t + 1), []);

  useEffect(() => {
    if (loadingMetadata && !metadata && !metadataError) {
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    analyticsApi
      .getCompanies(
        {
          snapshot_date: filters.snapshot_date || undefined,
          limit: 100,
        },
        controller.signal
      )
      .then((data) => {
        if (!controller.signal.aborted) {
          setCompaniesResp(data);
        }
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load company analytics. Please try again."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [loadingMetadata, metadata, metadataError, filters.snapshot_date, retryTick]);

  useEffect(() => {
    setPage(1);
  }, [search, filters.snapshot_date]);

  const filteredCompanies = useMemo(() => {
    const items = companiesResp?.items ?? [];
    const term = search.trim().toLowerCase();
    if (!term) return items;
    return items.filter(
      (c) =>
        c.company_name.toLowerCase().includes(term) ||
        c.top_skills.some((s) => s.toLowerCase().includes(term))
    );
  }, [companiesResp, search]);

  const totalPages = Math.max(1, Math.ceil(filteredCompanies.length / pageSize));
  const paginatedCompanies = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filteredCompanies.slice(start, start + pageSize);
  }, [filteredCompanies, page]);

  const totalCompanyJobs = useMemo(
    () => (companiesResp?.items ?? []).reduce((sum, c) => sum + c.job_count, 0),
    [companiesResp]
  );

  return (
    <div>
      <PageHeader
        title="Company Intelligence"
        description="Companies ranked by active job count and their top requested technical skills"
      />

      <GlobalFilterBar
        showDimensionFilters={false}
        scopeNote="Company rankings reflect the selected snapshot date from /api/analytics/companies."
      />

      {loading ? (
        <LoadingState message="Loading company intelligence..." />
      ) : error ? (
        <ErrorState message={error} onRetry={retryLoad} />
      ) : !companiesResp || companiesResp.items.length === 0 ? (
        <EmptyState
          title="No company data"
          message="No hiring companies were returned for this snapshot."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-6">
            <KPICard
              title="Companies Hiring"
              value={companiesResp.items.length}
              icon={Building2}
            />
            <KPICard
              title="Total Active Postings Across Companies"
              value={totalCompanyJobs}
              icon={Briefcase}
            />
          </div>

          <ChartCard
            title="Top Hiring Companies"
            subtitle={`Snapshot ${companiesResp.snapshot_date} · Ranked by active job count`}
            className="mb-6"
          >
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={filteredCompanies.slice(0, 10)}
                  layout="vertical"
                  margin={{ top: 4, right: 36, left: 16, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" horizontal={false} />
                  <XAxis
                    type="number"
                    allowDecimals={false}
                    tick={{ fontSize: 12, fill: '#4b5563' }}
                    axisLine={{ stroke: '#d1d5db' }}
                    tickLine={false}
                  />
                  <YAxis
                    dataKey="company_name"
                    type="category"
                    width={140}
                    tick={{ fontSize: 12, fill: '#1f2937', fontWeight: 500 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    cursor={{ fill: '#f3f4f6' }}
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderRadius: 6,
                      border: '1px solid #d1d5db',
                      fontSize: 13,
                    }}
                    formatter={(value: number) => [`${value.toLocaleString()} jobs`, 'Active Postings']}
                  />
                  <Bar
                    dataKey="job_count"
                    name="Job Count"
                    fill="#0284c7"
                    radius={[0, 4, 4, 0]}
                    barSize={18}
                    isAnimationActive={false}
                  >
                    <LabelList
                      dataKey="job_count"
                      position="right"
                      style={{ fontSize: 11, fill: '#4b5563', fontWeight: 500 }}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <ChartCard
            title="Company Rankings & Top Skills"
            subtitle="Search by company name or top skill"
            action={
              <div className="w-full sm:w-64">
                <SearchInput
                  value={search}
                  onChange={setSearch}
                  placeholder="Search companies or skills..."
                />
              </div>
            }
          >
            {paginatedCompanies.length === 0 ? (
              <EmptyState
                title="No matching companies"
                message="Try clearing your search filter."
              />
            ) : (
              <>
                <DataTable
                  headers={['Rank', 'Company', 'Active Jobs', 'Top Requested Skills']}
                  rows={paginatedCompanies.map((company, idx) => [
                    `#${(page - 1) * pageSize + idx + 1}`,
                    <span key={`c-${company.company_id}`} className="font-medium text-gray-900">
                      {company.company_name}
                    </span>,
                    company.job_count.toLocaleString(),
                    company.top_skills.length > 0 ? (
                      <div key={`s-${company.company_id}`} className="flex flex-wrap gap-1.5">
                        {company.top_skills.map((skill) => (
                          <SkillBadge key={skill} skill={skill} />
                        ))}
                      </div>
                    ) : (
                      <span className="text-xs text-gray-400">No mapped technical skills</span>
                    ),
                  ])}
                />

                <div className="flex items-center justify-between pt-4 mt-4 border-t border-gray-100 text-xs text-gray-600">
                  <span>
                    Page {page} of {totalPages} ({filteredCompanies.length} companies)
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
        </>
      )}
    </div>
  );
}
