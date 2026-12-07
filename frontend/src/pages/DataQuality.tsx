import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  CopyCheck,
  Database,
  DollarSign,
  Layers,
  Link2,
  MapPinOff,
} from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import ChartCard from '../components/common/ChartCard';
import KPICard from '../components/common/KPICard';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import EmptyState from '../components/common/EmptyState';
import DataTable from '../components/common/DataTable';
import { analyticsApi, ApiError, isAbortError } from '../services/analyticsApi';
import type { DataQualityResponse } from '../types/analytics';

function formatPercent(count: number, total: number): string {
  if (total <= 0) return '0.0%';
  return `${((100 * count) / total).toFixed(1)}%`;
}

export default function DataQuality() {
  const [data, setData] = useState<DataQualityResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const retryLoad = useCallback(() => setRetryTick((t) => t + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    analyticsApi
      .getDataQuality(controller.signal)
      .then((resp) => {
        if (!controller.signal.aborted) {
          setData(resp);
        }
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load data quality metrics. Please try again."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [retryTick]);

  return (
    <div>
      <PageHeader
        title="Data Quality Dashboard"
        description="Core completeness, URL validity, skill mapping, salary coverage, and snapshot integrity metrics"
      />

      {loading ? (
        <LoadingState message="Loading data quality report..." />
      ) : error ? (
        <ErrorState message={error} onRetry={retryLoad} />
      ) : !data ? (
        <EmptyState title="No data quality report" message="No quality metrics returned." />
      ) : (
        <>
          {/* Counts & Dates */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <KPICard
              title="Total Core Jobs"
              value={data.total_core_jobs}
              icon={Database}
            />
            <KPICard
              title="Jobs With Valid URLs"
              value={`${data.jobs_with_valid_url} (${formatPercent(data.jobs_with_valid_url, data.total_core_jobs)})`}
              icon={Link2}
            />
            <KPICard
              title="Jobs Missing Locations"
              value={`${data.jobs_missing_location} (${formatPercent(data.jobs_missing_location, data.total_core_jobs)})`}
              icon={MapPinOff}
            />
            <KPICard
              title="Jobs Missing Skills"
              value={`${data.jobs_missing_skills} (${formatPercent(data.jobs_missing_skills, data.total_core_jobs)})`}
              icon={AlertTriangle}
            />
            <KPICard
              title="Cross-Source Duplicates"
              value={data.cross_source_duplicate_candidates}
              icon={CopyCheck}
            />
            <KPICard
              title="Salary Coverage"
              value={`${data.salary_coverage_count} (${formatPercent(data.salary_coverage_count, data.total_core_jobs)})`}
              icon={DollarSign}
            />
            <KPICard
              title="Snapshot Count"
              value={data.snapshot_dates_count}
              icon={Layers}
            />
            <KPICard
              title="Latest Snapshot Date"
              value={data.latest_snapshot_date || '-'}
              icon={Calendar}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <ChartCard
              title="Metric Definitions & Audit Breakdown"
              subtitle={`Evaluated over core job_postings (${data.total_core_jobs} records) · Latest snapshot: ${data.latest_snapshot_jobs} jobs`}
            >
              <DataTable
                headers={['Metric', 'Count', 'Share of Core Jobs', 'Definition']}
                rows={[
                  [
                    'Valid Job URLs',
                    data.jobs_with_valid_url,
                    formatPercent(data.jobs_with_valid_url, data.total_core_jobs),
                    'Core jobs with http/https job_url',
                  ],
                  [
                    'Missing / Unspecified Location',
                    data.jobs_missing_location,
                    formatPercent(data.jobs_missing_location, data.total_core_jobs),
                    "Core jobs with NULL location_id or country_code = 'XX'",
                  ],
                  [
                    'Missing Technical Skills',
                    data.jobs_missing_skills,
                    formatPercent(data.jobs_missing_skills, data.total_core_jobs),
                    'Core jobs with 0 rows in job_skills',
                  ],
                  [
                    'Cross-Source Duplicate Candidates',
                    data.cross_source_duplicate_candidates,
                    formatPercent(data.cross_source_duplicate_candidates, data.total_core_jobs),
                    'Matching normalized title + company across sources',
                  ],
                  [
                    'Salary Coverage',
                    data.salary_coverage_count,
                    formatPercent(data.salary_coverage_count, data.total_core_jobs),
                    'Core jobs with salary_min or salary_max',
                  ],
                ]}
              />
            </ChartCard>

            <ChartCard
              title="Source Coverage & Notes"
              subtitle="Core job distribution by ingestion source"
            >
              {data.source_coverage.length === 0 ? (
                <EmptyState title="No source coverage" message="No core sources recorded." />
              ) : (
                <DataTable
                  headers={['Source', 'Core Jobs', 'Share']}
                  rows={data.source_coverage.map((src) => [
                    <span key={src.source_name} className="font-medium text-gray-900">
                      {src.source_name}
                    </span>,
                    src.core_jobs.toLocaleString(),
                    formatPercent(src.core_jobs, data.total_core_jobs),
                  ])}
                />
              )}

              {data.summary_notes.length > 0 && (
                <div className="mt-5 pt-4 border-t border-gray-100 space-y-2">
                  <p className="text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    Pipeline Notes
                  </p>
                  {data.summary_notes.map((note, idx) => (
                    <div key={idx} className="flex items-start gap-2 text-xs text-gray-600">
                      <CheckCircle2 size={14} className="text-blue-600 mt-0.5 flex-shrink-0" />
                      <span>{note}</span>
                    </div>
                  ))}
                </div>
              )}
            </ChartCard>
          </div>
        </>
      )}
    </div>
  );
}
