import { useCallback, useState } from 'react';
import { useAuth } from '../../../context/AuthContext';
import LoadingState from '../../../components/common/LoadingState';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import DepthCard3D from '../components/DepthCard3D';
import SkillRadarChart from '../components/SkillRadarChart';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { careerIntelligenceApi } from '../services/careerIntelligenceApi';

export default function SkillDemandRadarPage() {
  const { accessToken } = useAuth();
  const [country, setCountry] = useState('');
  const [role, setRole] = useState('');

  const fetcher = useCallback(
    (signal: AbortSignal) =>
      careerIntelligenceApi.getSkillDemand(
        accessToken || '',
        {
          country: country.trim().toUpperCase() || undefined,
          role: role.trim() || undefined,
          limit: 15,
        },
        signal
      ),
    [accessToken, country, role]
  );

  const { data, loading, error, reload } = useCareerFetch(
    fetcher,
    [accessToken, country, role],
    Boolean(accessToken)
  );

  return (
    <CareerShellLayout
      title="Skill Demand Radar"
      subtitle="Live analytics snapshot demand overlaid with your confirmed and pending-review skills."
    >
      <div className="flex flex-wrap items-center gap-3 bg-white/85 border border-slate-200 rounded-xl p-4">
        <input
          type="text"
          maxLength={2}
          value={country}
          onChange={(e) => setCountry(e.target.value)}
          placeholder="Country code (e.g. IN, US)"
          aria-label="Filter by country code"
          className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 bg-white w-44 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <input
          type="text"
          maxLength={80}
          value={role}
          onChange={(e) => setRole(e.target.value)}
          placeholder="Role filter (e.g. Backend)"
          aria-label="Filter by role"
          className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 bg-white w-56 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      {loading && <LoadingState message="Loading market skill demand..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load skill demand radar"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && (
        <>
          {!data.trend_available && data.items.length > 0 && (
            <CareerEmptyState
              title="Snapshot trend deltas unavailable"
              description="Fewer than two comparable analytics snapshots exist for this filter. Showing current snapshot demand without fabricated trend deltas."
            />
          )}

          {data.items.length === 0 ? (
            <CareerEmptyState
              title="No matching market skill data"
              description="No active snapshot job postings matched your current filters."
            />
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <DepthCard3D>
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-sm font-semibold text-slate-900">Top Skills by Job Share</h2>
                  <span className="text-xs text-slate-500">
                    Snapshot {data.snapshot_date} ({data.population_jobs.toLocaleString()} jobs)
                  </span>
                </div>
                <SkillRadarChart items={data.items} />
              </DepthCard3D>

              <DepthCard3D>
                <h2 className="text-sm font-semibold text-slate-900 mb-3">Skill Coverage Breakdown</h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-slate-500 border-b border-slate-200">
                      <tr>
                        <th className="py-2 pr-3 font-medium">Skill</th>
                        <th className="py-2 pr-3 font-medium">Jobs</th>
                        <th className="py-2 pr-3 font-medium">Trend</th>
                        <th className="py-2 font-medium">Your Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.items.map((item) => (
                        <tr key={item.skill_id}>
                          <td className="py-2 pr-3 font-semibold text-slate-900">{item.skill_name}</td>
                          <td className="py-2 pr-3 text-slate-600">
                            {item.job_count} ({item.share_percent}%)
                          </td>
                          <td className="py-2 pr-3 text-slate-600">
                            {item.trend_delta_percent !== null
                              ? `${item.trend_delta_percent >= 0 ? '+' : ''}${item.trend_delta_percent}%`
                              : '—'}
                          </td>
                          <td className="py-2">
                            <span
                              className={`px-2 py-0.5 rounded-full font-medium border ${
                                item.user_skill_status === 'confirmed'
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                  : item.user_skill_status === 'pending_review'
                                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                                    : 'bg-slate-100 text-slate-600 border-slate-200'
                              }`}
                            >
                              {item.user_skill_status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </DepthCard3D>
            </div>
          )}
        </>
      )}
    </CareerShellLayout>
  );
}
