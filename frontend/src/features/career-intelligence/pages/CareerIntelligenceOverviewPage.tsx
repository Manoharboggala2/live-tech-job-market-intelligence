import { useCallback } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Clock } from 'lucide-react';
import { useAuth } from '../../../context/AuthContext';
import LoadingState from '../../../components/common/LoadingState';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import DepthCard3D from '../components/DepthCard3D';
import ReadinessGauge from '../components/ReadinessGauge';
import WeeklyReportCard from '../components/WeeklyReportCard';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { careerIntelligenceApi } from '../services/careerIntelligenceApi';

export default function CareerIntelligenceOverviewPage() {
  const { accessToken } = useAuth();
  const fetcher = useCallback(
    (signal: AbortSignal) => careerIntelligenceApi.getOverview(accessToken || '', signal),
    [accessToken]
  );
  const { data, loading, error, reload } = useCareerFetch(fetcher, [accessToken], Boolean(accessToken));

  return (
    <CareerShellLayout
      title="Career Intelligence Hub"
      subtitle="Real-time career readiness, weekly missions, market skill demand, and verified progress."
    >
      {loading && <LoadingState message="Loading Career Intelligence overview..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load Career Intelligence"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <DepthCard3D className="lg:col-span-2">
              <div className="flex flex-col sm:flex-row sm:items-center gap-6">
                <ReadinessGauge
                  score={data.readiness.overall_score}
                  status={data.readiness.status}
                />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-base font-semibold text-slate-900">Career Readiness Score</h2>
                    <Link
                      to="/career-intelligence/readiness"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:text-blue-800"
                    >
                      <span>Details</span>
                      <ArrowRight size={12} />
                    </Link>
                  </div>
                  {data.readiness.status === 'incomplete_profile' && (
                    <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mt-2">
                      Profile incomplete: add {data.readiness.missing_inputs.join(', ')} to unlock your overall score.
                    </p>
                  )}
                  {data.readiness.status === 'insufficient_market_data' && (
                    <p className="text-xs text-slate-700 bg-slate-100 border border-slate-200 rounded-lg px-3 py-2 mt-2">
                      Insufficient market snapshot data for your target filters right now.
                    </p>
                  )}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-4">
                    {data.readiness.components.map((comp) => (
                      <div
                        key={comp.key}
                        className="rounded-lg border border-slate-200/80 bg-slate-50/70 px-3 py-2"
                      >
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium text-slate-700">{comp.label}</span>
                          <span className="font-semibold text-slate-900">
                            {comp.score !== null ? `${comp.score}/${comp.max_score}` : 'Pending'}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </DepthCard3D>

            <DepthCard3D>
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">Weekly Missions</h2>
                <Link
                  to="/career-intelligence/missions"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:text-blue-800"
                >
                  <span>Manage</span>
                  <ArrowRight size={12} />
                </Link>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Week of {data.missions_summary.week_start}
              </p>
              <div className="mt-4 flex items-baseline gap-2">
                <span className="text-3xl font-bold text-slate-900">
                  {data.missions_summary.completed_count}
                </span>
                <span className="text-sm text-slate-500">
                  / {data.missions_summary.total_count} completed
                </span>
              </div>
              <div className="mt-4 space-y-2 text-xs text-slate-600">
                <div className="flex items-center gap-2">
                  <Clock size={14} className="text-blue-600" />
                  <span>{data.missions_summary.active_count} active missions this week</span>
                </div>
                <div className="flex items-center gap-2">
                  <CheckCircle2 size={14} className="text-emerald-600" />
                  <span>Progress is computed live from your real profile & activity</span>
                </div>
              </div>
            </DepthCard3D>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <DepthCard3D>
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">Top Market Skill Demand</h2>
                  <p className="text-xs text-slate-500">
                    {data.trend_available
                      ? 'Comparing latest vs. previous analytics snapshot'
                      : 'Single snapshot available — trend deltas require 2+ snapshots'}
                  </p>
                </div>
                <Link
                  to="/career-intelligence/skill-demand"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:text-blue-800"
                >
                  <span>Radar</span>
                  <ArrowRight size={12} />
                </Link>
              </div>
              {data.top_skill_demand.length === 0 ? (
                <CareerEmptyState
                  title="No market skill demand data yet"
                  description="Analytics snapshots have not published skill demand rows yet."
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.top_skill_demand.map((skill) => (
                    <li key={skill.skill_id} className="py-2.5 flex items-center justify-between text-xs">
                      <div>
                        <span className="font-semibold text-slate-900">{skill.skill_name}</span>
                        <span className="ml-2 text-slate-500">{skill.share_percent}% of jobs</span>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full font-medium border ${
                          skill.user_skill_status === 'confirmed'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : skill.user_skill_status === 'pending_review'
                              ? 'bg-amber-50 text-amber-700 border-amber-200'
                              : 'bg-slate-100 text-slate-600 border-slate-200'
                        }`}
                      >
                        {skill.user_skill_status === 'confirmed'
                          ? 'Confirmed'
                          : skill.user_skill_status === 'pending_review'
                            ? 'Pending review'
                            : 'Missing'}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </DepthCard3D>

            <div>
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-base font-semibold text-slate-900">Latest Weekly Report</h2>
                <Link
                  to="/career-intelligence/reports"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:text-blue-800"
                >
                  <span>All reports</span>
                  <ArrowRight size={12} />
                </Link>
              </div>
              {data.latest_report ? (
                <WeeklyReportCard report={data.latest_report} />
              ) : (
                <CareerEmptyState
                  title="No weekly career reports generated yet"
                  description="Persisted weekly reports will appear here once generated. No synthetic reports are shown."
                  actionLabel="View Career Progress"
                  actionTo="/career-intelligence/progress"
                />
              )}
            </div>
          </div>

          <DepthCard3D>
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Career Progress Timeline</h2>
                <p className="text-xs text-slate-600 mt-0.5">
                  Track your recorded readiness snapshots alongside verified resume, skill, and application milestones.
                </p>
              </div>
              <Link
                to="/career-intelligence/progress"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:text-blue-800 whitespace-nowrap"
              >
                <span>Open Timeline</span>
                <ArrowRight size={13} />
              </Link>
            </div>
          </DepthCard3D>
        </>
      )}
    </CareerShellLayout>
  );
}
