import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Briefcase,
  Building2,
  Calendar,
  DollarSign,
  Lightbulb,
  MapPin,
} from 'lucide-react';
import KPICard from '../components/common/KPICard';
import PageHeader from '../components/common/PageHeader';
import ChartCard from '../components/common/ChartCard';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import EmptyState from '../components/common/EmptyState';
import DataTable from '../components/common/DataTable';
import GlobalFilterBar from '../components/common/GlobalFilterBar';
import DataFreshnessIndicator from '../components/common/DataFreshnessIndicator';
import HorizontalSkillBarChart from '../components/charts/HorizontalSkillBarChart';
import DonutChartCard from '../components/charts/DonutChartCard';
import LocationBarChart from '../components/charts/LocationBarChart';
import { useGlobalFilters } from '../context/FiltersContext';
import { analyticsApi, ApiError, isAbortError } from '../services/analyticsApi';
import type {
  DataQualityResponse,
  OverviewResponse,
  SkillsListResponse,
} from '../types/analytics';
import type { DistributionItem, SkillDemandItem } from '../types';

const WORK_MODE_COLORS = ['#2563eb', '#059669', '#d97706', '#6b7280'];
const SOURCE_COLORS = ['#0284c7', '#7c3aed', '#059669', '#d97706'];

function toDistribution(items: { label: string; count: number }[], total: number): DistributionItem[] {
  if (total <= 0) return [];
  return items.map((item) => ({
    name: item.label,
    count: item.count,
    percentage: Number(((100 * item.count) / total).toFixed(1)),
  }));
}

