import { useCallback, useState } from 'react';
import { useAuth } from '../../../context/AuthContext';
import LoadingState from '../../../components/common/LoadingState';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import MissionCard from '../components/MissionCard';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { careerIntelligenceApi } from '../services/careerIntelligenceApi';

export default function WeeklyMissionsPage() {
  const { accessToken } = useAuth();
  const [dismissingId, setDismissingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const fetcher = useCallback(
    (signal: AbortSignal) => careerIntelligenceApi.getMissions(accessToken || '', signal),
    [accessToken]
  );
  const { data, setData, loading, error, reload } = useCareerFetch(
    fetcher,
    [accessToken],
    Boolean(accessToken)
  );

  const handleDismiss = async (missionId: string) => {
    if (!accessToken) return;
    setDismissingId(missionId);
    setActionError(null);
    try {
      await careerIntelligenceApi.dismissMission(accessToken, missionId);
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.mission_id === missionId ? { ...item, status: 'dismissed' } : item
              ),
            }
          : prev
      );
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to dismiss mission.');
    } finally {
      setDismissingId(null);
    }
  };

  return (
    <CareerShellLayout
      title="Weekly Missions"
      subtitle="Actionable weekly goals whose progress is computed directly from your verified database state."
    >
      {loading && <LoadingState message="Loading weekly missions..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load weekly missions"
          description={error}
          onRetry={reload}
        />
      )}

      {actionError && (
        <CareerEmptyState
          variant="error"
          title="Mission update failed"
          description={actionError}
        />
      )}

      {!loading && !error && data && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 bg-white/80 border border-slate-200 rounded-xl px-4 py-3">
            <span>
              Active Week: <strong className="text-slate-900">{data.week_start}</strong> to{' '}
              <strong className="text-slate-900">{data.week_end}</strong>
            </span>
            <span>
              Completed: <strong className="text-emerald-700">{data.completed_count}</strong> /{' '}
              {data.total_count}
            </span>
          </div>

          {data.items.length === 0 ? (
            <CareerEmptyState
              title="No weekly missions available"
              description="No missions are assigned for this week."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {data.items.map((mission) => (
                <MissionCard
                  key={mission.mission_id}
                  mission={mission}
                  onDismiss={handleDismiss}
                  dismissing={dismissingId === mission.mission_id}
                />
              ))}
            </div>
          )}
        </>
      )}
    </CareerShellLayout>
  );
}
