import { useCallback } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../../context/AuthContext';
import LoadingState from '../../../components/common/LoadingState';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import DepthCard3D from '../components/DepthCard3D';
import ReadinessGauge from '../components/ReadinessGauge';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { careerIntelligenceApi } from '../services/careerIntelligenceApi';

export default function CareerReadinessPage() {
  const { accessToken } = useAuth();
  const fetcher = useCallback(
    (signal: AbortSignal) => careerIntelligenceApi.getReadiness(accessToken || '', signal),
    [accessToken]
  );
  const { data, loading, error, reload } = useCareerFetch(fetcher, [accessToken], Boolean(accessToken));

  return (
    <CareerShellLayout
      title="Career Readiness Score"
      subtitle="Transparent 5-component readiness evaluation grounded in your profile, verified skills, resume, and market alignment."
    >
      {loading && <LoadingState message="Calculating career readiness..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to calculate readiness"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && (
        <>
          {data.status === 'incomplete_profile' && (
            <CareerEmptyState
              variant="warning"
              title="Complete your profile to unlock your overall score"
              description={`Missing required inputs: ${data.missing_inputs.join(', ')}. Incomplete data is never treated as a zero score.`}
              actionLabel="Update Profile & Skills"
              actionTo="/profile"
            />
          )}

          {data.status === 'insufficient_market_data' && (
            <CareerEmptyState
              variant="warning"
              title="Insufficient market data for alignment"
              description="Market analytics snapshots or matching active jobs are currently unavailable for your target filters."
            />
          )}

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <DepthCard3D className="flex flex-col items-center justify-center text-center py-6">
              <ReadinessGauge score={data.overall_score} status={data.status} />
              <p className="text-xs text-slate-500 mt-3">
                Calculated {new Date(data.calculated_at).toLocaleString()}
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2 text-xs">
                <Link
                  to="/profile/skills"
                  className="px-3 py-1.5 rounded-lg bg-blue-50 text-blue-700 font-semibold hover:bg-blue-100"
                >
                  Manage Skills ({data.data_completeness.confirmed_skills_count})
                </Link>
                <Link
                  to="/profile/resume"
                  className="px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 font-semibold hover:bg-slate-200"
                >
                  Resume ({data.data_completeness.has_completed_resume ? 'Ready' : 'Missing'})
                </Link>
              </div>
            </DepthCard3D>

            <div className="lg:col-span-2 space-y-4">
              {data.components.map((comp) => {
                const pct =
                  comp.score !== null && comp.max_score > 0
                    ? Math.round((comp.score / comp.max_score) * 100)
                    : 0;
                return (
                  <DepthCard3D key={comp.key}>
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="text-sm font-semibold text-slate-900">{comp.label}</h3>
                      <span className="text-sm font-bold text-slate-900">
                        {comp.score !== null ? `${comp.score} / ${comp.max_score}` : `Pending / ${comp.max_score}`}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600 mt-1">{comp.explanation}</p>
                    <div className="h-2 w-full rounded-full bg-slate-100 mt-3 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          comp.status === 'scored' ? 'bg-blue-600' : 'bg-slate-300'
                        }`}
                        style={{ width: `${comp.score !== null ? pct : 0}%` }}
                      />
                    </div>
                  </DepthCard3D>
                );
              })}
            </div>
          </div>
        </>
      )}
    </CareerShellLayout>
  );
}
