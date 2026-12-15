import { useCallback, useEffect, useState } from 'react';
import { ArrowLeft, FastForward } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import LoadingState from '../../../components/common/LoadingState';
import { useAuth } from '../../../context/AuthContext';
import CareerEmptyState from '../components/CareerEmptyState';
import CareerShellLayout from '../components/CareerShellLayout';
import MissionInstructionsPanel from '../components/weekly-missions/MissionInstructionsPanel';
import MissionSubmissionPanel from '../components/weekly-missions/MissionSubmissionPanel';
import SubmissionHistory from '../components/weekly-missions/SubmissionHistory';
import { useCareerFetch } from '../hooks/useCareerFetch';
import { weeklyMissionsApi } from '../services/weeklyMissionsApi';
import type {
  CreateSubmissionRequest,
  SubmissionCreateResponse,
} from '../types/weeklyMissions';

export default function MissionWorkspacePage() {
  const { assignmentId } = useParams<{ assignmentId: string }>();
  const { accessToken } = useAuth();
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [latestResult, setLatestResult] = useState<SubmissionCreateResponse | null>(null);
  const [pollingSubmissionId, setPollingSubmissionId] = useState<string | null>(null);
  const [skipping, setSkipping] = useState(false);

  const fetcher = useCallback(
    async (signal: AbortSignal) => {
      const token = accessToken || '';
      const id = assignmentId || '';
      const [assignment, submissions, capabilities] = await Promise.all([
        weeklyMissionsApi.getAssignmentDetail(token, id, signal),
        weeklyMissionsApi.listAssignmentSubmissions(token, id, signal),
        weeklyMissionsApi.getExecutionCapabilities(token, signal).catch(() => null),
      ]);
      return { assignment, submissions, capabilities };
    },
    [accessToken, assignmentId]
  );

  const { data, setData, loading, error, reload } = useCareerFetch(
    fetcher,
    [accessToken, assignmentId],
    Boolean(accessToken && assignmentId)
  );

  useEffect(() => {
    if (!pollingSubmissionId || !accessToken) return;
    let cancelled = false;
    let attempts = 0;

    const timer = window.setInterval(async () => {
      attempts += 1;
      if (attempts > 15) {
        window.clearInterval(timer);
        if (!cancelled) setPollingSubmissionId(null);
        return;
      }
      try {
        const statusRes = await weeklyMissionsApi.pollSubmissionStatus(
          accessToken,
          pollingSubmissionId
        );
        if (cancelled) return;

        setData((prev) =>
          prev
            ? {
                ...prev,
                assignment: {
                  ...prev.assignment,
                  status: statusRes.assignment_status,
                },
                submissions: {
                  ...prev.submissions,
                  items: prev.submissions.items.map((item) =>
                    item.submission_id === statusRes.submission.submission_id
                      ? statusRes.submission
                      : item
                  ),
                },
              }
            : prev
        );

        setLatestResult((prev) =>
          prev && prev.submission.submission_id === statusRes.submission.submission_id
            ? {
                ...prev,
                submission: statusRes.submission,
                assignment_status: statusRes.assignment_status,
                evidence_recorded: statusRes.evidence_recorded,
                evidence_level: statusRes.evidence_level,
              }
            : prev
        );

        const execStatus = statusRes.submission.execution_status;
        if (execStatus !== 'queued' && execStatus !== 'running') {
          window.clearInterval(timer);
          setPollingSubmissionId(null);
        }
      } catch (err) {
        window.clearInterval(timer);
        if (!cancelled) {
          setPollingSubmissionId(null);
          setSubmitError(
            err instanceof Error ? err.message : 'Unable to poll execution status.'
          );
        }
      }
    }, 1200);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [pollingSubmissionId, accessToken, setData]);

  const handleSubmit = async (body: CreateSubmissionRequest) => {
    if (!accessToken || !assignmentId) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await weeklyMissionsApi.createSubmission(accessToken, assignmentId, body);
      setLatestResult(res);
      setData((prev) =>
        prev
          ? {
              ...prev,
              assignment: {
                ...prev.assignment,
                status: res.assignment_status,
                attempts_count: res.attempts_count,
              },
              submissions: {
                ...prev.submissions,
                total: prev.submissions.total + 1,
                items: [res.submission, ...prev.submissions.items],
              },
            }
          : prev
      );
      if (
        res.submission.execution_status === 'queued' ||
        res.submission.execution_status === 'running'
      ) {
        setPollingSubmissionId(res.submission.submission_id);
      }
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Unable to submit attempt.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSkip = async () => {
    if (!accessToken || !assignmentId) return;
    setSkipping(true);
    setSubmitError(null);
    try {
      const res = await weeklyMissionsApi.skipAssignment(accessToken, assignmentId);
      setData((prev) =>
        prev
          ? {
              ...prev,
              assignment: {
                ...prev.assignment,
                status: res.status,
              },
            }
          : prev
      );
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Unable to skip assignment.');
    } finally {
      setSkipping(false);
    }
  };

  const canSkip =
    data?.assignment.status === 'assigned' ||
    data?.assignment.status === 'in_progress' ||
    data?.assignment.status === 'expired';

  return (
    <CareerShellLayout
      title="Mission Workspace"
      subtitle="Read instructions, complete the practical activity, and track verified submission feedback."
      actions={
        <div className="flex items-center gap-2">
          <Link
            to="/career-intelligence/missions"
            className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-2 rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft size={14} />
            <span>Back to Weekly Plan</span>
          </Link>
          {canSkip ? (
            <button
              type="button"
              onClick={handleSkip}
              disabled={skipping}
              className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-2 rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-50"
            >
              <FastForward size={13} />
              <span>{skipping ? 'Skipping...' : 'Skip Mission'}</span>
            </button>
          ) : null}
        </div>
      }
    >
      {loading && <LoadingState message="Loading mission workspace..." />}

      {!loading && error && (
        <CareerEmptyState
          variant="error"
          title="Unable to load mission workspace"
          description={error}
          onRetry={reload}
        />
      )}

      {!loading && !error && data && (
        <div className="space-y-6">
          <MissionInstructionsPanel assignment={data.assignment} />

          <MissionSubmissionPanel
            assignment={data.assignment}
            capabilities={data.capabilities}
            submitting={submitting}
            polling={Boolean(pollingSubmissionId)}
            submitError={submitError}
            latestResult={latestResult}
            onSubmit={handleSubmit}
          />

          <SubmissionHistory submissions={data.submissions.items} />
        </div>
      )}
    </CareerShellLayout>
  );
}
