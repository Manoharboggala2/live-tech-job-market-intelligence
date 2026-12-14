import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../../../context/AuthContext';
import LoadingState from '../../../components/common/LoadingState';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import DepthCard3D from '../components/DepthCard3D';
import WeeklyReportCard from '../components/WeeklyReportCard';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { careerIntelligenceApi } from '../services/careerIntelligenceApi';
import type { WeeklyReportDetail } from '../types/careerIntelligence';

export default function WeeklyCareerReportPage() {
  const { accessToken } = useAuth();
  const [page, setPage] = useState(1);
  const [selectedWeek, setSelectedWeek] = useState<string | null>(null);
  const [detail, setDetail] = useState<WeeklyReportDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const fetcher = useCallback(
    (signal: AbortSignal) =>
      careerIntelligenceApi.listReports(accessToken || '', { page, page_size: 6 }, signal),
    [accessToken, page]
  );

  const { data, loading, error, reload } = useCareerFetch(
    fetcher,
    [accessToken, page],
    Boolean(accessToken)
  );

  useEffect(() => {
    if (!accessToken || !selectedWeek) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    setDetailError(null);
    careerIntelligenceApi
      .getReportDetail(accessToken, selectedWeek, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setDetail(res);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setDetailError(err instanceof Error ? err.message : 'Unable to load report details.');
        }
      });
    return () => controller.abort();
  }, [accessToken, selectedWeek]);

  return (
    <CareerShellLayout
      title="Weekly Career Reports"
      subtitle="Immutable weekly career summaries persisted from verified readiness, mission, and application metrics."
    >
      {loading && <LoadingState message="Loading weekly career reports..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load weekly reports"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && (
        <>
          {data.items.length === 0 ? (
            <CareerEmptyState
              title="No weekly career reports available yet"
              description="Persisted weekly reports will appear here once generated. Placeholder or synthetic reports are never displayed."
              actionLabel="View Readiness Score"
              actionTo="/career-intelligence/readiness"
            />
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {data.items.map((rep) => (
                    <WeeklyReportCard
                      key={rep.report_id}
                      report={rep}
                      selected={selectedWeek === rep.week_start}
                      onSelect={setSelectedWeek}
                    />
                  ))}
                </div>
                {data.total_pages > 1 && (
                  <div className="flex items-center justify-between text-xs text-slate-600 pt-2">
                    <span>
                      Page {data.page} of {data.total_pages} ({data.total} reports)
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={page <= 1}
                        onClick={() => setPage((p) => Math.max(1, p - 1))}
                        className="px-3 py-1 rounded border border-slate-200 bg-white disabled:opacity-50"
                      >
                        Previous
                      </button>
                      <button
                        type="button"
                        disabled={page >= data.total_pages}
                        onClick={() => setPage((p) => p + 1)}
                        className="px-3 py-1 rounded border border-slate-200 bg-white disabled:opacity-50"
                      >
                        Next
                      </button>
                    </div>
                  </div>
                )}
              </div>

              <div>
                {detailError && (
                  <CareerEmptyState
                    variant="error"
                    title="Unable to load report details"
                    description={detailError}
                  />
                )}
                {!detailError && detail && (
                  <DepthCard3D>
                    <h2 className="text-sm font-semibold text-slate-900">
                      Report Details ({detail.week_start} – {detail.week_end})
                    </h2>
                    <div className="grid grid-cols-2 gap-2.5 mt-3 text-xs">
                      <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-2.5">
                        <p className="text-slate-500">Readiness Score</p>
                        <p className="font-semibold text-slate-900 mt-0.5">
                          {detail.readiness_score !== null ? detail.readiness_score.toFixed(1) : 'N/A'}
                        </p>
                      </div>
                      <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-2.5">
                        <p className="text-slate-500">Weekly Delta</p>
                        <p className="font-semibold text-slate-900 mt-0.5">
                          {detail.readiness_delta !== null
                            ? `${detail.readiness_delta >= 0 ? '+' : ''}${detail.readiness_delta.toFixed(1)}`
                            : 'Unavailable'}
                        </p>
                      </div>
                      <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-2.5">
                        <p className="text-slate-500">New Matching Jobs</p>
                        <p className="font-semibold text-slate-900 mt-0.5">
                          {detail.new_matching_jobs_count}
                        </p>
                      </div>
                      <div className="rounded-lg bg-slate-50 border border-slate-200/80 p-2.5">
                        <p className="text-slate-500">Missions Completed</p>
                        <p className="font-semibold text-slate-900 mt-0.5">
                          {detail.missions_completed_count}
                        </p>
                      </div>
                    </div>
                    {Array.isArray(detail.report_payload.top_skill_gaps) &&
                      detail.report_payload.top_skill_gaps.length > 0 && (
                        <div className="mt-3 text-xs">
                          <p className="font-semibold text-slate-800">Top Skill Gaps</p>
                          <div className="flex flex-wrap gap-1.5 mt-1.5">
                            {(detail.report_payload.top_skill_gaps as string[]).map((gap) => (
                              <span
                                key={gap}
                                className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200"
                              >
                                {gap}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    {Array.isArray(detail.report_payload.recommended_next_actions) &&
                      detail.report_payload.recommended_next_actions.length > 0 && (
                        <div className="mt-3 text-xs">
                          <p className="font-semibold text-slate-800">Recommended Next Actions</p>
                          <ul className="list-disc pl-4 mt-1 space-y-1 text-slate-600">
                            {(detail.report_payload.recommended_next_actions as string[]).map(
                              (action, idx) => (
                                <li key={idx}>{action}</li>
                              )
                            )}
                          </ul>
                        </div>
                      )}
                    <pre className="mt-3 text-xs bg-slate-50 border border-slate-200 rounded-lg p-3 overflow-x-auto text-slate-700">
                      {JSON.stringify(detail.report_payload, null, 2)}
                    </pre>
                  </DepthCard3D>
                )}
                {!detailError && !detail && (
                  <CareerEmptyState
                    title="Select a weekly report"
                    description="Choose any persisted weekly report card to inspect its detailed breakdown."
                  />
                )}
              </div>
            </div>
          )}
        </>
      )}
    </CareerShellLayout>
  );
}
