import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Building, Globe, Laptop, MapPin } from 'lucide-react';
import PageHeader from '../components/common/PageHeader';
import ChartCard from '../components/common/ChartCard';
import KPICard from '../components/common/KPICard';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import EmptyState from '../components/common/EmptyState';
import DataTable from '../components/common/DataTable';
import GlobalFilterBar from '../components/common/GlobalFilterBar';
import { useGlobalFilters } from '../context/FiltersContext';
import { analyticsApi, ApiError, isAbortError } from '../services/analyticsApi';
import type { LocationsResponse } from '../types/analytics';

export default function RemoteIntelligence() {
  const { filters, metadata, loadingMetadata, metadataError } = useGlobalFilters();
  const [locationsResp, setLocationsResp] = useState<LocationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const retryLoad = useCallback(() => setRetryTick((t) => t + 1), []);

  useEffect(() => {
    if (loadingMetadata && !metadata && !metadataError) {
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    analyticsApi
      .getLocations(
        {
          snapshot_date: filters.snapshot_date || undefined,
          limit: 100,
        },
        controller.signal
      )
      .then((data) => {
        if (!controller.signal.aborted) {
          setLocationsResp(data);
        }
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load location analytics. Please try again."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [loadingMetadata, metadata, metadataError, filters.snapshot_date, retryTick]);

  const totals = useMemo(() => {
    const items = locationsResp?.items ?? [];
    return items.reduce(
      (acc, row) => ({
        countries: acc.countries + 1,
        remote: acc.remote + row.remote_jobs,
        hybrid: acc.hybrid + row.hybrid_jobs,
        onsite: acc.onsite + row.on_site_jobs,
      }),
      { countries: 0, remote: 0, hybrid: 0, onsite: 0 }
    );
  }, [locationsResp]);

  return (
    <div>
      <PageHeader
        title="Location Intelligence"
        description="Geographic distribution and remote, hybrid, and on-site work-mode breakdown by country"
      />

      <GlobalFilterBar
        showDimensionFilters={false}
        scopeNote="Location breakdowns are grouped by snapshot date from /api/analytics/locations."
      />

      {loading ? (
        <LoadingState message="Loading location intelligence..." />
      ) : error ? (
        <ErrorState message={error} onRetry={retryLoad} />
      ) : !locationsResp || locationsResp.items.length === 0 ? (
        <EmptyState
          title="No location data"
          message="No location records were returned for this snapshot."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <KPICard
              title="Locations Represented"
              value={totals.countries}
              icon={Globe}
            />
            <KPICard
              title="Remote Jobs"
              value={totals.remote}
              icon={Laptop}
            />
            <KPICard
              title="Hybrid Jobs"
              value={totals.hybrid}
              icon={MapPin}
            />
            <KPICard
              title="On-site Jobs"
              value={totals.onsite}
              icon={Building}
            />
          </div>

          <ChartCard
            title="Work-Mode Distribution by Country"
            subtitle={`Snapshot ${locationsResp.snapshot_date} · Remote, Hybrid, and On-site counts`}
            className="mb-6"
          >
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={locationsResp.items}
                  margin={{ top: 8, right: 16, left: 0, bottom: 24 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
                  <XAxis
                    dataKey="country_name"
                    tick={{ fontSize: 11, fill: '#4b5563' }}
                    axisLine={{ stroke: '#d1d5db' }}
                    tickLine={false}
                    interval={0}
                    angle={-20}
                    textAnchor="end"
                    height={52}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 12, fill: '#4b5563' }}
                    axisLine={false}
                    tickLine={false}
                    width={36}
                  />
                  <Tooltip
                    cursor={{ fill: '#f3f4f6' }}
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderRadius: 6,
                      border: '1px solid #d1d5db',
                      fontSize: 13,
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar
                    dataKey="remote_jobs"
                    name="Remote"
                    stackId="workmode"
                    fill="#2563eb"
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="hybrid_jobs"
                    name="Hybrid"
                    stackId="workmode"
                    fill="#059669"
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="on_site_jobs"
                    name="On-site"
                    stackId="workmode"
                    fill="#d97706"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <ChartCard
            title="Location-Level Job Counts"
            subtitle="Country and unspecified region counts returned by the Analytics API"
          >
            <DataTable
              headers={[
                'Country / Region',
                'Code',
                'Category',
                'Total Jobs',
                'Remote',
                'Hybrid',
                'On-site',
              ]}
              rows={locationsResp.items.map((loc) => [
                <span key={`name-${loc.country_code}`} className="font-medium text-gray-900">
                  {loc.country_name}
                </span>,
                loc.country_code,
                loc.location_category,
                loc.total_jobs.toLocaleString(),
                loc.remote_jobs.toLocaleString(),
                loc.hybrid_jobs.toLocaleString(),
                loc.on_site_jobs.toLocaleString(),
              ])}
            />
          </ChartCard>
        </>
      )}
    </div>
  );
}
