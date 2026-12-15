import { Calendar, Clock, RefreshCw, Sparkles, Target } from 'lucide-react';
import type {
  WeeklyMissionsSummaryResponse,
  WeeklyPlanResponse,
} from '../../types/weeklyMissions';

interface WeeklyPlanHeaderProps {
  plan: WeeklyPlanResponse | null;
  summary: WeeklyMissionsSummaryResponse | null;
  generating: boolean;
  onRegenerate: () => void;
}

export default function WeeklyPlanHeader({
  plan,
  summary,
  generating,
  onRegenerate,
}: WeeklyPlanHeaderProps) {
  const totalAssigned = summary?.total_assigned ?? plan?.assignments.length ?? 0;
  const completedCount =
    (summary?.verified_count ?? 0) + (summary?.self_completed_count ?? 0);
  const remainingCount = summary?.remaining_count ?? 0;
  const completionPct =
    totalAssigned > 0 ? Math.round((completedCount / totalAssigned) * 100) : 0;

  return (
    <section
      aria-label="Personal learning overview"
      className="wm-hero-surface p-5 sm:p-6 space-y-4"
    >
      <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 bg-blue-100/80 px-2.5 py-0.5 rounded-full">
              <Sparkles size={12} />
              {(plan?.learning_mode ?? summary?.learning_mode ?? 'blended').toUpperCase()} MODE
            </span>
            <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 bg-white/90 border border-slate-200 px-2.5 py-0.5 rounded-full">
              <Clock size={12} />
              {plan?.daily_minutes ?? summary?.daily_minutes ?? 30} min / day target
            </span>
            {plan ? (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 bg-white/90 border border-slate-200 px-2.5 py-0.5 rounded-full">
                <Calendar size={12} />
                {plan.week_start} to {plan.week_end}
              </span>
            ) : null}
            {plan?.joined_midweek ? (
              <span className="text-xs font-medium text-cyan-700 bg-cyan-50 border border-cyan-200 px-2.5 py-0.5 rounded-full">
                Mid-week schedule (no past-day backfill)
              </span>
            ) : null}
          </div>

          <h2 className="text-lg font-bold text-slate-900">
            Your Weekly Learning Journey
          </h2>
          {plan && plan.weekly_objectives.length > 0 ? (
            <ul className="space-y-1 text-sm text-slate-700">
              {plan.weekly_objectives.map((obj, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <Target size={14} className="text-blue-600 shrink-0 mt-1" />
                  <span>{obj}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-600">
              Generate or customize your weekly plan to start building verified technical evidence.
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <div className="grid grid-cols-3 gap-2 text-center bg-white/90 border border-slate-200 rounded-xl px-3.5 py-2.5">
            <div>
              <p className="text-[11px] font-medium text-slate-500">Completed</p>
              <p className="text-base font-bold text-emerald-700">{completedCount}</p>
            </div>
            <div className="border-x border-slate-200 px-3">
              <p className="text-[11px] font-medium text-slate-500">Remaining</p>
              <p className="text-base font-bold text-slate-900">{remainingCount}</p>
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Evidence</p>
              <p className="text-base font-bold text-blue-700">
                {summary?.total_skill_evidence_count ?? 0}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRegenerate}
            disabled={generating}
            className="inline-flex items-center gap-1.5 text-xs font-semibold px-3.5 py-2.5 rounded-xl bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50 transition-colors"
          >
            <RefreshCw size={13} className={generating ? 'animate-spin' : ''} />
            <span>{generating ? 'Syncing Plan...' : plan ? 'Sync Plan' : 'Generate Plan'}</span>
          </button>
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex items-center justify-between text-xs text-slate-600">
          <span>Weekly Progress</span>
          <span className="font-semibold text-slate-900">
            {completedCount} of {totalAssigned} missions ({completionPct}%)
          </span>
        </div>
        <div className="wm-progress-track" role="progressbar" aria-valuenow={completionPct} aria-valuemin={0} aria-valuemax={100}>
          <div className="wm-progress-fill" style={{ width: `${completionPct}%` }} />
        </div>
      </div>
    </section>
  );
}