export default function MarketOverview() {
  const { filters, metadata, loadingMetadata, metadataError } = useGlobalFilters();
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [topSkillsResp, setTopSkillsResp] = useState<SkillsListResponse | null>(null);
  const [dataQuality, setDataQuality] = useState<DataQualityResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const loadData = useCallback(() => {
    setRetryTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (loadingMetadata && !metadata && !metadataError) {
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    Promise.all([
      analyticsApi.getOverview(filters.snapshot_date || undefined, controller.signal),
      analyticsApi.getSkills(
        {
          snapshot_date: filters.snapshot_date || undefined,
          country: filters.country || undefined,
          work_mode: filters.work_mode || undefined,
          source: filters.source || undefined,
          employment_type: filters.employment_type || undefined,
          page: 1,
          page_size: 10,
        },
        controller.signal
      ),
      analyticsApi.getDataQuality(controller.signal),
    ])
      .then(([ov, sk, dq]) => {
        if (controller.signal.aborted) return;
        setOverview(ov);
        setTopSkillsResp(sk);
        setDataQuality(dq);
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load market overview metrics. Please try again."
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
    retryTick,
  ]);

  const topSkillsChartData: SkillDemandItem[] = useMemo(() => {
    if (!topSkillsResp) return [];
    return topSkillsResp.items.map((row) => ({
      skill: row.skill_name,
      demandCount: row.job_count,
      sharePercent: row.demand_percentage,
    }));
  }, [topSkillsResp]);

  const workModeDist = useMemo(
    () => (overview ? toDistribution(overview.by_work_mode, overview.total_jobs) : []),
    [overview]
  );

  const sourceDist = useMemo(
    () => (overview ? toDistribution(overview.by_source, overview.total_jobs) : []),
    [overview]
  );

  const employmentDist = useMemo(
    () => (overview ? toDistribution(overview.by_employment_type, overview.total_jobs) : []),
    [overview]
  );

  const locationDist: DistributionItem[] = useMemo(() => {
    if (!overview || overview.total_jobs <= 0) return [];
    return overview.by_location.map((loc) => ({
      name: loc.country_name,
      count: loc.count,
      percentage: Number(((100 * loc.count) / overview.total_jobs).toFixed(1)),
    }));
  }, [overview]);

  const salaryCoverageDisplay = useMemo(() => {
    if (!dataQuality) return '-';
    if (dataQuality.total_core_jobs <= 0) return '0 / 0';
    const pct = ((100 * dataQuality.salary_coverage_count) / dataQuality.total_core_jobs).toFixed(0);
    return `${dataQuality.salary_coverage_count} / ${dataQuality.total_core_jobs} (${pct}%)`;
  }, [dataQuality]);

  return (
    <div>
      <PageHeader
        title="Market Overview"
        description="Live snapshot-backed tech job market intelligence served from the FastAPI Analytics API"
        rightSlot={
          !loading && !error && overview ? (
            <DataFreshnessIndicator freshness={overview.freshness} />
          ) : undefined
        }
      />

      <GlobalFilterBar
        scopeNote="Overview & breakdowns reflect the selected snapshot date; Top Skills chart also applies dimension filters."
      />

      {loading ? (
        <LoadingState message="Loading market overview..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadData} />
      ) : !overview ? (
        <EmptyState title="No overview data" message="No analytics snapshot is available." />
      ) : (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
            <KPICard
              title="Total Jobs"
              value={overview.total_jobs}
              icon={Briefcase}
            />
            <KPICard
              title="Total Skills"
              value={topSkillsResp?.total_skills ?? 0}
              icon={Lightbulb}
            />
            <KPICard
              title="Total Companies"
              value={overview.by_company.length}
              icon={Building2}
            />
            <KPICard
              title="Locations Represented"
              value={overview.by_location.length}
              icon={MapPin}
            />
            <KPICard
              title="Latest Snapshot Date"
              value={overview.snapshot_date}
              icon={Calendar}
            />
            <KPICard
              title="Salary Data Coverage"
              value={salaryCoverageDisplay}
              icon={DollarSign}
            />
          </div>

          {/* Top Skills & Work Mode */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <ChartCard
              title="Top In-Demand Skills"
              subtitle={`Top ${topSkillsChartData.length} skills across ${topSkillsResp?.population_jobs ?? 0} matching jobs`}
            >
              <HorizontalSkillBarChart data={topSkillsChartData} />
            </ChartCard>

            <ChartCard
              title="Work Mode Distribution"
              subtitle={`Snapshot ${overview.snapshot_date} · ${overview.total_jobs} active jobs`}
            >
              <DonutChartCard data={workModeDist} colors={WORK_MODE_COLORS} />
            </ChartCard>
          </div>

          {/* Jobs by Location & Source Distribution */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <ChartCard
              title="Jobs by Location"
              subtitle="Distribution across represented countries and unspecified regions"
            >
              <LocationBarChart data={locationDist} />
            </ChartCard>

            <ChartCard
              title="Jobs by Source"
              subtitle="Active snapshot postings grouped by ingestion source"
            >
              <DonutChartCard data={sourceDist} colors={SOURCE_COLORS} />
            </ChartCard>
          </div>

          {/* Employment Type & Top Hiring Companies */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard
              title="Employment Type Breakdown"
              subtitle="Distribution across normalized employment categories"
            >
              <DonutChartCard data={employmentDist} />
            </ChartCard>

            <ChartCard
              title="Top Companies in Snapshot"
              subtitle="Companies ranked by active posting count"
            >
              {overview.by_company.length === 0 ? (
                <EmptyState title="No company data" message="No companies found in this snapshot." />
              ) : (
                <DataTable
                  headers={['Company', 'Active Jobs', 'Share']}
                  rows={overview.by_company.slice(0, 10).map((c) => [
                    <span key={c.label} className="font-medium text-gray-900">{c.label}</span>,
                    c.count.toLocaleString(),
                    overview.total_jobs > 0
                      ? `${((100 * c.count) / overview.total_jobs).toFixed(1)}%`
                      : '0%',
                  ])}
                />
              )}
            </ChartCard>
          </div>
        </>
      )}
    </div>
  );
}
