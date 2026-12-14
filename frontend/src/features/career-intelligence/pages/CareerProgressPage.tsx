import { useCallback, useState } from 'react';
import { useAuth } from '../../../context/AuthContext';
import LoadingState from '../../../components/common/LoadingState';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import DepthCard3D from '../components/DepthCard3D';
import ProgressTimelineChart from '../components/ProgressTimelineChart';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { careerIntelligenceApi } from '../services/careerIntelligenceApi';

export default function CareerProgressPage() {
  const { accessToken } = useAuth();
  const [days, setDays] = useState(90);

  const fetcher = useCallback(
    (signal: AbortSignal) => careerIntelligenceApi.getProgress(accessToken || '', days, signal),
    [accessToken, days]
  );

  const { data, loading, error, reload } = useCareerFetch(
    fetcher,
    [accessToken, days],
    Boolean(accessToken)
  );

  return (
    <CareerShellLayout
      title="Career Progress Timeline"
      subtitle="Recorded readiness snapshots and genuine profile, skill, resume, and application milestones."
      actions={
        <select
          aria-label="Timeline range"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-800"
        >
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
          <option value={180}>Last 180 days</option>
        </select>
      }
    >
      {loading && <LoadingState message="Loading career progress..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load career progress"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && (
        <>
          <DepthCard3D>
            <h2 className="text-sm font-semibold text-slate-900 mb-3">Readiness Score History</h2>
            {data.has_snapshots ? (
              <ProgressTimelineChart snapshots={data.snapshots} />
            ) : (
              <CareerEmptyState
                title="No historical readiness snapshots recorded yet"
                description="Historical readiness charts only display verified saved snapshots. Your timeline will populate as periodic snapshots are recorded."
              />
            )}
          </DepthCard3D>

          <DepthCard3D>
            <h2 className="text-sm font-semibold text-slate-900 mb-3">Recent Verified Activity</h2>
            {data.events.length === 0 ? (
              <CareerEmptyState
                title="No career activity in this time window"
                description="Upload a resume, confirm skills, or track applications to record verified milestones."
                actionLabel="Go to Dashboard"
                actionTo="/dashboard"
              />
            ) : (
              <ol className="space-y-3">
                {data.events.map((ev, idx) => (
                  <li
                    key={`${ev.event_type}-${ev.occurred_at}-${idx}`}
                    className="flex items-start justify-between gap-4 border-l-2 border-blue-500 pl-3 py-1 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">{ev.title}</p>
                      {ev.detail && <p className="text-slate-500 mt-0.5">{ev.detail}</p>}
                    </div>
                    <time className="text-slate-400 whitespace-nowrap">
                      {new Date(ev.occurred_at).toLocaleDateString()}
                    </time>
                  </li>
                ))}
              </ol>
            )}
          </DepthCard3D>
        </>
      )}
    </CareerShellLayout>
  );
}
