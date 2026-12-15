import type { SubmissionItem } from '../../types/weeklyMissions';
import { getEvalStatusBadge } from './missionUiUtils';

interface SubmissionHistoryProps {
  submissions: SubmissionItem[];
}

export default function SubmissionHistory({ submissions }: SubmissionHistoryProps) {
  return (
    <section aria-label="Submission history" className="ci-card-3d p-5 sm:p-6 space-y-3 bg-white/95">
      <div className="flex items-center justify-between">
        <h3 className="text-base font-bold text-slate-900">Attempt History</h3>
        <span className="text-xs text-slate-500">{submissions.length} attempts</span>
      </div>

      {submissions.length === 0 ? (
        <p className="text-xs text-slate-500">
          No attempts submitted yet. Your graded feedback and scores will appear here.
        </p>
      ) : (
        <ul className="space-y-2.5">
          {submissions.map((sub) => {
            const badge = getEvalStatusBadge(sub.evaluation_status);
            return (
              <li
                key={sub.submission_id}
                className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-900">
                      Attempt #{sub.attempt_number}
                    </span>
                    <span className={`font-semibold px-2 py-0.5 rounded-full border ${badge.className}`}>
                      {badge.label}
                    </span>
                    {sub.score !== null ? (
                      <span className="font-semibold text-slate-800">
                        Score: {sub.score}%
                      </span>
                    ) : null}
                  </div>
                  <span className="text-slate-500">
                    {new Date(sub.created_at).toLocaleString()}
                  </span>
                </div>

                {typeof sub.feedback.summary === 'string' ? (
                  <p className="text-slate-700">{sub.feedback.summary}</p>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
